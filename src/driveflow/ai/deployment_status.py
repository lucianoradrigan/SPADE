"""Edge-deployment lifecycle of a run directory, from evidence only (AUDIT AI-10, Q21/Q22).

A `model.tflite` next to the weights proves that an export happened -- nothing more. It does not
prove the model runs on an ESP32 / Raspberry Pi 5, nor its latency, RAM/Flash or post-quantization
accuracy. The lifecycle is therefore explicit and each stage needs its own evidence:

    exported -> static_compatibility_passed -> bench_verified -> hardware_verified -> production_approved

- `exported` is read from the filesystem (model.tflite exists).
- Quantization is read from the .tflite itself (input/output tensor dtypes and whether any
  float16 constant tensors exist) -- not assumed from the tier name.
- Every later stage is "not_verified" unless an optional `deployment_evidence.json` in the run
  directory records it (board, runtime version, latency/RAM/flash, accuracy-after-quantization,
  who/when). No such file exists in this repository today, so no run is shown as hardware-verified.

The C2000 export is a separate artifact of the same run (<run>/c2000/, ai/c2000_export.py), with its
own evidence file: a measurement on that board says nothing about the run's model.tflite.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

STAGES = ("exported", "static_compatibility_passed", "bench_verified", "hardware_verified", "production_approved")
EVIDENCE_FILE = "deployment_evidence.json"
C2000_DIR = "c2000"


def tflite_op_names(path) -> list:
    """Distinct operator names in a .tflite file. 'Flex*' ops need the TF Select delegate: absent
    from TFLite Micro (ESP32) and from the plain tflite-runtime / LiteRT wheels."""
    from tensorflow.lite.python import schema_py_generated as schema

    m = schema.ModelT.InitFromObj(schema.Model.GetRootAsModel(Path(path).read_bytes(), 0))
    by_code = {v: k for k, v in vars(schema.BuiltinOperator).items() if not k.startswith("_")}
    names = set()
    for sub in m.subgraphs:
        for op in sub.operators or []:
            code = m.operatorCodes[op.opcodeIndex]
            names.add(code.customCode.decode() if code.customCode else by_code.get(max(code.builtinCode, code.deprecatedBuiltinCode), "?"))
    return sorted(names)


@lru_cache(maxsize=64)
def _inspect_tflite(path: str, mtime: float) -> dict:
    try:
        from driveflow.ai.litert import load_interpreter

        interp = load_interpreter(path)
        ins = [str(d["dtype"].__name__) for d in interp.get_input_details()]
        outs = [str(d["dtype"].__name__) for d in interp.get_output_details()]
        tensor_types = {str(t["dtype"].__name__) for t in interp.get_tensor_details()}
    except Exception as exc:  # unreadable / incompatible file is itself a finding
        return {"readable": False, "error": str(exc)}
    if "int8" in ins and "int8" in outs:
        quant = "INT8 (full integer, int8 I/O)"
    elif "float16" in tensor_types:
        quant = "FP16 weights (float32 I/O)"
    else:
        quant = "FP32 or dynamic-range (not full-integer)"
    try:
        flex = [o for o in tflite_op_names(path) if o.startswith("Flex")]
    except Exception:
        flex = None
    return {"readable": True, "input_dtypes": ins, "output_dtypes": outs, "quantization": quant, "flex_ops": flex}


def c2000_status(run_dir) -> dict | None:
    """The run's C2000 kit: its manifest, plus hardware_run.json and deployment_evidence.json when
    scripts/edge_benchmark/c2000_collect.py wrote them. None if the run has no kit."""
    kit = Path(run_dir) / C2000_DIR
    if not (kit / "manifest.json").exists():
        return None
    from driveflow.models.common.windowing import run_sample_rate_hz

    manifest = json.loads((kit / "manifest.json").read_text(encoding="utf-8"))
    metrics_path = Path(run_dir) / "metrics.json"
    metrics = json.loads(metrics_path.read_text(encoding="utf-8")) if metrics_path.exists() else {}
    # AI-N26: the run's real input rate, so a kit measured against a 5 kHz budget can be read correctly.
    fs_hz = manifest.get("fs_hz") or run_sample_rate_hz(metrics)
    status = {"kit_dir": kit, "manifest": manifest, "evidence": None, "run": None, "fs_hz": fs_hz, "window_ms": manifest["input_shape"][0] / fs_hz * 1e3}
    for key, name in (("evidence", EVIDENCE_FILE), ("run", "hardware_run.json")):
        if (kit / name).exists():
            status[key] = json.loads((kit / name).read_text(encoding="utf-8"))
    return status


def deployment_status(run_dir) -> dict:
    run_dir = Path(run_dir)
    tflite = run_dir / "model.tflite"
    status = {stage: "not_verified" for stage in STAGES}
    info: dict = {"artifact": None}
    if tflite.exists():
        status["exported"] = "done"
        info["artifact"] = {"path": str(tflite), "size_bytes": tflite.stat().st_size, **_inspect_tflite(str(tflite), tflite.stat().st_mtime)}
    else:
        status["exported"] = "not_exported"
    evidence_path = run_dir / EVIDENCE_FILE
    if evidence_path.exists():
        try:
            evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            evidence = {}
            info["evidence_error"] = "deployment_evidence.json unreadable"
        for stage in STAGES[1:]:
            if evidence.get(stage):
                status[stage] = "done"
        info["evidence"] = evidence
    return {"stages": status, **info, "c2000": c2000_status(run_dir)}
