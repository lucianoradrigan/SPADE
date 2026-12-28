"""The test bench in the page: the engine in WebAssembly is that of the sources, the browser writes the same configuration
as Python, and the texts say what is simulated, assumed or not measured. The browser itself: tests/browser/test_testbench.py."""

from __future__ import annotations

import json
import re
import shutil
import subprocess

import pytest

from driveflow.twin import cbridge
from driveflow.twin.testbench import engine, report, runner
from driveflow.viz.adapters import testbench_adapter as adapter
from driveflow.viz.components import testbench_scene as scene
from experiments.motor_twin import w13_map_look

NODE = shutil.which("node")
SETUPS = {
    "default": {}, "s5, three boards": {"mode": "s5", "topology": "T3", "seed": 2**40 + 7}, "torque by hand": {"control": "torque", "load_type": "quadratic", "topology": "T1"},
    "ideal bus, no resistor": {"bus": "stiff", "resistor": False, "source": 0.93, "noise": False}, "ageing": {"mode": "s1", "total_s": 90.0, "ageing": {"kind": "magnet", "final": 0.1, "hours": 0.5}},
    "one board": {"topology": "one", "board": "rpi5", "mode": "s3"},
    "start with alignment": {"mode": "s5", "alignment": True},
    "own segments": {"mode": "custom", "total_s": 12.5, "segments": [{"s": 2, "speed": -90, "load": 30, "kind": "table", "ramp_s": 0.5}, {"s": 0.5, "speed": 0, "load": -5, "kind": "constant"}]},
}


def test_the_committed_wasm_was_built_from_the_present_sources():
    info = json.loads(scene.WASM.with_suffix(".json").read_text(encoding="utf-8"))
    assert info["sources_sha256"] == engine.sources_sha256(), "run scripts/build_testbench_wasm.py"
    assert scene.WASM.read_bytes()[:4] == b"\0asm"
    assert info["bytes"] == scene.WASM.stat().st_size < 200_000


@pytest.mark.skipif(NODE is None, reason="needs Node to run the module of the browser; tests/browser covers it in Chrome")
@pytest.mark.parametrize("name", SETUPS)
def test_the_browser_writes_the_same_configuration_as_python(name, tmp_path):
    s = runner.setup(**SETUPS[name])
    d = adapter.data()
    (tmp_path / "engine.mjs").write_text(scene.module("engine.js"), encoding="utf-8")
    (tmp_path / "in.json").write_text(json.dumps({"config": d["config"], "fields": d["fields"], "tables": d["tables"], "setup": s}), encoding="utf-8")
    (tmp_path / "run.mjs").write_text('import { readFileSync } from "node:fs"; import { configBytes } from "./engine.mjs"; const d = JSON.parse(readFileSync(new URL("./in.json", import.meta.url), "utf-8")); process.stdout.write(Buffer.from(configBytes(new Uint8Array(Buffer.from(d.config, "base64")), d.fields, d.setup, d.tables)).toString("base64"));', encoding="utf-8")
    out = subprocess.run([NODE, str(tmp_path / "run.mjs")], capture_output=True, text=True, timeout=60, check=True).stdout
    import base64

    assert base64.b64decode(out) == engine.config_bytes(runner.configure(s))


def test_the_script_of_the_component_is_one_module_without_imports():
    js = scene.script()
    assert not re.search(r"^import ", js, re.M) and js.count("export default") == 1 and not re.search(r"^export (?!default)", js, re.M)
    assert "http://" not in js and "https://" not in js                     # nothing comes from another computer


def test_every_part_of_the_scene_names_a_file_and_every_cable_a_known_part():
    s = adapter.scene()
    for name, m in s["models"].items():
        assert (scene.ASSETS / m["file"]).is_file(), name
    assert set(s["views"]) == {"bench", "motor", "shaft", "load", "drive", "boards", "screen"}
    for c in s["cables"].values():
        for p in c["points"]:
            assert len(p) == 3 if isinstance(p, list) else p["at"].split(".")[0] in s["models"]


def test_there_is_one_place_for_the_board_and_a_wiring_for_each():
    s = adapter.scene()
    assert list(s["boards"]) == ["main", "c2000", "esp32s3", "rpi5"] == ["main", *runner.BOARDS]
    assert set(s["wiring"]) == {"drive", *runner.BOARDS}                    # no cable between boards: there is one
    for board in runner.BOARDS:
        w = s["wiring"][board]
        control, *others = (x["sheath"]["points"] for x in w["looms"])
        assert control[0][:2] == [0.215, 0.43] and min(p[1] for p in control) > 0.24    # one piece from the gland of the drive to the board, over the duct
        assert len(others) == 2 and all(p[0][1] < 0.24 for p in others)     # the encoder and the supply of the board come out of the duct
        into = {x["wires"]["into"] for x in w["looms"] if "wires" in x}
        assert into <= {f["name"] for f in w["fittings"]} and any(f["kind"] == "usb" for f in w["fittings"])
        assert all("board" in p for x in w["looms"] if "wires" in x for p in x["wires"]["path"])
    assert "no pin of any board is defined" in adapter.data()["note"]
    assert adapter.data()["setup"]["topology"] == "one" and "topology" not in (scene._DIR / "bench.html").read_text(encoding="utf-8")


def test_the_scales_of_the_map_can_be_told_from_what_is_behind():
    """K25: the lowest colours were lost on the background."""
    js, css = ((scene._DIR / n).read_text(encoding="utf-8") for n in ("map.js", "bench.css"))
    assert all(c in css for c in w13_map_look.BACKGROUND)
    scales = [re.findall(r'"(#[0-9a-f]{6})"', re.search(rf"{n} = \[(.*?)\]", js)[1]) for n in ("HOT", "COOL", "SIDES")]
    assert all(len(s) == 3 and min(w13_map_look.contrast(c, b) for c in s for b in w13_map_look.BACKGROUND) >= 3 for s in scales)
    assert adapter.scene()["map"]["pulsation"] == [1, 100]


def test_the_data_of_the_page_covers_every_mode_fault_event_and_trip():
    d = adapter.data()
    assert set(d["event_text"]) == set(engine.EVENTS.values())
    assert [f["code"] for f in d["faults"]] == list(range(len(engine.FAULTS)))
    assert set(d["signals"]) <= set(engine.SIGNALS)
    assert len(d["modes"]) == 13 and d["trips"] == {str(b): n for b, n in cbridge.TRIPS.items()}
    text = adapter.CONTROLLER.read_text(encoding="utf-8").splitlines()
    for name, (a, b) in d["code"]["regions"].items():
        assert name in text[a - 1] and text[b - 1] == "}"
    json.dumps(d)


def test_the_page_says_what_is_simulated_assumed_and_not_measured():
    d, html, js = adapter.data(), (scene._DIR / "bench.html").read_text(encoding="utf-8"), scene.script()
    assert "SIMULATED" in html and "rotation shown slower than simulated" in js
    assert "no alignment yet" in d["note"] and "assumed" in d["note"] and "not modelled" in d["note"]
    assert "Not modelled" in js and "uncalibrated" in js and "Rigid shaft, derived" in js and "not a life prediction" in js
    assert all(b["timing"] == "not measured on the board" for b in d["boards"].values())
    assert d["boards"]["c2000"]["fixed"] == "Same C sources as the board. Compiled here for this computer, not running on the board."
    assert all("not running on the board" in b["fixed"] and b["firmware"].startswith("Today ") and "simulation" in b["firmware"] or "emulator" in b["firmware"] for b in d["boards"].values())
    assert "is assumed: not measured on this board" in js and "not a vibration level: vibration is not modelled" in js      # one board for everything, and the third map
    assert d["suggestion"] == "AI SUGGESTION — REQUIRES VERIFICATION"
    words = re.sub(r"aria-live|data-live[-\w]*|dataset\.live|live_k", "", html) + json.dumps({k: d[k] for k in ("note", "motor_note", "resistor_note", "event_text", "modes", "ageing", "boards")})
    assert not re.search(r"\blive\b|real[- ]time|production ready|hardware verified", words, re.I)


VALUES = {"t": 3.0, "phase": 3, "trips": 0, "first_trip": 0, "windows_scored": 2, "windows_over": 0, "det_alarm": 0, **{f"e_{k}": 1.0 for k in ("source", "returned", "resistor", "copper", "load", "friction")}, "reference_age": None}


def _saved(**change) -> dict:
    n = len(engine.SIGNALS)
    return {"setup": runner.setup(mode="s5"), "commands": [[0, 1, 1, 0, 0], [15000, 2, 0, 0, 0]], "periods": 30000, "state_hash": "0" * 16, "engine_sha256": "x", "overview": {"bin_s": 0.1, "n": 2, "signals": list(engine.SIGNALS), "data": [0.0] * (2 * n * 3)},
            "events": [{"t_s": 0.0, "event": "power_on", "a": 0, "b": 0}], "values": VALUES, **change}


def test_a_saved_run_is_checked_before_anything_uses_it():
    r = adapter.check_saved(_saved())
    assert r["commands"][1] == [15000, 2, 0.0, 0.0, 0.0] and len(r["overview"]["t_s"]) == 2
    for bad in ({"periods": -1}, {"periods": 10**12}, {"commands": [[0, 99, 0, 0, 0]]}, {"commands": [[0, 1, float("nan"), 0, 0]]}, {"commands": [[40000, 1, 1, 0, 0]]}, {"state_hash": "../../etc"}, {"setup": {"mode": "nope"}}, {"overview": {"bin_s": 0.1, "n": 3, "signals": list(engine.SIGNALS), "data": [0.0]}},
                {"events": [{"t_s": 0, "event": "<script>", "a": 0, "b": 0}]}, {"values": {}}, {"values": {**VALUES, "phase": 77}}, {"values": {**VALUES, "e_source": None}}):
        with pytest.raises(adapter.SavedRunError):
            adapter.check_saved(_saved(**bad))


def test_the_examples_are_those_of_the_present_engine():
    runs = {r["name"]: r for r in report.examples()}
    assert list(runs) == ["S5 with braking resistor", "Open phase at full load", "Current sensor with an offset"]
    for r in runs.values():
        assert r["engine_sha256"] == engine.sources_sha256(), "run scripts/build_testbench_examples.py"
        assert runner.reproduce(r)["status"] == ("reproduced on this computer" if engine.available()[0] else "not checked here")
    assert runs["S5 with braking resistor"]["summary"]["energy_j"]["resistor"] > 1000 and not runs["S5 with braking resistor"]["summary"]["trips"]
    assert runs["Open phase at full load"]["summary"]["trips"] == ["open_phase"] and not runs["Current sensor with an offset"]["summary"]["trips"]


def test_a_changed_run_is_not_reproduced():
    r = report.examples()[1]
    assert runner.reproduce({**r, "engine_sha256": "other"})["status"] == "not checked here"
    if engine.available()[0]:
        assert runner.reproduce({**r, "setup": {**r["setup"], "seed": 99}})["status"] == "different"


def test_the_report_says_what_was_assumed_and_what_is_not_modelled():
    text = report.markdown(report.examples()[2], "Test", "not checked")
    for words in ("**SIMULATED.**", "uncalibrated", "What is assumed", "What is not modelled", "vibration", "fault injected", "TI C2000 alone", "is assumed, not measured", "AI SUGGESTION — REQUIRES VERIFICATION", "nothing is certified", "Repetition: not checked"):
        assert words in text, words


def test_the_report_tells_a_trip_that_a_rearm_cleared_and_shortens_the_routine():
    """The report of 2026-12-27 said "Trips: none" after a trip and a rearm: it read the state at the end."""
    from driveflow.twin.testbench import report

    r = next(x for x in report.examples() if any(e["event"] == "trip" for e in x["events"]))
    r = {**r, "summary": {**r["summary"], "trips": []}}
    text = report.markdown(r)
    assert f"| Trips during the run | {report.trips_seen(r['events'])} |" in text and "| Trips active at the end | none |" in text
    routine = [{"t_s": float(i), "event": "segment", "a": 0.0, "b": float(i)} for i in range(500)]
    text = report.markdown({**r, "events": [*routine, *r["events"]]})
    assert "The run recorded" in text and "changes of segment" in text and "| trip: " in text and text.count("segment 1, cycle") < 40
