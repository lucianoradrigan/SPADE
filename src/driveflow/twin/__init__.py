"""Motor twin of a PMSM drive.

The drive with its non-idealities, the controllers tuned or trained on it, their portable C export and
the go/no-go gate (round 2026-12-26, docs/MOTOR_TWIN.md).

Everything here is SIMULATED. The plants of driveflow.sim are not modified or replaced: the twin is
new code that is compared with ``pmsm_v1`` (decision D5)."""
