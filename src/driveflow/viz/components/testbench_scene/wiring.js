// The cables of the board on the plate, with their connectors. A drawing: it assigns no pin and no signal to a wire.
// Everything of one board is two meshes: what is plugged into it moves with it, and the cables stretch while it moves.
const PART = { black: "#17191b", shell: "#24282b", tin: "#c9ced2", white: "#e9e4d6", green: "#2f8f5b", board: "#1d4f3a", collar: "#0f1112", clamp: "#d8dcdf" };

export function buildWiring(T, G, cfg, parts, find, rest) {
  const V = (...a) => new T.Vector3(...a), [mx, my] = cfg.boards.main, all = {}, ends = {};
  const bag = () => ({ pos: [], nor: [], col: [], w: [], idx: [] });
  function add(b, geo, color, weight) {                         // weight: how much each vertex follows the board, from 0 to 1
    const p = geo.attributes.position, n = geo.attributes.normal, c = new T.Color(color), first = b.pos.length / 3;
    for (let i = 0; i < p.count; i++) { b.pos.push(p.getX(i), p.getY(i), p.getZ(i)); b.nor.push(n.getX(i), n.getY(i), n.getZ(i)); b.col.push(c.r, c.g, c.b); b.w.push(weight ? weight(i) : 0); }
    for (let i = 0; i < geo.index.count; i++) b.idx.push(first + geo.index.getX(i));
    geo.dispose();
  }
  function mesh(b) {
    const g = new T.BufferGeometry(), o = new T.Mesh(g, new T.MeshStandardMaterial({ vertexColors: true, roughness: 0.55 }));
    for (const [k, v] of [["position", b.pos], ["normal", b.nor], ["color", b.col]]) g.setAttribute(k, new T.Float32BufferAttribute(v, 3));
    g.setIndex(b.idx); o.castShadow = o.receiveShadow = true; o.userData = { z: b.pos.filter((_, i) => i % 3 === 2), w: b.w }; return o;
  }
  // a point: [x, y, z] on the bench, {at, add} from a named part, or {board: [right, up, out]} from the centre of the board
  const place = (p) => {
    if (Array.isArray(p)) return [V(...p), 0];
    if (p.board) return [V(mx + p.board[0], my + p.board[1], rest + p.board[2]), 1];
    const [m, n] = p.at.split("."), o = find(m, n); return [(o ? G.worldToLocal(o.getWorldPosition(V())) : V()).add(V(...(p.add || [0, 0, 0]))), 0];
  };
  function strand(b, points, radius, color, rings, sides) {
    const curve = new T.CatmullRomCurve3(points.map((p) => p[0]), false, "centripetal"), last = points.length - 1;
    const w = Array.from({ length: rings + 1 }, (_, i) => { const t = curve.getUtoTmapping(i / rings) * last, k = Math.min(last - 1, Math.floor(t)); return points[k][1] + (points[k + 1][1] - points[k][1]) * (t - k); });
    add(b, new T.TubeGeometry(curve, rings, radius, sides), color, (i) => w[Math.floor(i / (sides + 1))]);
  }
  const spot = (k, r) => (k ? V(Math.cos(2.4 * k), 0, Math.sin(2.4 * k)).multiplyScalar(r * Math.sqrt(k)) : V());   // the wires packed inside the sheath
  function loom(b, l, id) {
    const path = l.sheath.points.map(place), end = path[path.length - 1], before = path[path.length - 2];
    strand(b, path, l.sheath.radius, l.sheath.color, 60, 10);
    if (!l.wires) return;
    const dir = end[0].clone().sub(before[0]).normalize(), q = new T.Quaternion().setFromUnitVectors(V(0, 1, 0), dir), turn = new T.Matrix4().compose(end[0], q, V(1, 1, 1));
    add(b, new T.CylinderGeometry(l.sheath.radius * 1.12, l.sheath.radius * 1.12, 0.016, 14).applyMatrix4(turn), PART.collar, () => end[1]);
    const { count, radius, colors, step } = l.wires, route = l.wires.path.map(place);
    for (let k = 0; k < count; k++) {
      const s = k - (count - 1) / 2, pack = spot(k, Math.min(radius * 1.7, (0.8 * l.sheath.radius) / Math.sqrt(count))).applyQuaternion(q), side = V(...step).multiplyScalar(s);
      const line = [[end[0].clone().addScaledVector(dir, 0.002).add(pack), end[1]], [end[0].clone().addScaledVector(dir, 0.014).add(pack), end[1]], ...route.map(([p, w]) => [p.clone().add(side), w])];
      strand(b, line, radius, colors[k % colors.length], 36, 6);
      ends[id].push([...line[line.length - 1][0].toArray(), l.wires.into]);
    }
  }
  // ---- connectors, in the axes of the board: right, up, out. The place is the middle of the face that touches the board.
  const box = (b, [x, y, z], [w, h, d], color) => add(b, new T.BoxGeometry(w, h, d).translate(x, y, z + d / 2), color);
  const rod = (b, [x, y, z], r, length, axis, color) => { const g = new T.CylinderGeometry(r, r, length, 12); if (axis === "x") g.rotateZ(Math.PI / 2); if (axis === "z") g.rotateX(Math.PI / 2); add(b, g.translate(x, y, z), color); };
  const FITTINGS = {
    idc(b, [x, y, z], f) {                                      // the plug of a flat cable, with its bar and its polarising key
      const w = 0.00254 * (f.ways / 2) + 0.0026; box(b, [x, y, z], [w, 0.0062, 0.0072], PART.black); box(b, [x, y, z + 0.0082], [w, 0.0054, 0.0022], PART.shell);
      box(b, [x, y + 0.0034, z + 0.001], [0.0042, 0.0012, 0.0045], PART.shell); for (const s of [-1, 1]) box(b, [x + s * (w / 2 - 0.0008), y, z + 0.0072], [0.0016, 0.0054, 0.0012], PART.shell);
    },
    jst(b, [x, y, z], f) { box(b, [x, y, z], [0.0052, 0.0021 * f.ways + 0.0022, 0.0058], PART.white); for (let k = 0; k < f.ways; k++) box(b, [x + 0.0024, y + 0.0021 * (k - (f.ways - 1) / 2), z + 0.0012], [0.0006, 0.0011, 0.0032], PART.tin); },
    crimp(b, [x, y, z], f) { for (let k = 0; k < f.ways; k++) box(b, [x + 0.00254 * (k - (f.ways - 1) / 2), y, z], [0.0024, 0.0024, 0.0135], PART.black); },
    usb(b, [x, y, z], f) {                                      // it goes in along the board: away = where its cable leaves
      const [ax, ay] = f.away, along = (d, w, h, t, color) => box(b, [x + ax * d, y + ay * d, z - t / 2], ax ? [h, w, t] : [w, h, t], color);
      along(0.0012, 0.0068, 0.0036, 0.0022, PART.tin); along(0.011, 0.0108, 0.0165, 0.0064, PART.black); rod(b, [x + ax * 0.0232, y + ay * 0.0232, z], 0.0024, 0.009, ax ? "x" : "y", PART.shell);
    },
    carrier(b, [x, y, z], f) {                                  // a terminal adapter: the module sits on two sockets, and a strip of screws on each side
      const w = 0.0035, n = f.ways, l = n * w; box(b, [x, y, z], [0.066, l + 0.018, 0.0016], PART.board);
      for (const s of [-1, 1]) {
        box(b, [x + s * f.pins, y, z + 0.0016], [0.0025, 0.0566, f.sockets], PART.black); box(b, [x + s * 0.0262, y, z + 0.0016], [0.0078, l, 0.0086], PART.green);
        for (let k = 0; k < n; k++) { const v = y + w * (k - (n - 1) / 2); rod(b, [x + s * 0.0256, v, z + 0.0102], 0.00125, 0.0006, "z", PART.tin); box(b, [x + s * 0.0301, v, z + 0.0032], [0.0003, 0.0022, 0.0026], PART.black); }
      }
    },
  };
  const inside = (id, at) => { if (Array.isArray(at)) return at; const o = find(id, at.anchor), p = o ? parts[id].worldToLocal(o.getWorldPosition(V())) : V(); return [p.x + at.add[0], -p.z + at.add[1], p.y + at.add[2]]; };
  for (const [id, w] of Object.entries(cfg.wiring)) {
    const b = bag(), o = (ends[id] = []); for (const l of w.looms) loom(b, l, id);
    for (const [x, y, wide, on] of w.clamps || []) {             // a bridge with two feet: across the cable, which on the panel runs sideways
      const face = on ? cfg.panel_face : cfg.plate_face, put = (g) => add(b, (on ? g.rotateZ(Math.PI / 2) : g).translate(x, y, face), PART.clamp);
      put(new T.BoxGeometry(wide, 0.008, 0.0012).translate(0, 0, 0.0104)); for (const s of [-1, 1]) put(new T.BoxGeometry(0.0016, 0.008, 0.0104).translate(s * (wide / 2), 0, 0.0052));
    }
    all[id] = mesh(b); G.add(all[id]);
    if (!w.fittings) continue;
    const f = bag(), places = w.fittings.map((x) => { const at = inside(id, x.at); FITTINGS[x.kind](f, at, x); return { name: x.name, contacts: x.kind === "carrier" ? [-1, 1].map((s) => [at[0] + s * x.pins, at[1], at[2] + 0.0016 + x.sockets]) : [at] }; });
    const m = mesh(f); m.rotation.x = -Math.PI / 2; parts[id].add(m); o.fittings = places; o.mesh = m;      // right, up, out -> the axes of the holder of the board
  }
  return {
    show(id, dz) {                                              // the cables of this board and of no other, stretched as far as the board has moved
      for (const [k, m] of Object.entries(all)) m.visible = k === "drive" || k === id;
      const m = all[id]; if (!m || m.userData.dz === dz) return; m.userData.dz = dz;
      const p = m.geometry.attributes.position, { z, w } = m.userData; for (let i = 0; i < z.length; i++) p.setZ(i, z[i] + w[i] * dz); p.needsUpdate = true;
    },
    ends: (id) => ({ wires: ends[id], fittings: ends[id].fittings || [], plugs: ends[id].mesh || find("drive", "terminals"), into: parts[id], bench: G }), seen: () => Object.keys(all).filter((k) => all[k].visible),
  };
}
