"""Rebuild every figure and table from the committed result files (`make figures`).

Deletes figures/out/ first, so nothing stale survives, then runs each script in its own process.

    python figures/make_all.py
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = ["table_splits.py", "tables_stage1.py", "table_tile_vs_patient.py", "table_rq1.py", "table_rq1_guarantee.py",
           "fig_risk_coverage.py", "fig_threshold_calibration.py", "primary_score.py", "table_heldout_units.py",
           "tables_stage2.py", "table_rq2_sensitivity.py", "table_stage2_hospitals.py", "fig_stage2.py",
           "tables_stage3.py", "fig_stage3.py", "fig_oracle_centring.py", "fig_m3_encoders.py", "table_cluster_variants.py",
           "table_m7_dev.py", "table_m7.py", "table_vault.py", "fig_data.py", "table_m5.py", "fig_m5.py", "fig_method.py",
           "fig_presentation.py", "table_demographics.py", "table_late_metrics.py",
           "paper_numbers.py"]


def main() -> int:
    shutil.rmtree(HERE / "out", ignore_errors=True)
    for s in SCRIPTS:
        subprocess.run([sys.executable, str(HERE / s)], check=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
