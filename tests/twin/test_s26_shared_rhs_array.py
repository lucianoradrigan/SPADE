"""Finding S-26 (fixed 2026-12-26): SCMLSystem's right-hand side returns a new array from every call."""

import numpy as np

from driveflow.control.classical import pmsm_foc


def test_s26_the_right_hand_side_returns_a_new_array():
    system = pmsm_foc.build_pmsm_system()
    system.reset()
    a = system._system_equation(0.0, np.array([10.0, 1.0, 2.0, 0.0]), (1.0, 2.0))
    b = system._system_equation(0.0, np.array([50.0, -3.0, 9.0, 0.0]), (7.0, -2.0))
    assert a is not b and not np.shares_memory(a, b) and not np.array_equal(a, b)
