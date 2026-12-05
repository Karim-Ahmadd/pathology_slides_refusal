"""M5 compute record for the paper (prompts/next.md Phase 4 item 6): provider, GPU, CPU / RAM / disk, CUDA and driver,
Docker image, GPU-hours per phase and per pipeline step, total cost. CPU, no network.

Inputs (all written during Phases 2-3; nothing is estimated here):
  cloud/state/instance_<id>_destroyed.json   per rented instance: offer, $/h at creation, caps (git-ignored state;
                                             copied into the output so the record is committed)
  cloud/state/guard.log                      guard ticks: billed hours and spend per instance (last tick before destroy)
  results/m5/cost/offers_*.json              the offer listings saved when renting (machine specification)
  cloud/rule.yaml                            the approved rule (Docker base image pinned by digest)
  results/m5/remote/<id>/{gpu.txt, setup_timing.csv, job_timing.csv, track_m_slides.csv, trident_slides.csv,
                          track_t/titan_slides.csv, study_env_freeze.txt}
Writes results/m5/compute/compute_record.json and instances.csv.

    python scripts/m5_compute_record.py --update     # needs the git-ignored cloud/state of the renting machine
"""

from __future__ import annotations

import glob
import json
import re
import sys
from pathlib import Path

import pandas as pd
import yaml

STATE = Path("cloud/state")
REMOTE = Path("results/m5/remote")
OUT = Path("results/m5/compute")
TICK = re.compile(r"^(\S+) tick: instance (\d+) status (\w+), ([\d.]+) h, ~\$([\d.]+) spent, credit \$([\d.]+)")
CREATED = re.compile(r"^(\S+) created instance (\d+) \(offer (\d+), \$([\d.]+)/h, job (\w+)\)")
DESTROYED = re.compile(r"^(\S+) DESTROYED instance (\d+) \(verified\): (.*)$")


def guard_events(log: Path) -> dict[int, dict]:
    ev: dict[int, dict] = {}
    for line in log.read_text(encoding="utf-8").splitlines():
        if m := CREATED.match(line):
            ev.setdefault(int(m[2]), {})["created_utc"] = m[1]
        elif m := TICK.match(line):
            e = ev.setdefault(int(m[2]), {})
            e.update({"last_tick_utc": m[1], "billed_hours": float(m[4]), "spent_usd": float(m[5]),
                      "credit_after_usd": float(m[6])})
            e["ticks"] = e.get("ticks", 0) + 1
        elif m := DESTROYED.match(line):
            ev.setdefault(int(m[2]), {}).update({"destroyed_utc": m[1], "destroy_reason": m[3]})
    return ev


def offer_spec(offer_id: int) -> dict:
    keep = ("gpu_name", "num_gpus", "gpu_ram", "cpu_name", "cpu_cores_effective", "cpu_ram", "disk_space", "disk_name",
            "cuda_max_good", "driver_version", "dph_total", "inet_down", "inet_up", "reliability", "geolocation",
            "machine_id")
    for f in sorted(glob.glob("results/m5/cost/offers_*.json")):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        for o in (d.get("offers", []) if isinstance(d, dict) else d):
            if isinstance(o, dict) and o.get("id") == offer_id:
                return {"source": Path(f).as_posix(), **{k: o[k] for k in keep if k in o}}
    return {}


def run_timing(d: Path) -> dict:
    out = {}
    if (d / "setup_timing.csv").is_file():
        st = pd.read_csv(d / "setup_timing.csv", header=None, names=["step", "seconds"])
        out["setup_seconds"] = {r.step: int(r.seconds) for r in st.itertuples()}
    if (d / "gpu.txt").is_file():
        g = [x.strip() for x in (d / "gpu.txt").read_text(encoding="utf-8").strip().split(",")]
        out["gpu_reported"] = {"name": g[0], "memory": g[1], "driver": g[2]} if len(g) == 3 else g
    rounds = [d] + sorted(p for p in d.glob("retry*") if p.is_dir())
    tm = pd.concat([pd.read_csv(r / "track_m_slides.csv") for r in rounds if (r / "track_m_slides.csv").is_file()])
    ok = tm[tm.status == "ok"]
    out["track_m"] = {"slide_rows_all_rounds": int(len(tm)), "ok_rows": int(len(ok)),
                      "download_hours": round(float(tm.t_download.sum()) / 3600, 2),
                      "encode_hours_4_encoders_with_layers": round(float(ok.t_encode.sum()) / 3600, 2),
                      "mosaic_hours": round(float(ok[["t_mask", "t_hist", "t_mosaic", "t_read"]].sum().sum()) / 3600, 2),
                      "bytes_downloaded_ok_slides": int(ok.bytes.sum())}
    tri = pd.concat([pd.read_csv(r / "trident_slides.csv") for r in rounds if (r / "trident_slides.csv").is_file()])
    b = tri[tri.batch.notna() & (tri.batch.astype(str) != "")].drop_duplicates("batch")
    out["trident_own_extraction"] = {"batches": int(len(b)), "hours": round(float(b.batch_seconds.sum()) / 3600, 2),
                                     "slides_ok": int((tri.status == "ok").sum())}
    tt = d / "track_t" / "titan_slides.csv"
    if tt.is_file():
        t = pd.read_csv(tt)
        out["track_t_titan_hours"] = round(float(t.seconds.sum()) / 3600, 3)
    fz = d / "study_env_freeze.txt"
    if fz.is_file():
        pins = [ln for ln in fz.read_text(encoding="utf-8").splitlines() if re.match(r"^(torch|timm|numpy)==", ln)]
        out["study_env_pins"] = pins
    return out


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--update", action="store_true", help="overwrite the committed record (original machine only)")
    args = ap.parse_args(argv)
    if not (STATE / "guard.log").is_file() or not list(STATE.glob("instance_*_destroyed.json")):
        print("no cloud/state (git-ignored guard state, e.g. a fresh clone): the committed "
              "results/m5/compute/compute_record.json is kept")
        return 0
    if (OUT / "compute_record.json").is_file() and not args.update:
        print("results/m5/compute/compute_record.json exists: pass --update to rebuild it from cloud/state")
        return 0
    rule = yaml.safe_load(Path("cloud/rule.yaml").read_text(encoding="utf-8"))
    ev = guard_events(STATE / "guard.log")
    insts = []
    for f in sorted(STATE.glob("instance_*_destroyed.json")):
        s = json.loads(f.read_text(encoding="utf-8"))
        iid = int(s["instance_id"])
        e = ev.get(iid, {})
        insts.append({"instance_id": iid, "job": s["job"], "phase": {"smoke": "Phase 2 smoke test",
                                                                     "full": "Phase 3 full extraction"}[s["job"]],
                      "offer_id": s["offer_id"], "dph_at_create": s["dph_at_create"], "created_utc": s["created_utc"],
                      "time_limit_h": s["time_limit_h"], "cost_cap_usd": s["cost_cap_usd"],
                      "credit_floor_usd": s["credit_floor_usd"], **e})
    inst = pd.DataFrame(insts)
    OUT.mkdir(parents=True, exist_ok=True)
    inst.to_csv(OUT / "instances.csv", index=False, lineterminator="\n")
    rec = {"provider": "vast.ai (on-demand instances, approved rule cloud/rule.yaml)",
           "docker_base_image": rule["machine"]["image"] if "machine" in rule else rule.get("image"),
           "instances": insts,
           "machines": {str(i["offer_id"]): offer_spec(int(i["offer_id"])) for i in insts},
           "runs": {str(i["instance_id"]): run_timing(REMOTE / str(i["instance_id"]))
                    for i in insts if (REMOTE / str(i["instance_id"])).is_dir()},
           "totals": {"billed_hours": round(float(inst.billed_hours.sum()), 2),
                      "spent_usd": round(float(inst.spent_usd.sum()), 2)},
           "phase4": "laptop CPU only (Docker image pathorefusal:0.3.0); no rental"}
    (OUT / "compute_record.json").write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(rec["totals"]), {k: v.get("gpu_name") for k, v in rec["machines"].items()})
    return 0


if __name__ == "__main__":
    sys.exit(main())
