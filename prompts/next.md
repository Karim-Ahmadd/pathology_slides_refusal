# Next instructions: finish M1 (ResNet-50 on all data) + M2 (splits + Stage 1)

Read `CLAUDE.md` and `docs/methodology.md` (**v2.2**: read the version history first) before starting.

## Decisions on the M1 open questions
1. **CONCHv1.5 access:** I'm changing my Hugging Face primary email to my university email and re-requesting access. Don't block on it: when `HF_TOKEN` works, run `make extract-subset ENCODER=conch_v15` and `make check-features ENCODER=conch_v15` as a small separate commit.
2. **CONCHv1.5 resolution:** 448 px is the main setting. 224 px is an optional sensitivity check, not now.
3. **Tolkach ESCA:** excluded from all experiments (no patient IDs; overlaps TCGA). Keep the download and manifest entry. **Camelyon:** a closed-set cross-site check only (2 classes cannot support leave-diagnosis-out). **PathoROB-TCGA is the main tile set.**
4. **UNI:** use **UNI2-h** (what PathoROB benchmarks). Add its config and benchmark entry; extraction happens in M3.
5. **make:** I'll install it myself. Keep running the exact docker commands and say so in the report.
6. **M0 Q5 (scan start):** option (b) in relative form, pre-registered in the configs: start the scan at the first grid point with **calibration coverage ≥ 30%** (counted from scores only) **and** n ≥ n_min. The plain n_min start is a sensitivity check. The `no_early_stop` hand-set variant uses the same grid and start. Append **−∞** to the grid as the loosest point.
7. **Hospitals:** merge the alias pairs into canonical hospitals (committed alias map). Tissue brokers may be in Group A, never in Group B.
8. **Confounding:** a centre can be in Group B only if every diagnosis it contributes has ≥ 10 patients in Group A. Also prepare (don't run yet) the balanced TCGA 4×4 design as a confound-free RQ2 check for M4.
9. **Licences:** release split files, per-query results and ResNet-50 embeddings (TCGA-derived → CC-BY-NC-SA). Do not release gated-model embeddings; replicators re-extract them. Tolkach is moot (excluded). Update README and REPRODUCE.md.
10. **M3:** run on a rented GPU (gated weight downloads are too slow here). Use a fine-grained, read-only HF token for it and plan to revoke it afterwards.
11. **ResNet-50 layer-3 1024-d variant and `.npz` chunks:** accepted (now in methodology §3).

## Part A — housekeeping (separate commit)
1. Update `.claude/agents/methodology-reviewer.md` item 7 to: "Thresholds are selected on calibration data only, as in methodology §6 (v2.2): label-free grid of archive leave-one-patient-out quantiles plus −∞; scan start at ≥ 30% calibration coverage and n ≥ n_min; fixed-sequence strict → loose at full δ (no Bonferroni); stop at the first failure; hand-set rule uses the same scan with observed risk; calibration uses one tile per patient." Add item 21: "CIs resample patients, not tiles."
2. Implement the v2.2 §6 start rule (`min_coverage_start`, default from config = 0.30) and the −∞ grid point. Rerun the §6 simulation and put the updated table in the report. The guarantee must still hold in every cell.

## Part B — finish M1 on all data
1. Extract **ResNet-50 features for all PathoROB-TCGA tiles** (60,690; a few minutes on the laptop) and for Camelyon. Run `check-features` on 10 tiles of each. Record throughput.
2. Update REPRODUCE.md (M1 full-data section) and the M1 report.

## Part C — M2: splits + Stage 1 (ResNet-50 on PathoROB-TCGA, CPU)
1. **Configs, then stop for a quick look only if something is unclear:**
   - `configs/hospitals_tcga.yaml`: centre → canonical hospital, with a broker flag.
   - `configs/diagnoses_tcga.yaml`: diagnosis → organ, plus sibling groups (e.g. LUAD/LUSC, the kidney subtypes) for far / near / very-near (§7). List the mapping in the report so I can check it. If a difficulty level has too few diagnoses to make 10 distinct splits, report it instead of improvising.
2. **Split generator** (`scripts/make_splits.py`, 10 seeds × 3 difficulty levels, saved under `results/splits/`):
   - Group B centres chosen per the v2.2 rule; every split records eligible and chosen B centres.
   - Held-out diagnoses per difficulty level (removed from the archive entirely).
   - Group A patients → archive / calibration / seen-site test (e.g. 60 / 20 / 20, stratified by hospital and diagnosis); whole patients only.
   - Calibration: one random tile per patient, match and no-match queries.
   - **Assertions in code:** no patient overlap across archive / calibration / tests; no Group B hospital in the archive or calibration; held-out diagnoses absent from the archive; report the share of no-match queries.
3. **Search:** FAISS inner product on L2-normalised features (= cosine), top-5, archive leave-one-patient-out where needed (archive scores for the threshold grid).
4. **Scores:** r₁; r₂ (gap to the best case with a different diagnosis; plain S₁ − S₂ variant); r₃ (majority share; rank-based variant). Unit tests with the concepts §17 values (M1 → 0.88, 0.08, 0.8; N1 → 0.84, 0.01, 0.4). The query's own label is never used.
5. **Thresholds:** hand-set and risk-controlled per score at α ∈ {5%, 10%, 20%}, δ = 0.05; SGR and plain-n_min-start as sensitivity checks.
6. **Baselines:** top-5 without refusal; global r₁ hand-set threshold; feature-level far-OOD gate (Mahalanobis distance of the query embedding to the whole archive, shrinkage covariance, thresholded with the same rules; record this as our label-free stand-in for ACIR's image-level gate).
7. **Stage 1 metrics** (seen-site test only, per difficulty level, 10 seeds): AUROC, FPR@95%TPR, FNIR@FPIR 1% / 5%, AURC, test risk vs α, coverage, false-refusal rate, closed-set top-1 / top-5 macro-F1. 95% CIs from a **patient-level** bootstrap; paired Wilcoxon r₂ vs r₁ and r₃ vs r₁ across seeds.
8. **Outputs:** per-query result files (one row per test query: split, seed, query tile, patient, hospital, true diagnosis, match / no-match, top-5 IDs and similarities, r₁ / r₂ / r₃, decisions per rule and α); a Stage 1 summary table (CSV + markdown) under `results/m2_stage1/`. `make stage1` reproduces it on CPU.
9. **Plausibility checks in the report:** flag AUROC ≈ 1.0, identical numbers across scores, risk exactly 0 at high coverage, or a hospital that predicts no-match on its own.

Run the reviewer subagent, update REPRODUCE.md and the manifest, write `reports/M2_stage1.md` (plus the M1 report update), commit, push and stop. Do not start Stage 2.
