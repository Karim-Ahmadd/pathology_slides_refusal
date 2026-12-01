"""M5 slide selection (methodology §17 "Patients and slides"; v2.16). GDC METADATA ONLY: no slide, feature or result.

Steps (constants in configs/m5.yaml ``selection``):
1. GDC /files query: the 21 PathoROB-TCGA projects (TCGA-<abbr> of configs/diagnoses_tcga.yaml), SVS, experimental
   strategy "Diagnostic Slide", open access; FFPE diagnostic slides are the files whose name holds "-DX". The full
   response is stored (gdc_files.json.gz) with the GDC data release, so the selection can be redone offline.
2. Patient = TCGA barcode (first 12 characters, = the GDC case submitter_id). Patients in PathoROB-TCGA are removed
   and the result is asserted disjoint from PathoROB-TCGA.
3. One DX slide per patient: the first by file name.
4. Up to ``max_per_diagnosis`` patients per diagnosis, stratified by tissue-source site (TSS = barcode characters
   6-7): if a diagnosis has more patients, proportional allocation over its TSS strata (floor of max · n_s / n, the
   remaining slots to the largest remainders, ties to the lower TSS code), then a simple random sample within each
   stratum. One numpy generator, seed ``seed``, used for the diagnoses in sorted order and their strata in sorted
   TSS order; candidates sorted by barcode before sampling.
5. Hospital of each selected patient: TSS -> "Source Site" (the pinned public TSS table, configs/tcga_tss_codes.csv)
   -> canonical hospital and broker flag (configs/hospitals_tcga.yaml; the PathoROB centre names are these Source
   Site names). Every selected site must be in the hospital map (asserted).

Writes results/m5/selection/: gdc_files.json.gz, selected.csv (patient, diagnosis, TSS, site, hospital, broker, GDC
file id / name / size / md5), summary.csv (per diagnosis), selection.json (counts, data release, SHA-256s).

    python scripts/m5_select.py --config configs/m5.yaml            # live GDC query
    python scripts/m5_select.py --config configs/m5.yaml --offline  # from the stored GDC response (replication)
    python scripts/m5_select.py --fetch-tss                         # refresh configs/tcga_tss_codes.csv (then pin)
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import html
import json
import re
import sys
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from refusal.runinfo import start_run, write_json

TSS_URL = "https://gdc.cancer.gov/resources-tcga-users/tcga-code-tables/tissue-source-site-codes"
TSS_CSV = Path("configs/tcga_tss_codes.csv")


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fetch_tss(out: Path = TSS_CSV) -> None:
    """Parse the public GDC TSS code table (TSS Code, Source Site, Study Name, BCR) into a CSV."""
    t = urllib.request.urlopen(TSS_URL, timeout=60).read().decode("utf-8")
    rows = []
    for r in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S):
        c = [html.unescape(re.sub("<[^>]+>", "", x)).strip() for x in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", r, re.S)]
        if len(c) == 4:
            rows.append(c)
    df = pd.DataFrame(rows[1:], columns=rows[0])
    assert list(df.columns) == ["TSS Code", "Source Site", "Study Name", "BCR"] and df["TSS Code"].is_unique
    df.to_csv(out, index=False, lineterminator="\n")
    print(f"{len(df)} TSS codes -> {out} (sha256 {sha256(out)})")


def pathorob_patients(data_config: str) -> set[str]:
    """PathoROB-TCGA patient barcodes: from the downloaded metadata, or (replication without the PathoROB data) from
    the committed M2b split files, which list every PathoROB-TCGA patient; both give the same 2,022 barcodes."""
    try:
        from refusal.data.pathorob import load_tile_metadata
        data_cfg = yaml.safe_load(Path(data_config).read_text(encoding="utf-8"))
        return set(load_tile_metadata(data_cfg["root"], "tcga").patient_id.unique())
    except (FileNotFoundError, OSError, ValueError):
        files = sorted(Path("results/splits_v23").glob("*_seed*.csv"))
        assert files, "neither the PathoROB metadata nor results/splits_v23/ is available"
        return set(pd.read_csv(files[0], usecols=["patient_id"]).patient_id)


def coverage_table(sel: pd.DataFrame, release_files: list[str]) -> pd.DataFrame:
    """Methodology §17 amendment v2.17: match each SELECTED slide to the TRIDENT release by its slide ID (file stem =
    barcode + UUID) across ALL folders of the release, not by the expected path. status:
      release_same_path    - the slide's file is at TCGA/<project>/<stem>.h5
      release_other_folder - the same slide is in another folder (e.g. KICH under TCGA-RCC)
      other_slide_same_patient - the release holds only a different slide of the patient (we never swap; extract own)
      no_slide_of_patient  - the release holds nothing for the patient (extract own)
    feature_source = release for the first two, own otherwise. The selected slide is never changed."""
    by_stem = {f.rsplit("/", 1)[1][:-3]: f for f in release_files if f.endswith(".h5")}
    patients = {f.rsplit("/", 1)[1][:12] for f in release_files if f.endswith(".h5")}
    stem = sel.file_name.str.replace(r"\.svs$", "", regex=True)
    expected = "TCGA/" + sel.project + "/" + stem + ".h5"
    found = stem.map(by_stem)                              # NaN when the slide ID is nowhere in the release
    status = np.where(found == expected, "release_same_path",
              np.where(found.notna(), "release_other_folder",
               np.where(sel.patient_id.isin(patients), "other_slide_same_patient", "no_slide_of_patient")))
    cov = sel[["patient_id", "label", "file_name"]].assign(trident_path=found.fillna(""), status=status)
    cov["feature_source"] = np.where(found.notna(), "release", "own")
    return cov


def coverage_info(cov: pd.DataFrame) -> dict:
    own = cov[cov.feature_source == "own"]
    return {"coverage_by_status": cov.status.value_counts().sort_index().to_dict(),
            "selected_release_features": int((cov.feature_source == "release").sum()),
            "selected_own_extraction": len(own),
            "own_extraction_by_label": own.groupby("label").size().to_dict()}


def network_hospitals(sel: pd.DataFrame, hosp: dict) -> set[str]:
    """v2.17: hospitals with >= 1 selected patient routed through a network intermediary (map flag network: true)."""
    return set(sel.loc[sel.source_site.map(lambda c: bool(hosp[c].get("network", False))), "hospital"])


def group_b_pool(sel: pd.DataFrame, hosp: dict, min_a_patients: int = 10, share: float = 0.15) -> dict:
    """Group B feasibility (§8 + v2.17): eligible = not a broker, not network-routed, and passes the §8 rule on its
    own (src/refusal/splits.py _b_rule_ok). Reported before and after the v2.17 network exclusion."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from refusal.splits import _b_rule_ok
    p = sel[["patient_id", "hospital", "broker", "label"]]
    net = network_hospitals(sel, hosp)
    base = [h for h in sorted(p.loc[~p.broker, "hospital"].unique()) if _b_rule_ok(p, {h}, min_a_patients)]
    elig = [h for h in base if h not in net]
    n = lambda hs: int(p.hospital.isin(hs).sum())  # noqa: E731
    return {"group_b_target_patients": round(share * len(p)),
            "group_b_eligible_before_network_rule": {"hospitals": len(base), "patients": n(base)},
            "network_routed_hospitals": sorted(net),
            "network_routed_patients": int(sel.source_site.map(lambda c: bool(hosp[c].get("network", False))).sum()),
            "group_b_removed_by_network_rule": {"hospitals": len(set(base) & net), "patients": n(set(base) & net)},
            "group_b_eligible": {"hospitals": len(elig), "patients": n(elig)}}


def _draw(rng: np.random.Generator, pool: pd.DataFrame, k: int) -> pd.DataFrame:
    pool = pool.sort_values("file_name", kind="mergesort")
    return pool.iloc[np.sort(rng.choice(len(pool), size=min(k, len(pool)), replace=False))]


def smoke_slides(cov: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """configs/m5.yaml track_t.equivalence_check + compute.smoke_test (v2.17): 6 check slides from the release
    (>= 2 GBM, >= 1 KICH, rest at random; seed 5001) and 4 own-extraction slides (2 GBM + 2 other; seed 5002)."""
    eq = cfg["track_t"]["equivalence_check"]["slides"]
    rel, own = cov[cov.feature_source == "release"], cov[cov.feature_source == "own"]
    rng = np.random.default_rng(eq["seed"])
    parts = [_draw(rng, rel[rel.label == lab], k) for lab, k in sorted(eq["min_per_label"].items())]
    taken = pd.concat(parts)
    parts.append(_draw(rng, rel[~rel.file_name.isin(taken.file_name)], eq["n"] - len(taken)))
    check = pd.concat(parts).assign(role="equivalence_check")
    rng = np.random.default_rng(5002)
    gbm = own.label == "Glioblastoma_multiforme"
    extra = pd.concat([_draw(rng, own[gbm], 2), _draw(rng, own[~gbm], 2)]).assign(role="own_extraction")
    out = pd.concat([check, extra])[["patient_id", "label", "file_name", "feature_source", "trident_path", "role"]]
    assert out.file_name.is_unique and len(out) == eq["n"] + 4
    return out.reset_index(drop=True)


def trident_coverage(sel: pd.DataFrame, cfg: dict, out: Path, offline: bool) -> dict:
    """Which selected slides have CONCHv1.5 features in the pinned TRIDENT release: the repo's FILE LIST only (no
    feature is downloaded). Live: writes trident_files.txt (TCGA paths at the revision); offline: reads it.
    Writes trident_coverage.csv (status and feature_source per selected slide)."""
    t = cfg["track_t"]["features"]
    if offline:
        fs = [x for x in (out / "trident_files.txt").read_text(encoding="utf-8").splitlines() if x]
    else:
        from huggingface_hub import HfApi
        fs = sorted(f for f in HfApi().list_repo_files(t["repo"], repo_type=t["repo_type"], revision=t["revision"])
                    if f.startswith("TCGA/"))
        (out / "trident_files.txt").write_text("\n".join(fs) + "\n", encoding="utf-8")
    cov = coverage_table(sel, fs)
    cov.to_csv(out / "trident_coverage.csv", index=False, lineterminator="\n")
    smoke = smoke_slides(cov, cfg).merge(sel[["file_name", "file_id", "file_size", "md5sum"]], on="file_name")
    smoke.to_csv(out / "smoke_slides.csv", index=False, lineterminator="\n")
    return {"trident_revision": t["revision"], "trident_tcga_files": len(fs), **coverage_info(cov),
            "smoke_slides": len(smoke), "smoke_slides_gb": round(smoke.file_size.sum() / 1e9, 2)}


def gdc_query(api: str, projects: list[str], page: int = 5000) -> tuple[list[dict], dict]:
    status = json.loads(urllib.request.urlopen(f"{api}/status", timeout=60).read())
    filt = {"op": "and", "content": [
        {"op": "in", "content": {"field": "cases.project.project_id", "value": projects}},
        {"op": "in", "content": {"field": "data_format", "value": ["SVS"]}},
        {"op": "in", "content": {"field": "experimental_strategy", "value": ["Diagnostic Slide"]}},
        {"op": "in", "content": {"field": "access", "value": ["open"]}}]}
    fields = "file_id,file_name,file_size,md5sum,state,cases.submitter_id,cases.project.project_id"
    hits, start = [], 0
    while True:
        body = json.dumps({"filters": filt, "fields": fields, "format": "JSON", "size": page, "from": start,
                           "sort": "file_name:asc"}).encode()
        req = urllib.request.Request(f"{api}/files", data=body, headers={"Content-Type": "application/json"})
        d = json.loads(urllib.request.urlopen(req, timeout=300).read())["data"]
        hits += d["hits"]
        start += page
        if start >= d["pagination"]["total"]:
            break
    assert len(hits) == d["pagination"]["total"]
    return hits, {"data_release": status.get("data_release"), "api_tag": status.get("tag")}


def files_table(hits: list[dict], proj2label: dict) -> pd.DataFrame:
    rows = []
    for h in hits:
        assert len(h["cases"]) == 1, f"{h['file_name']}: several cases"
        c = h["cases"][0]
        rows.append({"patient_id": c["submitter_id"], "project": c["project"]["project_id"],
                     "file_id": h["file_id"], "file_name": h["file_name"], "file_size": int(h["file_size"]),
                     "md5sum": h["md5sum"], "state": h["state"]})
    f = pd.DataFrame(rows)
    f["label"] = f.project.map(proj2label)
    assert f.label.notna().all()
    assert (f.patient_id.str.len() == 12).all() and f.patient_id.str.startswith("TCGA-").all()
    assert (f.file_name.str[:12] == f.patient_id).all(), "file name does not start with the case barcode"
    return f


def allocate(counts: pd.Series, total: int) -> pd.Series:
    """Proportional allocation with largest remainders (ties: lower stratum code first). counts indexed by code."""
    counts = counts.sort_index()
    n = counts.sum()
    if n <= total:
        return counts.copy()
    exact = counts * total / n
    q = np.floor(exact).astype(int)
    rem = (exact - q).sort_index()
    order = sorted(rem.index, key=lambda s: (-rem[s], s))
    for s in order[: total - int(q.sum())]:
        q[s] += 1
    assert q.sum() == total and (q <= counts).all()
    return q


def select(f: pd.DataFrame, pathorob: set[str], cfg: dict) -> tuple[pd.DataFrame, dict]:
    s = cfg["selection"]
    dx = f[f.file_name.str.contains(s["dx_marker"], regex=False) & (f.state == "released")]
    n_dx_patients = dx.patient_id.nunique()
    per_patient_projects = dx.groupby("patient_id").project.nunique()
    assert (per_patient_projects == 1).all(), "a patient in two projects"
    new = dx[~dx.patient_id.isin(pathorob)]
    one = new.sort_values("file_name", kind="mergesort").groupby("patient_id", sort=True).head(1)   # first by name
    one = one.assign(tss=one.patient_id.str[5:7]).sort_values("patient_id", kind="mergesort")
    rng = np.random.default_rng(s["seed"])
    picked = []
    for label in sorted(one.label.unique()):
        d = one[one.label == label]
        q = allocate(d.groupby("tss").size(), s["max_per_diagnosis"])
        for tss in sorted(q.index):
            cand = d[d.tss == tss].patient_id.sort_values().to_numpy()
            k = int(q[tss])
            take = cand if k == len(cand) else np.sort(rng.choice(cand, size=k, replace=False))
            picked += list(take)
    sel = one[one.patient_id.isin(picked)].reset_index(drop=True)
    assert not set(sel.patient_id) & pathorob, "a selected patient is in PathoROB-TCGA"           # §17 (asserted)
    assert sel.patient_id.is_unique
    info = {"gdc_files": len(f), "dx_files": len(dx), "dx_patients": n_dx_patients,
            "dx_patients_in_pathorob": len(set(dx.patient_id) & pathorob),
            "new_patients": int(one.patient_id.nunique()), "selected": len(sel)}
    return sel, info


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m5.yaml")
    ap.add_argument("--data-config", default="configs/data_pathorob.yaml")
    ap.add_argument("--offline", action="store_true", help="use the stored GDC response")
    ap.add_argument("--fetch-tss", action="store_true", help="refresh configs/tcga_tss_codes.csv and exit")
    args = ap.parse_args(argv)
    if args.fetch_tss:
        fetch_tss()
        return 0
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    s = cfg["selection"]
    out = Path(s["out_dir"])
    start_run(out.relative_to("results").as_posix(), {"m5": cfg}, results_root=Path("results"))
    assert sha256(TSS_CSV) == cfg["hospitals"]["tss_table_sha256"], "TSS table differs from the pinned one"
    diag = yaml.safe_load(Path(cfg["diagnoses"]).read_text(encoding="utf-8"))["diagnoses"]
    proj2label = {f"TCGA-{v['abbr']}": k for k, v in diag.items()}
    assert len(proj2label) == 21
    raw = out / "gdc_files.json.gz"
    if args.offline:
        stored = json.loads(gzip.decompress(raw.read_bytes()))
        hits, rel = stored["hits"], stored["release"]
    else:
        hits, rel = gdc_query(s["gdc_api"], sorted(proj2label))
        out.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({"release": rel, "query_projects": sorted(proj2label), "hits": hits}, sort_keys=True)
        with open(raw, "wb") as fh, gzip.GzipFile(filename="", mode="wb", fileobj=fh, mtime=0) as gz:
            gz.write(payload.encode("utf-8"))
    f = files_table(hits, proj2label)

    pathorob = pathorob_patients(args.data_config)
    assert len(pathorob) == 2022
    sel, info = select(f, pathorob, cfg)

    tss = pd.read_csv(TSS_CSV, dtype=str, keep_default_na=False).set_index("TSS Code")
    hosp = yaml.safe_load(Path(cfg["hospitals"]["map"]).read_text(encoding="utf-8"))["centres"]
    sel["source_site"] = sel.tss.map(tss["Source Site"])
    assert sel.source_site.notna().all(), "TSS code missing from the TSS table"
    missing = sorted(set(sel.source_site) - set(hosp))
    assert not missing, f"sites missing from {cfg['hospitals']['map']}: {missing}"
    sel["hospital"] = sel.source_site.map(lambda c: hosp[c]["hospital"])
    sel["broker"] = sel.source_site.map(lambda c: bool(hosp[c]["broker"]))
    cols = ["patient_id", "label", "project", "tss", "source_site", "hospital", "broker", "file_id", "file_name",
            "file_size", "md5sum"]
    sel = sel[cols].sort_values(["label", "patient_id"], kind="mergesort").reset_index(drop=True)
    sel.to_csv(out / "selected.csv", index=False, lineterminator="\n")
    summ = sel.groupby("label").agg(patients=("patient_id", "size"), tss_codes=("tss", "nunique"),
                                    hospitals=("hospital", "nunique"), gb=("file_size", lambda x: x.sum() / 1e9))
    avail = f[f.file_name.str.contains(s["dx_marker"], regex=False) & ~f.patient_id.isin(pathorob)]
    summ["new_patients_available"] = avail.groupby("label").patient_id.nunique()
    summ.round(2).to_csv(out / "summary.csv", lineterminator="\n")
    # file list only (no feature downloaded); offline replication uses the committed trident_files.txt
    info.update(trident_coverage(sel, cfg, out, offline=args.offline))
    info.update(group_b_pool(sel, hosp))
    info.update({"gdc_release": rel, "selected_bytes": int(sel.file_size.sum()), "diagnoses": int(sel.label.nunique()),
                 "hospitals": int(sel.hospital.nunique()), "brokers_patients": int(sel.broker.sum()),
                 "selected_csv_sha256": sha256(out / "selected.csv"), "gdc_files_sha256": sha256(raw),
                 "tss_table_sha256": sha256(TSS_CSV)})
    write_json(out / "selection.json", info)
    print(json.dumps(info, indent=1))
    print(summ.round(2).to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
