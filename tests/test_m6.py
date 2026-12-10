"""M6 replication helpers: release allow-list, result comparison, anonymisation, replication index."""
from __future__ import annotations

import gzip
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rel = _load("make_release")
rep = _load("reproduce_experiments")
anon = _load("make_anonymous_copy")
idx = _load("replication_index")


def test_release_allow_list_refuses_gated_embeddings():
    assert rel.allowed("features/resnet50/tcga/chunk_00000.npz")
    assert rel.allowed("features/resnet50_reinhard/tcga_seed0/chunk_00000.npz")
    assert rel.allowed("features/layers/resnet50/tcga/layer1.npy")
    assert rel.allowed("features/m5/track_m/resnet50/study.npy")
    assert rel.allowed("features/m5/track_m/tiles.csv")
    for gated in ("features/conch_v15/tcga/chunk_00000.npz", "features/m5/track_m/uni2_h/study.npy",
                  "features/layers/virchow2/tcga/block11.npy", "features/m5/track_t/titan_final.npy",
                  "features/conch_v15_reinhard/tcga_seed0/chunk_00000.npz", "results/m5/selection/selected.csv"):
        assert not rel.allowed(gated), gated
    # every configured archive path is releasable
    for a in rel.ARCHIVES.values():
        for p in a["paths"]:
            assert rel.allowed(p if p.endswith(".csv") else p + "/x.npy"), p


def test_compare_frames_tolerance_nan_inf_and_text():
    a = pd.DataFrame({"x": [1.0, np.nan, np.inf], "s": ["a", "b", "c"]})
    ok, _ = rep.compare_frames(a, a.copy(), 1e-6, 1e-9)
    assert ok
    b = a.copy()
    b.loc[0, "x"] = 1.0 + 1e-9                                  # inside rtol
    assert rep.compare_frames(b, a, 1e-6, 1e-9)[0]
    b.loc[0, "x"] = 1.001
    assert not rep.compare_frames(b, a, 1e-6, 1e-9)[0]
    c = a.copy()
    c.loc[1, "x"] = 0.0                                         # NaN vs a number
    assert not rep.compare_frames(c, a, 1e-6, 1e-9)[0]
    d = a.copy()
    d.loc[2, "s"] = "z"
    assert not rep.compare_frames(d, a, 1e-6, 1e-9)[0]
    assert not rep.compare_frames(a[["s", "x"]], a, 1e-6, 1e-9)[0]   # column order matters
    assert not rep.compare_frames(a.iloc[:2], a, 1e-6, 1e-9)[0]      # row count


def test_compare_json_ignores_run_metadata_only():
    a = {"n": 3, "auroc": 0.81, "git_commit": "abc", "seconds_total": 12.0, "list": [1, 2]}
    b = {"n": 3, "auroc": 0.81, "git_commit": "def", "seconds_total": 99.0, "list": [1, 2]}
    assert rep._compare_json(a, b, 1e-6, 1e-9)[0]
    assert not rep._compare_json(a, b | {"auroc": 0.82}, 1e-6, 1e-9)[0]
    assert not rep._compare_json(a, b | {"extra": 1}, 1e-6, 1e-9)[0]


def test_partial_rerun_does_not_pass(tmp_path, monkeypatch):
    monkeypatch.setattr(rep, "ROOT", tmp_path)
    for root in ("new", "old"):
        (tmp_path / root / "per_query").mkdir(parents=True)
    df = pd.DataFrame({"split": ["far_seed0"], "v": [1.0]})
    for root in ("new", "old"):
        df.to_csv(tmp_path / root / "per_query" / "far_seed0.csv.gz", index=False)
    df.assign(split="far_seed1").to_csv(tmp_path / "old" / "per_query" / "far_seed1.csv.gz", index=False)
    rows = rep.compare_tree(Path("new"), Path("old"), 1e-6, 1e-9, True)
    assert [r["ok"] for r in rows] == [True, False]             # the missing far_seed1 fails a full comparison
    assert all(r["ok"] for r in rep.compare_tree(Path("new"), Path("old"), 1e-6, 1e-9, True, full=False))


def test_anonymiser_replaces_and_finds_leftovers(tmp_path):
    rp = {"Jane Example": "[author]", "jexample": "[anonymous]", "LAU": "[institution]"}
    counts: dict[str, int] = {}
    text = "By Jane Example (jexample), LAU.\nCo-Authored-By: Someone <x@y.z>\nCLAUDE.md stays\n"
    out = anon.replace_text(text, rp, counts)
    assert "Jane" not in out and "jexample" not in out and "Co-Authored-By" not in out
    assert "[institution]" in out and "CLAUDE.md stays" in out           # LAU only as a whole word
    (tmp_path / "ok.txt").write_text(out, encoding="utf-8")
    (tmp_path / "left.csv.gz").write_bytes(gzip.compress(b"name\nJane Example\n"))
    hits = anon.leftovers(tmp_path, rp)
    assert hits == ["left.csv.gz: Jane Example"]


def test_anonymiser_removes_names_in_any_order():
    """M6d: every word of a listed full name is replaced on its own too ("Surname, Given" in the Zenodo creators)."""
    rp = anon.PUBLIC_IDENTIFIERS
    names = [k for k, v in rp.items() if v in ("[author]", "[supervisor]") and " " in k and "," not in k
             and not k.startswith("Dr.")]
    assert names
    for k in names:
        words = [w for w in k.replace(".", " ").split() if len(w) > 2]
        text = f"{words[-1]}, {' '.join(words[:-1])}\n{words[0]}\n"        # reversed, and the given name alone
        out = anon.replace_text(text, rp, {})
        assert not any(w.lower() in out.lower() for w in words), out


def test_anonymiser_covers_both_spellings_of_the_supervisor():
    """M6f: the replacement list holds both spellings of the supervisor's given name, each also on its own."""
    rp = anon.PUBLIC_IDENTIFIERS
    given = {k for k in rp if " " not in k and rp[k] == "[supervisor]" and k != "Watfa"}
    assert len(given) == 2                                    # the two spellings, searched on their own as well
    for g in given:
        out = anon.replace_text(f"Watfa, {g} K.; Dr. {g} K. Watfa; {g}\n", rp, {})
        assert g.lower() not in out.lower() and "watfa" not in out.lower(), out


def test_anonymiser_replaces_commit_hashes_full_and_short(tmp_path):
    full = "0123456789abcdef0123456789abcdef01234567"
    h = anon.CommitHashes([full, "fedcba9876543210fedcba9876543210fedcba98"])
    text = (f'{{"git_commit": "{full}"}}\ncommit 0123456 and 0123456789ab, upper 0123456789ABCDEF\n'
            "not ours: 0123457 bdeeb74 / too short 012345 / inside a word x0123456 or 0123456z\n")
    out, n = h.replace(text)
    assert n == 4
    assert out.count(anon.HASH_PLACEHOLDER) == 4
    assert "0123457" in out and "bdeeb74" in out and "012345 " in out          # other hex tokens untouched
    assert "x0123456" in out and "0123456z" in out                             # whole tokens only
    assert h.find(out.encode()) == []
    (tmp_path / "run.json").write_text(text, encoding="utf-8")
    (tmp_path / "r.csv.gz").write_bytes(gzip.compress(b"commit\nfedcba9\n"))
    hits = anon.leftovers(tmp_path, {}, h)
    assert [x for x in hits if x.startswith("r.csv.gz")] == ["r.csv.gz: commit hash fedcba9…"]   # inside gzip
    assert sum(x.startswith("run.json") for x in hits) == 4               # one hit per distinct form (full, short, ...)


def test_anonymiser_spares_decimals_and_strict_leftover_check(tmp_path):
    p = "246" + "8135"                         # an all-digit fake hash, assembled so this file passes the copy check
    h = anon.CommitHashes([p + "4" + "0" * 32])
    text = f"auroc 0.{p}4 and {p}.5; commit `{p}`\n"
    out, n = h.replace(text)
    assert n == 1 and f"0.{p}4" in out and f"{p}.5" in out and "`anonymised-commit`" in out
    assert h.find_strict(out.encode()) == []                      # decimals are not hashes for the check either
    # the stricter check also catches hashes glued to letters, which the replacement rule leaves alone
    assert h.find_strict(f"describe g{p} and x{p}4_".encode()) == [p, p + "4"]
    assert h.find_strict(("a" * 7 + "0" * 57).encode()) == []     # a SHA-256 digest is not checked by its prefix


def test_anonymiser_flags_emails_and_github_owners(tmp_path):
    at, gh = "@", "github" + ".com/"          # assembled at run time, so this file itself passes the leftover search
    (tmp_path / "a.md").write_text(f"mail me: someone{at}uni.edu; see https://{gh}someowner/repo and "
                                   f"https://{gh}mahmoodlab/TRIDENT; noreply@anthropic.com\n", encoding="utf-8")
    hits = anon.leftovers(tmp_path, {})
    assert len(hits) == 2 and any(f"{gh}someowner" in x for x in hits) and any("***@uni.edu" in x for x in hits)


def test_demographics_describe_hand_computed(tmp_path):
    dem = _load("demographics")
    csv = tmp_path / "c.csv"
    csv.write_text("patient_id,gdc_record,case_id,project,sex_at_birth,gender,age_at_index,days_to_birth\n"
                   "P1,True,a,X,female,,40,\n"
                   "P2,True,b,X,,male,,-21915\n"          # sex from gender; age 21915/365.25 = 60.0
                   "P3,True,c,X,unknown,,80,\n"           # sex missing
                   "P4,False,,,,,,\n", encoding="utf-8")  # no GDC record: counted, not dropped
    clin = dem.clinical_table(csv, 365.25)
    part = pd.DataFrame({"patient_id": ["P1", "P2", "P3", "P4"], "hospital": ["H1", "H1", "H2", "H2"],
                         "label": ["d1", "d2", "d2", "d2"]})
    s = dem.describe(part, clin, min_cell=1)
    assert s["n_patients"] == 4 and s["n_without_gdc_record"] == 1
    assert s["age_median"] == 60.0 and s["age_q1"] == 50.0 and s["age_q3"] == 70.0
    assert s["n_female"] == 1 and s["n_male"] == 1 and s["pct_female"] == 50.0
    assert s["n_missing_age"] == 1 and s["n_missing_sex"] == 2
    assert s["n_hospitals"] == 2 and s["n_diagnoses"] == 2
    assert s["suppressed_small_cell"] is False
    small = dem.describe(part.iloc[:3], clin, min_cell=10)                 # n = 3 < 10: no age / sex values
    assert small["suppressed_small_cell"] is True and small["n_patients"] == 3 and small["n_hospitals"] == 2
    assert all(pd.isna(small[k]) for k in dem.SUPPRESSED)


def test_manifest_parses_and_lists_the_clinical_download():
    import yaml
    m = yaml.safe_load((ROOT / "data" / "MANIFEST.yaml").read_text(encoding="utf-8"))
    e = [s for s in m["sources"] if s.get("name") == "gdc-clinical-split-patients"]
    assert len(e) == 1 and len(e[0]["sha256"]) == 64 and e[0]["size_bytes"] > 0


def test_replication_index_is_current():
    text, n = idx.render()
    assert n > 0
    assert (ROOT / "docs" / "replication_index.md").read_text(encoding="utf-8") == text, \
        "docs/replication_index.md is stale: run python scripts/replication_index.py"


def test_anonymiser_replaces_the_zenodo_doi():
    """P2: the reserved Zenodo DOI identifies the authors; every form is replaced, a data decimal is not touched."""
    rp = anon.PUBLIC_IDENTIFIERS
    num = "2502" + "7591"                           # assembled at run time: the copy must not carry the record number
    rec = "zenodo." + num
    text = f"https://doi.org/10.5281/{rec} (reserved); doi:10.5281/{rec}; record {rec}; auroc 0.{num}\n"
    out = anon.replace_text(text, rp, {})
    assert rec not in out and out.count("[DOI]") == 3
    assert f"0.{num}" in out                         # the bare record number is not a replacement key
