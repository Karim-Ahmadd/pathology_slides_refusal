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
    assert vastctl.rental_type(r) == "on-demand"                          # v2.17: on-demand machines only
    with pytest.raises(SystemExit):
        vastctl.rental_type({"machine": {"rental_type": "bid"}})


def test_coverage_matches_slide_id_across_folders():
    # v2.17: match by slide ID (barcode + UUID) in any folder; never swap the selected slide
    sel = pd.DataFrame({"patient_id": ["TCGA-AA-0001", "TCGA-KL-0002", "TCGA-CC-0003", "TCGA-DD-0004"],
                        "label": ["X", "KICH", "X", "X"],
                        "project": ["TCGA-X", "TCGA-KICH", "TCGA-X", "TCGA-X"],
                        "file_name": ["TCGA-AA-0001-01Z-00-DX1.U1.svs", "TCGA-KL-0002-01Z-00-DX1.U2.svs",
                                      "TCGA-CC-0003-01Z-00-DX1.U3.svs", "TCGA-DD-0004-01Z-00-DX1.U4.svs"]})
    release = ["TCGA/TCGA-X/TCGA-AA-0001-01Z-00-DX1.U1.h5",       # same path
               "TCGA/TCGA-RCC/TCGA-KL-0002-01Z-00-DX1.U2.h5",     # same slide, other folder
               "TCGA/TCGA-X/TCGA-CC-0003-01Z-00-DX2.U9.h5",       # another slide of patient CC-0003
               "README.md"]
    cov = m5.coverage_table(sel, release)
    assert cov.status.tolist() == ["release_same_path", "release_other_folder", "other_slide_same_patient",
                                   "no_slide_of_patient"]
    assert cov.feature_source.tolist() == ["release", "release", "own", "own"]
    assert cov.trident_path.tolist()[:2] == release[:2] and cov.trident_path.tolist()[2:] == ["", ""]
    assert (cov.file_name == sel.file_name).all()                          # the selected slide is kept


def test_committed_coverage_counts():
    p = ROOT / "results" / "m5" / "selection" / "trident_coverage.csv"
    if not p.is_file():
        pytest.skip("selection not generated")
    c = pd.read_csv(p)
    assert c.status.value_counts().to_dict() == {"release_same_path": 1177, "other_slide_same_patient": 31,
                                                 "no_slide_of_patient": 32, "release_other_folder": 20}
    assert (c.feature_source == "own").sum() == 63


def test_network_hospitals_excluded_from_group_b():
    hosp = {"S1": {"hospital": "H1", "broker": False}, "Net - H2": {"hospital": "H2", "broker": False, "network": True},
            "S2": {"hospital": "H2", "broker": False}, "B": {"hospital": "Bk", "broker": True}}
    rows = []
    for i, site in enumerate(["S1"] * 3 + ["S2"] * 2 + ["Net - H2"] + ["B"] * 20):
        rows.append({"patient_id": f"P{i}", "label": "X", "source_site": site, "hospital": hosp[site]["hospital"],
                     "broker": hosp[site]["broker"]})
    sel = pd.DataFrame(rows)
    assert m5.network_hospitals(sel, hosp) == {"H2"}
    g = m5.group_b_pool(sel, hosp, min_a_patients=10)
    assert g["group_b_eligible_before_network_rule"] == {"hospitals": 2, "patients": 6}
    assert g["group_b_removed_by_network_rule"] == {"hospitals": 1, "patients": 3}
    assert g["group_b_eligible"] == {"hospitals": 1, "patients": 3}
