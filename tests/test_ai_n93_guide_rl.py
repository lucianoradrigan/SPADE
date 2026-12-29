"""AI-N93: the Algorithm Guide sends reinforcement learning to RL Lab, which exists."""

from driveflow.viz.adapters import guide_adapter as ga


def test_the_guide_opens_rl_lab_for_reinforcement_learning():
    rec = ga.recommend("control", "model_free_control", "simulated", ga.load_guide())
    assert rec.page == "app_pages/rl_lab.py"
    env = ga.recommend("control", "rl_environment", "simulated", ga.load_guide())
    assert not any("not part of this version" in x for x in env.limitations)
