"""M5 selection (methodology §17): stratified allocation, one DX slide per patient, PathoROB exclusion; cloud rule."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("m5_select", ROOT / "scripts" / "m5_select.py")
m5 = importlib.util.module_from_spec(spec)
sys.modules["m5_select"] = m5
spec.loader.exec_module(m5)


def test_allocate_proportional_largest_remainder():
    # 10 slots over strata of 6, 3, 3 (n = 12): exact 5.0, 2.5, 2.5 -> floors 5, 2, 2; one slot left, tie -> lower code
    q = m5.allocate(pd.Series({"B": 3, "A": 6, "C": 3}), 10)
    assert q.to_dict() == {"A": 5, "B": 3, "C": 2}
    # fewer patients than slots: everyone
    assert m5.allocate(pd.Series({"A": 2, "B": 1}), 60).to_dict() == {"A": 2, "B": 1}


def _files():
    rows = []
    for i in range(8):                                   # 8 patients of diagnosis X at two TSS codes
        pid = f"TCGA-{'AA' if i < 6 else 'BB'}-{i:04d}"
        for dx in ("DX2", "DX1"):
            rows.append({"patient_id": pid, "project": "TCGA-X", "file_id": f"{pid}-{dx}",
                         "file_name": f"{pid}-01Z-00-{dx}.ABC.svs", "file_size": 1, "md5sum": "0",
                         "state": "released", "label": "X"})
    rows.append({"patient_id": "TCGA-AA-9999", "project": "TCGA-X", "file_id": "ts", "file_name":
                 "TCGA-AA-9999-01A-01-TS1.ABC.svs", "file_size": 1, "md5sum": "0", "state": "released", "label": "X"})
    return pd.DataFrame(rows)


def test_select_rules():
    cfg = {"selection": {"dx_marker": "-DX", "max_per_diagnosis": 4, "seed": 5000}}
    pathorob = {"TCGA-AA-0000"}
    sel, info = m5.select(_files(), pathorob, cfg)
    assert "TCGA-AA-0000" not in set(sel.patient_id)                      # PathoROB patient excluded
    assert "TCGA-AA-9999" not in set(sel.patient_id)                      # frozen section (TS) is not a DX slide
    assert len(sel) == 4 and sel.patient_id.is_unique
    assert sel.file_name.str.contains("-DX1.").all()                       # first DX slide by file name
    # 5 AA and 2 BB candidates, 4 slots: exact 2.86 / 1.14 -> 2 + 1, remainder to AA (0.86) -> AA 3, BB 1
    assert sel.patient_id.str[5:7].value_counts().to_dict() == {"AA": 3, "BB": 1}
    again, _ = m5.select(_files(), pathorob, cfg)
    assert again.patient_id.tolist() == sel.patient_id.tolist()           # seed fixed: same selection


def test_committed_selection_is_consistent():
    p = ROOT / "results" / "m5" / "selection" / "selected.csv"
    if not p.is_file():
        pytest.skip("selection not generated")
    s = pd.read_csv(p)
    assert s.patient_id.is_unique and (s.groupby("label").size() <= 60).all() and s.label.nunique() == 21
    assert (s.file_name.str[:12] == s.patient_id).all() and s.file_name.str.contains("-DX").all()


def test_cloud_rule_query_and_approval_flag():
    sys.path.insert(0, str(ROOT / "cloud"))
    import yaml
    import vastctl
    r = yaml.safe_load((ROOT / "cloud" / "rule.yaml").read_text(encoding="utf-8"))
    q = vastctl.query(r)
    assert "gpu_ram>=24" in q and "direct_port_count>=1" in q and "inet_down_cost<=" in q
    assert isinstance(r["approved"], bool)
