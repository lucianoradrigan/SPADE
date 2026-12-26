"""MT11b: inventory of the delivered 3D models, read from the GLB files themselves (no 3D library).

    python -m experiments.motor_twin.mt11b_models"""

import hashlib
import json
import struct

import numpy as np

from driveflow.viz.components.motor_twin_scene import ASSETS, MAX_MODEL_BYTES, scene_config
from experiments.motor_twin import common

DELIVERED = common.HEAVY / "models3d_in" / "SPADE_modelos_3D" / "glb"
NODES = {"motor": ["rotor", "winding_u", "winding_v", "winding_w", "frame", "end_shield_de", "end_shield_nde", "terminal_box", "fan_cowl", "anchor_cable", "anchor_shaft_end"], "drive": ["display", "led_power", "led_run", "led_fault", "wire_u", "wire_v", "wire_w", "anchor_motor_cable", "anchor_control"],
         "c2000": ["mcu", "anchor_pwm", "anchor_usb", "anchor_encoder"], "esp32s3": ["module", "anchor_link", "anchor_usb"], "rpi5": []}
LICENCE = {"rpi5": "MIT, (c) 2026 Raspberry Pi Ltd"}


def gltf(path):
    data = path.read_bytes()
    n = struct.unpack_from("<I", data, 12)[0]
    return json.loads(data[20: 20 + n]), data


def local(node):
    if "matrix" in node:
        return np.array(node["matrix"], float).reshape(4, 4).T
    x, y, z, w = node.get("rotation", [0, 0, 0, 1])
    r = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = r * np.array(node.get("scale", [1, 1, 1])), node.get("translation", [0, 0, 0])
    return m


def inspect(path):
    g, data = gltf(path)
    lo, hi, world = np.full(3, np.inf), np.full(3, -np.inf), {}

    def walk(i, parent):
        node = g["nodes"][i]
        m = parent @ local(node)
        world[node.get("name", f"#{i}")] = m
        if "mesh" in node:
            for prim in g["meshes"][node["mesh"]]["primitives"]:
                a = g["accessors"][prim["attributes"]["POSITION"]]
                k = {5120: 127.0, 5121: 255.0, 5122: 32767.0, 5123: 65535.0}.get(a["componentType"], 1.0) if a.get("normalized") else 1.0
                box = np.array([[x, y, z, 1.0] for x in (a["min"][0] / k, a["max"][0] / k) for y in (a["min"][1] / k, a["max"][1] / k) for z in (a["min"][2] / k, a["max"][2] / k)])
                p = (m @ box.T).T[:, :3]
                np.minimum(lo, p.min(0), out=lo)
                np.maximum(hi, p.max(0), out=hi)
        for c in node.get("children", []):
            walk(c, m)

    for i in g["scenes"][g.get("scene", 0)]["nodes"]:
        walk(i, np.eye(4))
    return {"file": path.name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "nodes": len(g["nodes"]), "size_mm": (1000 * (hi - lo)).round(1).tolist(), "extensions": g.get("extensionsUsed", []), "outside_uris": [b["uri"] for b in g.get("buffers", []) + g.get("images", []) if "uri" in b]}, world


def main():
    rows, scene = [], scene_config()["models"]
    for key, m in scene.items():
        r, world = inspect(ASSETS / m["file"])
        r |= {"model": key, "missing_nodes": [n for n in NODES[key] if n not in world], "licence": LICENCE.get(key, "MIT, (c) 2026 Luciano Radrigan"), "same_as_delivered": (DELIVERED / m["file"]).is_file() and hashlib.sha256((DELIVERED / m["file"]).read_bytes()).hexdigest() == r["sha256"], "within_3_mb": r["bytes"] <= MAX_MODEL_BYTES}
        if key == "motor":
            a, b = world["rotor"], world["anchor_shaft_end"][:3, 3]
            d = b - a[:3, 3]
            axis = a[:3, 0] / np.linalg.norm(a[:3, 0])
            r["shaft_end_off_axis_mm"] = float(1000 * np.linalg.norm(d - (d @ axis) * axis))
        rows.append(r)
    ok = all(not r["missing_nodes"] and r["within_3_mb"] and r["same_as_delivered"] and not r["outside_uris"] for r in rows)
    table = "\n".join(f"| `{r['file']}` | {r['bytes']:,} | {r['nodes']} | {' × '.join(f'{x:.0f}' for x in r['size_mm'])} | {', '.join(r['missing_nodes']) or 'none'} | {r['licence']} | `{r['sha256'][:16]}` |" for r in rows)
    body = f"""The five files are byte-identical to the delivered ones, under 3 MB each, with no reference to outside files: **{'yes' if ok else 'no'}**.

| File | Bytes | Nodes | Box, mm (x × y × z) | Missing nodes | Licence | SHA-256 (start) |
|---|---|---|---|---|---|---|
{table}

- **Rotor:** separate node `rotor`; the shaft end is {rows[0]['shaft_end_off_axis_mm']:.3f} mm away from its local X axis, the spin axis.
- **Raspberry Pi 5:** its CAD has its own scale; the scene fits its long side to 88 mm (`configs/motor_twin/scene.yaml`).
- **Illustrative.** The motor model is a generic 132M frame. The profile is a 400 A traction motor: the model does not represent its size.
- `three.js` 0.188.0 (MIT) is one local file, `three.bundle.min.js`, SHA-256 `{hashlib.sha256((ASSETS / 'three.bundle.min.js').read_bytes()).hexdigest()[:16]}`; how it was made: `assets/motor_twin_src/three_bundle_entry.js`."""
    common.write("mt11b_models", "MT11b — inventory of the 3D models", {"models": rows, "pass": ok}, body, "python -m experiments.motor_twin.mt11b_models")


if __name__ == "__main__":
    main()
