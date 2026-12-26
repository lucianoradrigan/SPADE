"""Finding S-26: SCMLSystem's right-hand side returns one shared array."""

import numpy as np
import pytest

from driveflow.control.classical import pmsm_foc


@pytest.mark.xfail(strict=True, reason="S-26: SCMLSystem._system_equation returns the same mutable array from every call, which corrupts SciPy's explicit RK step control")
def test_s26_the_right_hand_side_returns_a_new_array():
    system = pmsm_foc.build_pmsm_system()
    system.reset()
    a = system._system_equation(0.0, np.array([10.0, 1.0, 2.0, 0.0]), (1.0, 2.0))
    b = system._system_equation(0.0, np.array([50.0, -3.0, 9.0, 0.0]), (7.0, -2.0))
    assert a is not b
