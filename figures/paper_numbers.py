"""Every number that may be quoted in the text, in one file (CLAUDE.md: `make paper-numbers`).

Writes figures/out/paper_numbers.json:
  stage1.<track>.<encoder>.<level>.<metric>[.<score>[.<rule>[.<alpha>]]] -> {mean, ci_low, ci_high, sd_over_seeds,
      n_seeds[, seeds_certified, n_splits]}     from results/<track>/summary.csv (+ thresholds.csv)
  splits.<splits dir>.<split>.<count>            from results/<splits dir>/summary.csv
  stage2.<comparison>.<encoder>.<level>.{delta_auroc.<score> | frozen.<score>.<rule>.<alpha> |
      pooled_fnir.<score>.<fpir>} and stage2.<comparison>.h6.<level>.<score>.<quantity>[.<rule>.<alpha>]
                                                 from results/m4a_stage2/rq2/*.csv
  primary_score.<encoder>                        from figures/out/primary_score.json
  stage2.posthoc.<variant>.<encoder>.<level>.<metric>.<score>[.<rule>.<alpha>]
                                                 from results/m4a_stage2/rq2_posthoc/sensitivity.csv (v2.5 post hoc)
  stage3.decision.<encoder>.<level>.<repair>.<score>.<metric>[.<alpha>]   from results/m4b_stage3/rq3/decisions.csv
  stage3.<encoder>.<level>.<repair>.<metric>.<score>[.<rule>.<alpha>]      from results/m4b_stage3/rq3/repair_metrics.csv
                                                 (main metrics; risk-controlled rule; seen / none / repaired / diff /
                                                 gap closed with CIs)
  stage3_cluster.decision.… / stage3_cluster.<encoder>.…   the same from rq3/{decisions,repair_metrics}_cluster.csv
                                                 (v2.6 hospital-cluster bootstrap; primary for UNI2-h / Virchow2)
  m3.extraction.<encoder>.<field>                from results/m{1,3}_extract_<enc>_tcga_full + m{1,3}_check_<enc>_tcga
  m3.h6.<encoder>.<level>.<score>.<field>        ΔAUROC with patient and cluster CIs, share of margin lost, PathoROB RI
  m3.h6_rank.<level>.<score>.<field>             Spearman ρ (seen AUROC, ΔAUROC) over the encoders (descriptive)
                                                 (M3; computed with the functions of figures/fig_m3_encoders.py)
  m3.h6_pairs.<level>.<metric>.<encoder A>_vs_<encoder B>   v2.8 H6 test (post hoc): A − B with the cluster CI, raw and
                                                 Holm p, from results/m3_h6_pairs/pairs.csv
  cluster_pooled.{rq2.<encoder>.<level>.<score> | h6_pairs.<level>.<metric>.<A>_vs_<B> |
      rq3.<encoder>.<level>.<repair>.<score>}    v2.9 sensitivity (post hoc): pooled-over-seeds cluster bootstrap
                                                 next to the committed values, from results/cluster_pooled/*.csv
  m7.{scores.<encoder>.<site>.<level>.<score> | comparison.<encoder>.<site>.<level>.<candidate> |
      decision.<encoder>.<level>.<candidate> | guarantee.<site>.<encoder>.<candidates>.<alpha>.<rule>}
                                                 M7 evaluation (v2.10 §15b, exploratory), from results/m7/eval/decision/
                                                 and figures/table_m7.py (only when the evaluation exists)
  vault.{scores.<encoder>.<site>.<level>.<score> | comparison.<family>.<encoder>.<site>.<level>.<candidate> |
      decision.<family>.<encoder>.<level>.<candidate> | guarantee.<site>.<encoder>.<candidates>.<alpha>.<rule>}
                                                 vault evaluation (v2.14 §15c, POST-STUDY ADDITION), from
                                                 results/vault/eval/decision/ and figures/table_vault.py (when it exists)
  m5.{cohort | titan_primary | splits.<set>.<split> | scores.<set>.<track>.<encoder>.<site>.<level>.<score> |
      comparisons.<set>.<track>.<family>.<encoder>.<site>.<level>.<candidate> |
      decisions.<set>.<track>.<family>.<encoder>.<level>.<candidate> |
      rq2.<set>.<track>.<encoder>.<level>.<metric>.<score>.<rule>.<alpha> | titan_agreement.<source> | compute.totals}
                                                 M5 TCGA whole-slide track (§17), from results/m5/ and
                                                 figures/table_m5.py (when the M5 decisions exist)
  rq1_guarantee.<track>.<encoder>.<alpha>.<rule> v2.8 guarantee check (post hoc): pooled errors / answered with CP CI,
                                                 per-run CP failures, answered per run (figures/table_rq1_guarantee.py)
plus a sidecar paper_numbers_meta.json (script, commit, input SHA-256).

v2.5: paper_numbers.json keeps only the numbers the text quotes (QUOTED filter below: main tracks, main scores and
rules, CI fields); every number is also in the full export figures/out/paper_numbers_full.json.gz (gzip, mtime 0 so
reruns are byte-identical).

    python figures/paper_numbers.py
"""

from __future__ import annotations

import gzip
import json
import math
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figlib import (OUT, ROOT, RQ2_DIR, STAGE3_DIR, available_tracks, n_seeds_per_level, read_summary,  # noqa: E402
                    write_sidecar)

SPLIT_DIRS = ["splits", "splits_v23", "splits_4x4"]
RQ2_KEYS = {   # file -> columns forming the key after stage2.<comparison>
    "delta_auroc": ["encoder", "level", "@delta_auroc", "score"],
    "frozen_thresholds": ["encoder", "level", "@frozen", "score", "rule", "alpha"],
    "pooled_fnir": ["encoder", "level", "@pooled_fnir", "score", "fpir"],
    "h6": ["@h6", "level", "score", "quantity", "rule", "alpha"],
}


def _part(v) -> str:
    if isinstance(v, float):
        return "" if not math.isfinite(v) else f"{v:g}"
    return str(v)


def _num(v):
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return None
    return round(float(v), 6)


# --- QUOTED filter (v2.5): what goes into paper_numbers.json --------------------------------------------------
Q_TRACKS = {"tile", "patient", "patient_v22splits", "unseen"}
Q_METRICS = {"auroc", "aurc", "fnir_at_fpir_0.05", "fpr_at_95tpr", "risk", "coverage", "false_refusal_rate",
             "top1_macro_f1", "top5_macro_f1", "top5_macro_f1_true_labels", "top5_accuracy", "nomatch_share"}
Q_SCORES = {"r1", "r2", "r3", "maha", "none", "", "hospital_share"}
Q_RULES = {"handset", "risk_controlled", "no_refusal", ""}
Q_FIELDS = {"mean", "ci_low", "ci_high", "n_seeds", "seeds_certified", "n_splits"}
Q_STAGE2_FULL = {"main", "posthoc"}            # stage2.<comparison>: every row; the TCGA 4x4 checks: ΔAUROC only


def quoted(key: str, value) -> tuple[bool, object]:
    """(keep?, value restricted to the quoted fields)."""
    p = key.split(".")
    if p[0] == "stage1":
        track, metric = p[1], p[4]
        score = p[5] if len(p) > 5 else ""
        rule = p[6] if len(p) > 6 else ""
        if track not in Q_TRACKS or metric not in Q_METRICS or score not in Q_SCORES or rule not in Q_RULES:
            return False, None
        return True, {k: v for k, v in value.items() if k in Q_FIELDS}
    if p[0] == "stage2":
        return (p[1] in Q_STAGE2_FULL or "delta_auroc" in p), value
    return p[0] in {"splits", "primary_score", "stage3", "stage3_cluster", "m3", "rq1_guarantee", "cluster_pooled", "m7", "vault", "m5"} and not key.startswith("splits.splits."), value


def main() -> int:
    out: dict[str, dict] = {}
    inputs: list[Path] = []
    for track, d in available_tracks().items():
        s = read_summary(d)
        n = n_seeds_per_level(d)
        inputs.append(d / "summary.csv")
        inputs += sorted(d.glob("*/thresholds.csv"))
        for r in s.itertuples():
            key = ".".join(x for x in ["stage1", track, r.encoder, r.level, r.metric, r.score, r.rule, r.alpha] if x)
            v = {"mean": _num(r.mean), "ci_low": _num(r.ci_low), "ci_high": _num(r.ci_high),
                 "sd_over_seeds": _num(r.sd_over_seeds), "n_seeds": int(r.n_seeds)}
            if r.metric == "risk" and r.alpha and not pd.isna(r.n_not_certifiable):
                v["seeds_certified"] = n[r.level] - int(r.n_not_certifiable)
                v["n_splits"] = n[r.level]
            out[key] = v
    for sd in SPLIT_DIRS:
        f = ROOT / "results" / sd / "summary.csv"
        if not f.is_file():
            continue
        inputs.append(f)
        t = pd.read_csv(f)
        for r in t.to_dict("records"):
            for k, v in r.items():
                if k.endswith(("_patients", "_tiles", "_attempt")) or k.startswith("nomatch_share"):
                    out[f"splits.{sd}.{r['split']}.{k}"] = _num(v)
    for name, cols in RQ2_KEYS.items():
        f = RQ2_DIR / f"{name}.csv"
        if not f.is_file():
            continue
        inputs.append(f)
        for r in pd.read_csv(f).to_dict("records"):
            parts = ["stage2", r["comparison"]] + [c[1:] if c.startswith("@") else _part(r[c]) for c in cols]
            key = ".".join(x for x in parts if x)
            out[key] = {k: (_num(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v)
                        for k, v in r.items() if k not in {"comparison", *cols}}
    post = ROOT / "results" / "m4a_stage2" / "rq2_posthoc" / "sensitivity.csv"
    if post.is_file():
        inputs.append(post)
        for r in pd.read_csv(post).to_dict("records"):
            parts = ["stage2", "posthoc", r["variant"].replace(" ", "_"), r["encoder"], r["level"], r["metric"], r["score"],
                     r["rule"] if isinstance(r["rule"], str) else "", _part(r["alpha"])]
            out[".".join(x for x in parts if x)] = {k: _num(v) for k, v in r.items()
                                                     if k in {"value", "ci_low", "ci_high", "wilcoxon_p",
                                                              "seeds_certified", "unseen_support_share"}}
    s3 = STAGE3_DIR / "rq3"
    for sfx, top in (("", "stage3"), ("_cluster", "stage3_cluster")):
        if not ((s3 / f"decisions{sfx}.csv").is_file() and (s3 / f"repair_metrics{sfx}.csv").is_file()):
            continue
        inputs += [s3 / f"decisions{sfx}.csv", s3 / f"repair_metrics{sfx}.csv"]
        for r in pd.read_csv(s3 / f"decisions{sfx}.csv").to_dict("records"):
            parts = [top, "decision", r["encoder"], r["level"], r["repair"], r["score"], r["metric"], _part(r["alpha"])]
            out[".".join(x for x in parts if x)] = {k: (_num(v) if isinstance(v, (int, float)) and not isinstance(v, bool)
                                                        else v) for k, v in r.items()
                                                    if k not in {"encoder", "level", "repair", "score", "metric", "rule",
                                                                 "alpha"}}
        keep = {"auroc", "risk_std", "coverage_std", "risk", "coverage", "fpir", "wrong_vote_rate", "top5_accuracy",
                "top5_macro_f1_true_labels"}
        fields = [f"{s}{c}" for s in ("seen", "none", "repaired", "diff", "gap_closed") for c in ("", "_ci_low", "_ci_high")]
        m = pd.read_csv(s3 / f"repair_metrics{sfx}.csv", dtype={"score": str, "rule": str})
        m[["score", "rule"]] = m[["score", "rule"]].fillna("")
        for r in m[m.metric.isin(keep) & m.rule.isin(["", "risk_controlled"])].to_dict("records"):
            parts = [top, r["encoder"], r["level"], r["repair"], r["metric"], r["score"], r["rule"], _part(r["alpha"])]
            out[".".join(x for x in parts if x)] = {**{k: _num(r[k]) for k in fields}, "wilcoxon_p": _num(r["wilcoxon_p"])}
    # M3: extraction, H6 (four encoders)
    import fig_m3_encoders as m3
    ext, ext_in = m3.extraction_table()
    inputs += ext_in
    for r in ext.to_dict("records"):
        enc = next(k for k, v in m3.ENCODER_NAMES.items() if v == r["Encoder"])
        for k, f in (("Tiles", "tiles"), ("Tiles/s", "tiles_per_s"), ("Peak VRAM allocated (MiB)", "peak_vram_mib"),
                     ("10-tile check, min cosine", "check_min_cosine"), ("Wall time (min)", "wall_min")):
            out[f"m3.extraction.{enc}.{f}"] = _num(float(r[k])) if r[k] != "" else None
    if m3.POSTHOC.is_file():
        inputs += [m3.POSTHOC, m3.PATHOROB]
        h = m3.h6_frame(m3.rq2_frame())
        for r in h.to_dict("records"):
            out[f"m3.h6.{r['encoder']}.{r['level']}.{r['score']}"] = {
                k: _num(r[c]) for k, c in (("auroc_seen", "auroc_seen"), ("auroc_unseen", "auroc_unseen"),
                                           ("delta_auroc", "delta_auroc"), ("ci_low_patient", "ci_low"),
                                           ("ci_high_patient", "ci_high"), ("ci_low_cluster", "cl_low"),
                                           ("ci_high_cluster", "cl_high"), ("share_of_margin_lost", "share_lost"),
                                           ("pathorob_ri_tcga_2x2", "pathorob_ri"))}
        for r in m3.h6_rank_values(h):
            out[f"m3.h6_rank.{r['level']}.{r['score']}"] = {k: _num(v) for k, v in r.items() if k not in ("level", "score")}
    assert m3.H6_PAIRS.is_file(), f"missing {m3.H6_PAIRS} (make h6-pairs)"   # v2.8 H6 test (post hoc)
    inputs.append(m3.H6_PAIRS)
    for r in pd.read_csv(m3.H6_PAIRS).to_dict("records"):
        out[f"m3.h6_pairs.{r['level']}.{r['metric']}.{r['encoder_a']}_vs_{r['encoder_b']}"] = {
            k: _num(r[k]) for k in ("value_a", "value_b", "difference", "ci_low", "ci_high", "p_raw", "p_holm")}
    import table_rq1_guarantee as g1                             # v2.8 guarantee check (post hoc)
    g, g_in = g1.guarantee_frame()
    inputs += g_in
    for r in g.to_dict("records"):
        out[f"rq1_guarantee.{r['track']}.{r['encoder']}.{r['alpha']:g}.{r['rule']}"] = {
            k: (_num(r[k]) if k in r else None) for k in ("runs", "errors", "answered", "pooled_risk", "pooled_lo",
                                                          "pooled_hi", "boot_lo", "boot_hi", "unique_patients", "raw_fail", "cp_fail", "cp_fail_lo", "cp_fail_hi",
                                                          "median_answered", "min_answered", "max_answered")}
    import table_cluster_variants as cv                          # v2.9 cluster-bootstrap sensitivity (post hoc)
    c_rq2, c_h6, c_rq3 = cv.load()
    inputs += list(cv.FILES.values())

    def _vals(r: dict, skip: set) -> dict:
        return {k: (_num(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v)
                for k, v in r.items() if k not in skip}
    for r in c_rq2.to_dict("records"):
        out[f"cluster_pooled.rq2.{r['encoder']}.{r['level']}.{r['score']}"] = _vals(r, {"encoder", "level", "score"})
    for r in c_h6.to_dict("records"):
        out[f"cluster_pooled.h6_pairs.{r['level']}.{r['metric']}.{r['encoder_a']}_vs_{r['encoder_b']}"] = _vals(
            r, {"level", "metric", "encoder_a", "encoder_b", "score_a", "score_b"})
    for r in c_rq3.to_dict("records"):
        out[f"cluster_pooled.rq3.{r['encoder']}.{r['level']}.{r['repair']}.{r['score']}"] = _vals(
            r, {"encoder", "level", "repair", "score"})
    import table_m7 as m7t                                        # M7 evaluation (v2.10 §15b, exploratory)
    if (m7t.RUN / "decision" / "decisions.csv").is_file():
        m7cfg, m7s, m7c, m7d, m7_in = m7t.load()
        inputs += m7_in
        for r in m7s.to_dict("records"):
            out[f"m7.scores.{r['encoder']}.{r['site']}.{r['level']}.{r['score']}"] = _vals(
                r, {"encoder", "site", "level", "score"})
        for r in m7c.to_dict("records"):
            out[f"m7.comparison.{r['encoder']}.{r['site']}.{r['level']}.{r['candidate']}"] = _vals(
                r, {"encoder", "site", "level", "candidate"})
        for r in m7d.to_dict("records"):
            out[f"m7.decision.{r['encoder']}.{r['level']}.{r['candidate']}"] = _vals(r, {"encoder", "level", "candidate"})
        _, g_in, g = m7t.guarantee(m7cfg)
        inputs += g_in
        for r in g.to_dict("records"):
            grp = r["scores"].replace(" + ", "+")
            out[f"m7.guarantee.{r['site']}.{r['encoder']}.{grp}.{r['alpha']:g}.{r['rule']}"] = {
                k: (r[k] if isinstance(r.get(k), str) else _num(r.get(k))) for k in ("runs", "errors", "answered", "pooled_risk", "pooled_lo",
                                                              "pooled_hi", "boot_lo", "boot_hi", "boot_verdict", "cp_fail")}
    import table_vault as vt                                      # vault evaluation (v2.14 §15c, post-study addition)
    if (vt.RUN / "decision" / "decisions.csv").is_file():
        vcfg, vs, vc, vd, v_in = vt.load()
        inputs += v_in
        for r in vs.to_dict("records"):
            out[f"vault.scores.{r['encoder']}.{r['site']}.{r['level']}.{r['score']}"] = _vals(
                r, {"encoder", "site", "level", "score"})
        for r in vc.to_dict("records"):
            out[f"vault.comparison.{r['family']}.{r['encoder']}.{r['site']}.{r['level']}.{r['candidate']}"] = _vals(
                r, {"family", "encoder", "site", "level", "candidate"})
        for r in vd.to_dict("records"):
            out[f"vault.decision.{r['family']}.{r['encoder']}.{r['level']}.{r['candidate']}"] = _vals(
                r, {"family", "encoder", "level", "candidate"})
        _, g_in, g = vt.guarantee(vcfg)
        inputs += g_in
        for r in g.to_dict("records"):
            out[f"vault.guarantee.{r['site']}.{r['encoder']}.{r['scores']}.{r['alpha']:g}.{r['rule']}"] = {
                k: (r[k] if isinstance(r.get(k), str) else _num(r.get(k))) for k in (
                    "runs", "errors", "answered", "pooled_risk", "pooled_lo", "pooled_hi", "boot_lo", "boot_hi",
                    "boot_verdict", "cp_fail")}
    import table_m5 as m5t                                        # M5 TCGA whole-slide track (§17)
    if (m5t.run_dir("main", "m") / "decision" / "decisions.csv").is_file():
        coll = m5t.M5 / "analysis" / "collect.json"
        tp = m5t.ROOT / m5t.cfgs()[0]["track_t"]["primary_score_file"]
        inputs += [coll, tp]
        c = json.loads(coll.read_text(encoding="utf-8"))
        out["m5.cohort"] = {k: c[k] for k in ("selected", "track_m_ok", "track_t_ok", "main_both_tracks", "excluded",
                                              "excluded_track_m", "excluded_track_t", "excluded_both_tracks")}
        out["m5.titan_primary"] = json.loads(tp.read_text(encoding="utf-8"))["primary_score"]
        for set_name in m5t.SETS:
            sp = m5t.M5 / "splits" / set_name / "summary.csv"
            if sp.is_file():
                inputs.append(sp)
                for r in pd.read_csv(sp).to_dict("records"):
                    out[f"m5.splits.{set_name}.{r['split']}"] = _vals(r, {"split", "group_b", "held_out"})
            for tr in list(m5t.TRACKS) + (list(m5t.EXTENSION) if set_name == "main" else []):   # tl: v2.20
                d = m5t.run_dir(set_name, tr)
                for kind in ("scores", "comparisons", "decisions"):
                    f = d / "decision" / f"{kind}.csv"
                    if not f.is_file():
                        continue
                    inputs.append(f)
                    for r in pd.read_csv(f).to_dict("records"):
                        if kind == "scores":
                            key = f"{r['encoder']}.{r['site']}.{r['level']}.{r['score']}"
                        elif kind == "comparisons":
                            key = f"{r['family']}.{r['encoder']}.{r['site']}.{r['level']}.{r['candidate']}"
                        else:
                            key = f"{r['family']}.{r['encoder']}.{r['level']}.{r['candidate']}"
                        out[f"m5.{kind}.{set_name}.{tr}.{key}"] = _vals(
                            r, {"family", "role", "encoder", "site", "level", "score", "candidate"})
                f = d / "rq2_posthoc" / "sensitivity.csv"
                if f.is_file():
                    inputs.append(f)
                    s = pd.read_csv(f)
                    for r in s[s.variant == "cluster_bootstrap"].to_dict("records"):
                        key = ".".join(_part(r[k]) for k in ("encoder", "level", "metric", "score", "rule", "alpha"))
                        out[f"m5.rq2.{set_name}.{tr}.{key}"] = _vals(r, {"variant", "encoder", "level", "metric",
                                                                         "score", "rule", "alpha"})
        a, low, a_in = m5t.titan_agreement()
        inputs += a_in
        for r in a.to_dict("records"):
            out[f"m5.titan_agreement.{r['Feature source']}"] = r
        out["m5.titan_agreement.below_threshold_slides"] = int(len(low))
        los = m5t.LOS / "summary.json"                            # v2.20 left-out sensitivity (supplement)
        if los.is_file():
            inputs.append(los)
            j = json.loads(los.read_text(encoding="utf-8"))
            out["m5.left_out_sensitivity"] = {
                "rq1_rule_met_raw": j["rq1_rule_met_raw"], "rq1_rule_met_standardised": j["rq1_rule_met_standardised"],
                "rq1_rule_verdict_changes": len(j["rq1_rule_verdict_changes"]),
                "rq2_verdict_changes": len(j["stage2_verdict_changes"]),
                "nomatch_share_seen_mean": j["nomatch_share_seen_mean"],
                "nomatch_share_pre_rule_mean": j["nomatch_share_pre_rule_mean"]}
        cr = m5t.M5 / "compute" / "compute_record.json"
        inputs.append(cr)
        out["m5.compute.totals"] = json.loads(cr.read_text(encoding="utf-8"))["totals"]
    primary = OUT / "primary_score.json"
    if primary.is_file():
        inputs.append(primary)
        for enc, sc in json.loads(primary.read_text(encoding="utf-8"))["primary_score"].items():
            out[f"primary_score.{enc}"] = sc
    OUT.mkdir(parents=True, exist_ok=True)
    full = OUT / "paper_numbers_full.json.gz"
    text = json.dumps(dict(sorted(out.items())), indent=1, ensure_ascii=False) + "\n"
    with open(full, "wb") as fh, gzip.GzipFile(filename="", mode="wb", fileobj=fh, mtime=0) as gz:
        gz.write(text.encode("utf-8"))
    sel = {}
    for k, v in sorted(out.items()):
        keep, val = quoted(k, v)
        if keep:
            sel[k] = val
    path = OUT / "paper_numbers.json"
    path.write_text(json.dumps(sel, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    write_sidecar("paper_numbers_meta", __file__, inputs, [path, full])
    print(f"{len(sel)} quoted numbers -> {path.relative_to(ROOT).as_posix()}; {len(out)} in {full.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
