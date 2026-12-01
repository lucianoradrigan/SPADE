"""Beta tester report: the same as `spade doctor --report` (driveflow/beta_report.py, task C7, round 2026-12-01).

    python scripts/beta/collect_report.py [--out spade_beta_report.zip] [--skip-smoke] [--skip-assistant] [--help-contents]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from driveflow.beta_report import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
