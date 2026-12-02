"""M5 cost estimate (Phase 1, before any rental; recomputed after the Phase 2 smoke test with measured numbers).

Inputs: a read-only offer search saved by `cloud/vast.sh search --json` (prices of machines matching the rule), the
committed selection (results/m5/selection/selected.csv: slide count and bytes) and the per-slide time assumptions
below (Phase 1: estimates; Phase 2: replace them with the measured values via --measured).

    python cloud/estimate.py --offers results/m5/cost/offers_2026-12-01.json --out results/m5/cost/estimate_phase1.csv
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import pandas as pd

# low / expected / high assumptions (Phase 1 estimates, stated in the report)
ASSUME = {
    "setup_h": (0.5, 0.75, 1.5),               # env install, weights (~8 GB: 4 encoders + TITAN), gdc-client, checks
    "sec_per_slide": (15, 25, 70),             # streaming: download ~1 GB + mask + 5x histograms + 50 tiles x 4 encoders
    "smoke_slides": (10, 10, 10),
    "track_t_h": (0.3, 0.5, 1.5),              # TRIDENT CONCHv1.5 features (~30 GB) + TITAN inference
    "track_t_gb": (20, 30, 60),
    "weights_gb": (8, 8, 8),
    "retry_share": (0.05, 0.10, 0.25),         # slides re-run after failures
    # v2.17: own TRIDENT CONCHv1.5 extraction (all patches, 512 px at 20x) on the 63 uncovered slides + the 6 check
    # slides (smoke: the 10 smoke slides), plus one TRIDENT model load per batch of 16
    "trident_sec_per_slide": (60, 120, 300),
    "trident_full_slides": (69, 69, 69),
    "trident_smoke_slides": (10, 10, 10),
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offers", required=True)
    ap.add_argument("--selection", default="results/m5/selection/selected.csv")
    ap.add_argument("--measured", help="JSON overriding ASSUME keys with measured [low, exp, high] (after Phase 2)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    offers = json.loads(Path(a.offers).read_text(encoding="utf-8"))["offers"]
    sel = pd.read_csv(a.selection)
    assume = dict(ASSUME)
    if a.measured:
        assume.update({k: tuple(v) for k, v in json.loads(Path(a.measured).read_text()).items()})
    # the billed hourly price adds the disk: storage_cost ($/GB/month) x rule disk / 730 h (smoke run: listed 0.212
    # + 300 GB x 0.20 / 730 = 0.294, exactly the billed price)
    import yaml
    disk = yaml.safe_load(Path("cloud/rule.yaml").read_text(encoding="utf-8"))["machine"]["min_disk_gb"]
    dph = sorted(o["dph_total"] + (o.get("storage_cost") or 0) * disk / 730 for o in offers)
    down = sorted(o["inet_down_cost"] for o in offers)
    price = {"low": dph[0], "exp": dph[len(dph) // 2], "high": dph[-1]}
    bw = {"low": down[0], "exp": down[len(down) // 2], "high": down[-1]}
    n, gb = len(sel), sel.file_size.sum() / 1e9
    rows = []
    for i, case in enumerate(("low", "exp", "high")):
        g = {k: v[i] for k, v in assume.items()}
        smoke_h = (g["setup_h"] + g["smoke_slides"] * g["sec_per_slide"] / 3600
                   + g["trident_smoke_slides"] * g["trident_sec_per_slide"] / 3600)
        smoke_gb = g["weights_gb"] + g["smoke_slides"] * gb / n
        full_h = (g["setup_h"] + n * (1 + g["retry_share"]) * g["sec_per_slide"] / 3600 + g["track_t_h"]
                  + g["trident_full_slides"] * g["trident_sec_per_slide"] / 3600)
        full_gb = g["weights_gb"] + gb * (1 + g["retry_share"]) + g["track_t_gb"]
        for phase, h, d in (("smoke (Phase 2)", smoke_h, smoke_gb), ("full (Phase 3)", full_h, full_gb)):
            rows.append({"case": case, "phase": phase, "hours": round(h, 1), "dph_usd": price[case],
                         "gpu_disk_usd": round(h * price[case], 2), "inbound_gb": round(d),
                         "inbound_usd_per_gb": bw[case], "bandwidth_usd": round(d * bw[case], 2),
                         "total_usd": round(h * price[case] + d * bw[case], 2)})
    t = pd.DataFrame(rows)
    high = t[t.case == "high"].total_usd.sum()
    top_up = 5 * math.ceil(high * 1.25 / 5)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    t.to_csv(a.out, index=False, lineterminator="\n")
    print(t.to_string(index=False))
    print(f"slides {n}, {gb:.0f} GB; offers {len(offers)} (dph {dph[0]:.3f}-{dph[-1]:.3f}); "
          f"high total ${high:.2f} -> recommended top-up ${top_up} (high + 25%, next $5)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
