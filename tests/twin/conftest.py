import pytest

from driveflow.twin.control.foc import design
from driveflow.twin.export import artifact
from driveflow.twin.profile import MotorProfile


@pytest.fixture(scope="session")
def stock():
    return MotorProfile.load("spade_pmsm_stock")


@pytest.fixture(scope="session")
def foc_artifact(tmp_path_factory, stock):
    """Folder of the FOC designed from the stock profile. Read only: a test that edits it copies it."""
    return artifact.create(tmp_path_factory.mktemp("artifact") / "foc", stock, design(stock), name="foc")
