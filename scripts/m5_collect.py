"""M5 Phase 4 step 1: analysis set, exclusions and consolidated features (methodology §17; PI decision after Phase 3).

Reads the Phase 3 outputs copied home (configs/m5_run.yaml `extraction`):
  Track M  <run_dir>/track_m_slides.csv + <run_dir>/<retry round>/track_m_slides.csv (the ok row of the latest round
           wins) and one <stem>.npz of mosaic features per ok slide (study embedding + the vault layers, 4 encoders);
  Track T  <run_dir>/track_t/titan_slides.csv and titan.npz (final slide embedding + every block x 3 poolings).
Writes
  results/m5/analysis/patients.csv     one row per selected patient: hospital, broker, network flag, sample type,
                                       feature source, Track M / Track T status, membership of every analysis set
  results/m5/analysis/exclusions.csv   the selected patients outside the main set, with diagnosis, hospital, reason
  results/m5/analysis/collect.json     counts per set, the overlap check, SHA-256 of every input and output array
  features/m5/track_m/tiles.csv        one row per mosaic tile (patient, slide, tile index, origin, colour cluster)
  features/m5/track_m/<encoder>/<layer>.npy   float16 (tiles x d), rows as tiles.csv ("study" = study embedding)
  features/m5/track_t/titan_slides.csv, titan_final.npy (P x 768), titan_layers.npy (P x L x 3 x 768)
Patients are sorted by patient_id; tiles keep the mosaic order of their npz file.

    python scripts/m5_collect.py --config configs/m5_run.yaml
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from refusal.runinfo import git_commit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from m5_select import network_hospitals  # noqa: E402


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def track_m_status(run_dir: Path, rounds: list[str]) -> pd.DataFrame:
    """One row per slide: the row of the latest round that processed it (a round only retries failed slides, so this is
    the ok row if any round succeeded, else the most recent failure reason); with its npz path."""
    rows = []
    for rnd in rounds:
        d = run_dir if rnd == "main" else run_dir / rnd
        t = pd.read_csv(d / "track_m_slides.csv")
        t["round"], t["npz"] = rnd, [str(d / "track_m" / f"{f[:-4]}.npz") for f in t.file_name]
        rows.append(t)
    t = pd.concat(rows, ignore_index=True)
    t["rank"] = t["round"].map({r: i for i, r in enumerate(rounds)})
    last = t.sort_values("rank", kind="mergesort").drop_duplicates("file_name", keep="last")
    ok_any = set(t.loc[t.status == "ok", "file_name"])
    assert ok_any == set(last.loc[last.status == "ok", "file_name"]), "a later round failed a slide that was ok"
    return last.reset_index(drop=True)


def patient_table(cfg: dict) -> pd.DataFrame:
    sel = pd.read_csv(cfg["selection"])
    hosp = yaml.safe_load(Path(cfg["hospitals"]).read_text(encoding="utf-8"))["centres"]
    run = Path(cfg["extraction"]["run_dir"])
    tm = track_m_status(run, cfg["extraction"]["track_m_rounds"])
    tt = pd.read_csv(run / cfg["extraction"]["track_t"] / "titan_slides.csv")
    assert tm.file_name.is_unique and tt.file_name.is_unique
    p = sel[["patient_id", "label", "project", "hospital", "broker", "source_site", "file_name"]].copy()
    p["network_routed"] = p.source_site.map(lambda c: bool(hosp[c].get("network", False)))
    p["sample_type"] = p.file_name.str[13:15]                    # barcode sample type: 01 primary, 06 metastatic
    cov = pd.read_csv(cfg["coverage"])[["file_name", "feature_source"]]
    p = p.merge(cov, on="file_name", how="left")
    p = p.merge(tm[["file_name", "status", "round", "npz"]].rename(columns={"status": "track_m_status",
                                                                          "round": "track_m_round"}),
                on="file_name", how="left")
    p = p.merge(tt[["file_name", "status"]].rename(columns={"status": "track_t_status"}), on="file_name", how="left")
    assert p.feature_source.notna().all() and p.track_m_status.notna().all() and p.track_t_status.notna().all()
    p["trident_status"] = p.file_name.map(trident_status(run, cfg["extraction"]["track_m_rounds"]))
    p["track_m_ok"] = p.track_m_status == "ok"
    p["track_t_ok"] = p.track_t_status == "ok"
    p["in_main"] = p.track_m_ok & p.track_t_ok
    p["in_track_m_all"] = p.track_m_ok
    p["in_track_t_all"] = p.track_t_ok
    p["in_track_t_release"] = p.track_t_ok & (p.feature_source == "release")
    return p.sort_values("patient_id", kind="mergesort").reset_index(drop=True)


def exclusion_reason(r) -> str:
    out = []
    if not r.track_m_ok:
        s = str(r.track_m_status)
        out.append("Track M: no mpp and no 20x/40x objective power in the slide metadata" if "neither openslide.mpp-x"
                   in s else "Track M: GDC download failed (after 3 retry rounds)" if "download failed" in s
                   else f"Track M: {s[:80]}")
    if not r.track_t_ok:
        tri = str(r.trident_status)
        why = ("pyramid-less slide, skipped by our TRIDENT run (its segmentation was OOM-killed)" if tri.startswith(
            "skipped") else "our TRIDENT run failed on the slide" if tri == "failed" else
            "own-extraction slide never downloaded" if r.feature_source == "own" and "download failed" in
            str(r.track_m_status) else "release file missing" if r.feature_source == "release" else "missing")
        out.append(f"Track T: no CONCHv1.5 features ({why})")
    return "; ".join(out)


def trident_status(run_dir: Path, rounds: list[str]) -> pd.Series:
    """Own-extraction TRIDENT status per slide (ok / failed / skipped: ...); the ok row of any round wins."""
    rows = [pd.read_csv(f) for rnd in rounds
            if (f := (run_dir if rnd == "main" else run_dir / rnd) / "trident_slides.csv").is_file()]
    t = pd.concat(rows, ignore_index=True)
    t["ok"] = t.status == "ok"
    return t.sort_values("ok").drop_duplicates("file_name", keep="last").set_index("file_name").status


def collect_track_m(p: pd.DataFrame, out: Path) -> dict:
    """Concatenate the mosaic npz files of every Track M ok patient (sorted by patient_id) per encoder and layer."""
    ok = p[p.track_m_ok]
    first = np.load(ok.npz.iloc[0])
    keys = [k for k in first.files if "/" in k]
    arrays = {k: [] for k in keys}
    tiles = []
    for r in ok.itertuples():
        z = np.load(r.npz)
        assert sorted(k for k in z.files if "/" in k) == sorted(keys), r.file_name
        n = len(z["origins"])
        assert n > 0 and all(len(z[k]) == n for k in keys)
        for k in keys:
            arrays[k].append(z[k])
        tiles.append(pd.DataFrame({"patient_id": r.patient_id, "file_name": r.file_name, "tile": np.arange(n),
                                   "x0": z["origins"][:, 0], "y0": z["origins"][:, 1], "colour": z["colour"]}))
    (out / "track_m").mkdir(parents=True, exist_ok=True)
    t = pd.concat(tiles, ignore_index=True)
    t.to_csv(out / "track_m" / "tiles.csv", index=False, lineterminator="\n")
    sha = {"tiles.csv": sha256(out / "track_m" / "tiles.csv")}
    for k, v in arrays.items():
        enc, layer = k.split("/")
        f = out / "track_m" / enc / f"{layer}.npy"
        f.parent.mkdir(exist_ok=True)
        x = np.concatenate(v)
        assert x.dtype == np.float16 and len(x) == len(t) and np.isfinite(x).all(), k
        np.save(f, x)
        sha[f"{enc}/{layer}.npy"] = sha256(f)
    return {"patients": int(len(ok)), "tiles": int(len(t)), "tiles_per_patient": t.groupby("patient_id").size()
            .describe().round(2).to_dict(), "sha256": sha}


def collect_track_t(p: pd.DataFrame, run: Path, out: Path) -> dict:
    z = np.load(run / "titan.npz")
    stems = [k.split("|")[0] for k in z["keys"]]
    srcs = [k.split("|")[1] for k in z["keys"]]
    idx = pd.Series(np.arange(len(stems)), index=stems)
    ok = p[p.track_t_ok]
    rows = idx.loc[ok.file_name.str[:-4]].to_numpy()
    assert (np.array(srcs)[rows] == ok.feature_source.to_numpy()).all(), "feature source differs from the coverage"
    d = out / "track_t"
    d.mkdir(parents=True, exist_ok=True)
    ok[["patient_id", "file_name", "feature_source"]].to_csv(d / "titan_slides.csv", index=False, lineterminator="\n")
    np.save(d / "titan_final.npy", z["final"][rows].astype(np.float32))
    np.save(d / "titan_layers.npy", z["layers"][rows].astype(np.float32))
    return {"patients": int(len(ok)), "n_blocks": int(z["n_blocks"]), "pools": [str(x) for x in z["pools"]],
            "sha256": {f: sha256(d / f) for f in ("titan_slides.csv", "titan_final.npy", "titan_layers.npy")},
            "input_sha256": {"titan.npz": sha256(run / "titan.npz")}}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/m5_run.yaml")
    ap.add_argument("--no-features", action="store_true", help="tables only (no feature arrays)")
    args = ap.parse_args(argv)
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    p = patient_table(cfg)
    ana = Path(cfg["analysis_dir"])
    ana.mkdir(parents=True, exist_ok=True)
    cols = ["patient_id", "label", "project", "hospital", "broker", "source_site", "network_routed", "sample_type",
            "file_name", "feature_source", "track_m_status", "track_m_round", "trident_status", "track_t_status",
            "track_m_ok",
            "track_t_ok", "in_main", "in_track_m_all", "in_track_t_all", "in_track_t_release"]
    p[cols].to_csv(ana / "patients.csv", index=False, lineterminator="\n")
    ex = p[~p.in_main].copy()
    ex["reason"] = [exclusion_reason(r) for r in ex.itertuples()]
    ex[["patient_id", "label", "hospital", "broker", "feature_source", "track_m_ok", "track_t_ok", "reason"]].to_csv(
        ana / "exclusions.csv", index=False, lineterminator="\n")
    n_m, n_t, n_both = int(p.track_m_ok.sum()), int(p.track_t_ok.sum()), int(p.in_main.sum())
    excl_m, excl_t = int((~p.track_m_ok).sum()), int((~p.track_t_ok).sum())
    both_missing = int((~p.track_m_ok & ~p.track_t_ok).sum())
    assert len(ex) == excl_m + excl_t - both_missing, "exclusion count does not add up"
    hosp = yaml.safe_load(Path(cfg["hospitals"]).read_text(encoding="utf-8"))["centres"]
    sel = pd.read_csv(cfg["selection"])
    info = {"commit": git_commit()[0], "selected": int(len(p)), "track_m_ok": n_m, "track_t_ok": n_t,
            "main_both_tracks": n_both, "excluded": int(len(ex)), "excluded_track_m": excl_m,
            "excluded_track_t": excl_t, "excluded_both_tracks": both_missing,
            "sets": {s: int(p[f"in_{s}"].sum()) for s in cfg["sets"]},
            "network_routed_hospitals": sorted(network_hospitals(sel, hosp)),
            "input_sha256": {"selected.csv": sha256(Path(cfg["selection"])),
                             "track_m_slides.csv": sha256(Path(cfg["extraction"]["run_dir"]) / "track_m_slides.csv")}}
    if not args.no_features:
        out = Path(cfg["features_dir"])
        info["track_m"] = collect_track_m(p, out)
        info["track_t"] = collect_track_t(p, Path(cfg["extraction"]["run_dir"]) / cfg["extraction"]["track_t"], out)
    (ana / "collect.json").write_text(json.dumps(info, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in info.items() if k not in ("track_m", "track_t")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
