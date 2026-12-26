"""MT9: multirate software-in-the-loop."""

import numpy as np
import pytest

from driveflow.twin import cbridge, sil
from driveflow.twin.export import artifact
from driveflow.twin.plant.twin_plant import Conditions

pytestmark = pytest.mark.control


def cond(speed=30.0, duration=0.5):
    return Conditions(1, omega_ref_rad_s=speed, load_nm=10.0, t_load_s=0.3, duration_s=duration)


@pytest.mark.parametrize("topology", sil.TOPOLOGIES)
def test_each_topology_reaches_the_speed(foc_artifact, topology):
    r = sil.run(artifact.load(foc_artifact), topology, cond())
    assert not r["trips"] and abs(r["omega"][-300:].mean() - 30.0) < 2.0
    assert (r["messages"]["sent"] == 0) == (topology == "T1")


def test_losing_the_link_ends_with_the_output_off(foc_artifact):
    r = sil.run(artifact.load(foc_artifact), "T2", cond(), cut_link_s=0.25)
    off = (r["enable"] & cbridge.OUT_VALID) == 0
    assert r["trips"] == ["link_loss"] and off[-1] and off[np.argmax(off):].all()


def test_losing_the_raspberry_pi_stops_the_motor_without_a_trip(foc_artifact):
    r = sil.run(artifact.load(foc_artifact), "T3", cond(), cut_rpi_s=0.1)
    assert not r["trips"] and abs(r["omega"][-300:].mean()) < 5.0


def test_same_seed_same_run(foc_artifact):
    a, b = (sil.run(artifact.load(foc_artifact), "T2", cond(duration=0.1), seed=4) for _ in range(2))
    assert np.array_equal(a["omega"], b["omega"])
