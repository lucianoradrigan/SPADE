"""Reference vectors: what a board replays, and what the PC answers. SIMULATED."""

from __future__ import annotations

import numpy as np

from driveflow.twin import cbridge, randomize
from driveflow.twin.export.artifact import c_float, core
from driveflow.twin.plant.twin_plant import PERIOD_S, TwinPlant

CONDITION = 1  # index in ``validation``: any would do, it is only a realistic signal


def record(art: dict, steps: int = 2000, index: int = CONDITION) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(measurements, speed references, expected outputs) of ``steps`` periods: the start-up, a load step
    in the middle and a speed reversal at three quarters, with the C core in the loop."""
    c = randomize.conditions("validation", [index], profile=None)
    c.t_load_s = np.array([0.5 * steps * PERIOD_S])
    plant, ctrl = TwinPlant(), core(art)
    out, rows = plant.reset(art["profile"], c), []
    refs = np.full(steps, 120.0, dtype=np.float32)
    refs[3 * steps // 4:] = -60.0
    for k in range(steps):
        m = cbridge.pack_measured(out.measured)
        rows.append(m)
        duty, enable = ctrl.step_packed(m, refs[k])
        out = plant.step_duty(duty, enable & cbridge.OUT_VALID)
    meas = np.concatenate(rows)
    return meas, refs, core(art).replay(meas, refs)


def c_header(meas, refs, expected, art_id: str) -> tuple[str, str]:
    """``test_vectors.{h,c}`` for the C2000 replay."""
    n = len(meas)
    row = lambda vals: "{" + ", ".join(vals) + "}"
    ms = ",\n".join(row([c_float(m[k]) for k in ("i_a", "i_b", "i_c", "theta_e", "omega_m", "v_dc", "temp_c")] + [f"{int(m['flags'])}UL"]) for m in meas)
    ex = ",\n".join(row([c_float(e[k]) for k in ("duty_a", "duty_b", "duty_c")] + [f"{int(e['enable'])}UL"]) for e in expected)
    note = f"/* Generated: {n} control periods simulated by the SPADE motor twin for {art_id}. SIMULATED. */\n"
    h = note + f'#ifndef TEST_VECTORS_H\n#define TEST_VECTORS_H\n\n#include "spade_ctrl.h"\n\n#define SPADE_TEST_STEPS {n}L\n\nextern const spade_meas_t spade_test_meas[SPADE_TEST_STEPS];\nextern const float spade_test_ref[SPADE_TEST_STEPS];\nextern const spade_out_t spade_test_expected[SPADE_TEST_STEPS];\n\n#endif\n'
    c = note + '#include "test_vectors.h"\n\nconst spade_meas_t spade_test_meas[SPADE_TEST_STEPS] = {\n' + ms + "\n};\n\nconst float spade_test_ref[SPADE_TEST_STEPS] = {\n" + ",\n".join(c_float(r) for r in refs) + "\n};\n\nconst spade_out_t spade_test_expected[SPADE_TEST_STEPS] = {\n" + ex + "\n};\n"
    return h, c
