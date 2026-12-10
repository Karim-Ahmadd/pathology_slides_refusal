# Deviations register: methodology vs what was done and reported (M6e, 2026-12-10)

One row per gap between `docs/methodology.md` (v1 to v2.20) and the study as run. "Affects a conclusion?" asks whether
the item changes or qualifies a research-question decision (RQ1–RQ3, H6, M7, vault, M5) as stated in the reports.
Numbers come from the committed result and table files named in the last column. Everything computed in M6e is
labelled: *late addition (M6e), planned in methodology §12/§13 but not computed before; computed after all other
results were known.*

## A. Planned but not computed before M6e

| # | § | Planned | Done | Reason | Affects a conclusion? | File |
|---|---|---|---|---|---|---|
| A1 | §12 L1 | Selective macro-F1 at 80% coverage | **M6e (late).** True-label macro-F1 of the top-5 vote on match queries answered at 80% coverage vs no refusal; the tied scores at the cut are answered fractionally (expected counts under random ties, coverage exactly 80%; §12 does not define ties; **rule confirmed by the PI, M6f**); every dataset, encoder, level, site; primary score (+ ctrl_r1r3, c_r1r3_lcs where available) | Overlooked in M2–M5 | No: descriptive; not part of any decision rule | `results/m6e_late_metrics/selective_f1.csv`; `figures/out/late_selective_f1*` |
| A2 | §13 | Breakdown by diagnosis and rarity (Oakden-Rayner 2020) | **M6e (late).** Per held-out diagnosis: refusal rate at the frozen threshold, mean score rank; per archive diagnosis: false-refusal rate, vote error; rarity terciles. Descriptive, cells < 10 patients suppressed; no certified-seeds-only version (not needed, PI M6f: the score rank is the informative column) | Overlooked in M2–M5 | No decision; it qualifies them (rare diagnoses get more wrong votes, see the M6e report). **Rarity result goes in the main text (PI, M6f)** | `results/m6e_late_metrics/breakdown_*.csv`; `figures/out/late_breakdown_*` |
| A3 | §12 L2 | Operating-point FPIR / FNIR at the frozen threshold | **FPIR** was already reported (`fpir` in every Stage 1/2 summary; equal values). **FNIR** at the frozen threshold: **M6e (late)** | FNIR@FPIR (oracle threshold) was computed, the frozen-threshold FNIR was not | No: false-refusal rate and coverage at the frozen threshold were already reported | `results/m6e_late_metrics/operating_point.csv`; `figures/out/late_operating_point*` |
| A4 | §2 (v2.2) | Camelyon: closed-set cross-site retrieval check | **Not run.** ResNet-50 features of all 22,402 Camelyon tiles were extracted at M1 and passed the re-extraction check; no reported result uses Camelyon | Priority on PathoROB-TCGA and M5; the check was optional to every RQ | No | `results/m1_extract_resnet50_camelyon_full/`, `results/m1_check_resnet50_camelyon/` |
| A5 | §2, §8 | CHIME multi-scanner test (optional) | Not run | No data access | No; scanner shift is not separated from site shift (limitation) | — |
| A6 | §3 | CONCHv1.5 at 224 px (optional sensitivity) | Not run; 448 px (official) only | Optional; compute | No | `configs/encoders/conch_v15.yaml` |
| A7 | §9 | Optional combined run (best label-free repair + recalibration) | Not run | Conditional on a working label-free repair; none worked | No | `reports/M4b_stage3_patient.md` |
| A8 | §6 (v2.1) | Simulation check of the guarantee | Run at M0 for the 30% start, the n_min start, SGR and hand-set; **the v2.3 10% start was not simulated** | The simulation predates v2.3 | No: fixed-sequence testing keeps the guarantee for any start fixed before the labels; the 10% start lies between the two simulated starts | `results/m2_threshold_simulation/simulation.csv` |
| A9 | §3 | Virchow2 in full precision | fp16 weights (`half_weights: true`) | 4 GB laptop GPU; recorded in §3 | No | `configs/encoders/virchow2.yaml` |
| A10 | §11 | Closed-set sanity check vs Alfasly 2025 (≈ 44%) | Value shown in the M5 table only; its metric is not confirmed to be macro-F1 | Source unclear | No | `figures/out/m5_closed_set.md` |
| A11 | §8 | Per-split FNIR@FPIR 1% | Reported pooled only (too few no-match patients per split) | As §8 itself requires | No | `figures/out/stage2_*_pooled_fnir.md` |
| A12 | §15b step 4; v2.11 D3 | M7 candidates on M5: TC confirmatory, **r₄ and CN reported descriptively** | TC done (B4); **r₄ and CN never computed on M5** (no column in the M5 per-query files, no M5 table); no amendment drops them (v2.15 redefines only the confirmatory family) | Overlooked when the M5 family was rebuilt around TC, ctrl_r1r3, c_r1r3_lcs. **Recorded as not done (PI, M6f):** both failed in M7 and were descriptive only; not computed | No decision depends on them (descriptive only) | `configs/m5_run.yaml`; `results/m5/eval/main/track_m/*/*/per_query/` |
| A13 | §14 | Release: embeddings available for level-2 replication | The ResNet-50 archive is a Zenodo draft with a reserved DOI, published on acceptance; until then level 2 needs re-extraction | Double-blind review (M6d / M6e PI decision) | No | `docs/release/zenodo_metadata.md`; `REPRODUCE.md` |

## B. Computed, but easy to miss in the paper

| # | § | Analysis | Headline result | Affects a conclusion? | File |
|---|---|---|---|---|---|
| B1 | §15b (v2.10) | M7: TC, r₄, CN vs each encoder's primary score | **1 of 36** encoder × level × candidate cells "better": TC vs r₃, Virchow2 near; no correction across cells (D1) | Is the M7 conclusion | `figures/out/m7_decisions.md`; `reports/M7_new_scores.md` |
| B2 | §15c (v2.14) | Vault secondary comparisons | (a) c_r1r3_lcs vs ctrl_r1r3: 0/12 (layer consensus better at seen sites in 8 cells, never at unseen sites); (b) CMC vs primary: 12/12; (c) CMC vs c_r1r3_lcs: 3/12, all ResNet-50 | Basis of v2.15 "CMC is a remedy for weak encoders only" | `figures/out/vault_secondary.md` |
| B3 | §17 | CMC on M5 (secondary) | vs primary: 8/12 (every encoder at far and near); vs c_r1r3_lcs: 2/12 (ResNet-50 far, near) | Confirms B2 | `figures/out/m5_secondary.md` |
| B4 | §17 (v2.11 D3) | TC in the M5 confirmatory family | TC better in **0 of 12** Track M cells (ctrl_r1r3 5/12, c_r1r3_lcs 5/12) | The M7 TC result did not replicate on M5 | `figures/out/m5_decisions.md` |
| B5 | §11 | Mahalanobis far-OOD gate baseline | Highest AUROC at **far** for every encoder (seen: CONCHv1.5 0.913 vs best r-score 0.840; UNI2-h 0.954 vs 0.907; Virchow2 0.940 vs 0.857; ResNet-50 0.744 vs 0.664); lower than r₁ at near for the foundation models | Qualifies RQ1: an image-level gate beats the retrieval scores on far no-match. **Goes in the main text (PI, M6f)** | `results/m2b_stage1/summary.csv`, `results/m4a_stage2/summary.csv`; `figures/out/stage1_patient_level1.md` |
| B6 | §15c, `explore/` | Exploration before the vault | **45 numbered attempts / 50 scores** (X1 25/30, X2 #26–#45); sandbox seeds 300–309 | Selection effect disclosed; the vault (seeds 400–409) was drawn once | `explore/LOG.md`, `explore/X2_summary.md` |
| B7 | §3a (v2.3) | Tile-level track (M2) | CONCHv1.5 r₁ AUROC 0.73, 28% wrong top-5 votes, no-refusal risk 60%; certified nothing at the then pre-registered 30% scan start (certifiable points lay at 3–26% coverage); the reason for the patient-level main track | Motivates v2.3 (post-result amendment, C1) | `reports/M2_stage1.md`; `figures/out/stage1_tile_*` |
| B8 | §6 | Threshold-rule sensitivities (Stage 1, patient) | Certified runs with test risk > α: 30% start 3/79, n_min start 2/236, SGR 0/110; hand-set without early stop 155/463 | No: descriptive; the pattern (risk-controlled rarely above α, hand-set often) is the same as with the main rules | `figures/out/stage1_patient_level2_sensitivity.md` |
| B9 | §13 (v2.5, post hoc) | RQ2 sensitivities, 48 primary cells (4 encoders × 3 levels × 4 scores) | Degradation: primary rule 32/48; + Wilcoxon 12/48; hospital-cluster bootstrap 7/48; without Barretos 27/48; diagnosis-standardised ΔAUROC CI > 0 24/48. Leave-one-hospital-out: sign of ΔAUROC kept in 37/48 | Yes: RQ2 is worded "not established under the hospital-cluster bootstrap" (v2.8) | `figures/out/stage2_main_rq2_sensitivity.md`, `stage2_main_loho.md` |
| B10 | §8 (v2.5) | TCGA 4×4 confound-free check | Degradation declared in 9 of 64 cells (4 encoders × 4 held-out × 4 scores); Wilcoxon not interpretable (same 80 Group B patients every seed); supportive only | No | `figures/out/stage2_tcga4x4_rq2_decision.md` |
| B11 | §13 (v2.8, post hoc) | H6 paired encoder test | **No pair significant after Holm**; smallest Holm p = 0.072 (ResNet-50 vs UNI2-h, share of margin lost, far); pooled-variant Holm p = 0.048 is supplement-only (v2.10 B1) | Is the H6 conclusion | `figures/out/m3_h6_pairs.md`, `cluster_variants_h6.md` |
| B12 | §9 | Local recalibration: eligibility and certification | Eligible hospitals per split 1.9 [1–3] (30 cases), 1.4 [1–2] (50 cases). Certified τ̂_B at α = 20%: 30 cases 0–10 of 57, 50 cases 0–18 of 42, pooled 0–10 of 30 (by encoder; ResNet-50 0 everywhere); α = 10%: 0/57 (30), 0–3/42 (50), 0/30 (pooled) | Basis of the RQ3 recalibration verdict | `figures/out/stage3_recalibration.md` |
| B13 | §17 | M5 sensitivity sets (Track M all, Track T all, release only) | "Conclusion changes" in 5 rows: the confirmatory decision in 1 cell (Virchow2 near, c_r1r3_lcs, Track M all) and the RQ2 degradation flag in 4 (CONCHv1.5 near and UNI2-h far on Track M all; TITAN near on Track T all and release only); headline pattern unchanged | Qualifies RQ2 on M5 (borderline cells) | `figures/out/m5_sensitivity.md`; `reports/M5_tcga_slides.md` |
| B14 | §17 (v2.20) | M5 left-out sensitivity | RQ1 rule part met in 17/135 cells instead of 20 (4 far cells lose one seed); no primary RQ2 degradation lost; confirmatory family not re-evaluated | Qualifies RQ1 on M5 (far) | `figures/out/m5_left_out_rq1.md`, `m5_left_out_rq2.md` |
| B15 | §17 (v2.18) | TITAN code check; own TRIDENT extraction | Our TITAN code reproduces the official embeddings from the official patch features (cosine ≥ 0.9999993); own TRIDENT extraction for 62 slides (60 in the main set); agreement with the official embeddings descriptive (median 0.985) | No | `results/m5/titan_check/`; `figures/out/m5_titan_agreement.md` |
| B16 | §17 (v2.17) | Network-intermediary hospitals | Removed from the Group B pool: 11 hospitals / 141 patients (79/956 → 68/815) | No | `reports/M5_tcga_slides.md`; `figures/out/m5_group_b.md` |
| B17 | §17 | SKCM metastatic share; M5 exclusions | SKCM: 22 of 60 slides metastatic (37%), 0 for every other diagnosis. 17 patients excluded (no features in one track); analysis set 1,243 | No | `figures/out/m5_cohort.md`, `m5_exclusions.md` |
| B18 | §17 (v2.19) | M5 split-rule changes | PathoROB split rules gave 0 valid far / near splits on M5; seen-site rule redefined per split; Group B share 0.15 (first of 0.15 / 0.20 / 0.25 / 0.30; the pre-registered value) | No | `results/m5/analysis/split_feasibility.csv`; `figures/out/m5_splits.md` |
| B19 | §3a | TITAN vs mosaic + CONCHv1.5 (same features) | r₁ AUROC, seen: TITAN 0.986 / 0.956 / 0.749 vs mosaic + CONCHv1.5 0.892 / 0.871 / 0.642 (far / near / very near); descriptive, no test planned | No decision; supports slide-level summaries | `results/m5/eval/main/track_{t,m}/seen/summary.csv` |
| B20 | §13 (v2.5) | Prevalence-standardised vs raw risk–coverage | Main text: standardised to the seen-site no-match share; supplement: raw | No (Group B has a lower no-match share by construction) | `figures/out/stage2_risk_coverage_raw.*`, `m5_fig_risk_coverage_raw.*` |
| B21 | §11, §17 | Closed-set sanity check vs Lei 2026 | M5 top-1 macro-F1 0.59–0.90 vs Lei 2026 TITAN 0.689 and mosaic + CONCH 0.656 (60 diagnoses there, 21 here) | No | `figures/out/m5_closed_set.md` |

## C. Post hoc analyses and post-result amendments (as labelled in the methodology)

| # | Version | Analysis | Why post hoc |
|---|---|---|---|
| C1 | v2.3 | Patient (mosaic) query unit as main track; 10% scan start; histological near level; ≥ 60 Group B no-match patients | After the M2 tile-level Stage 1 results (before Stage 2) |
| C2 | v2.4 | RQ1 rule split into signal and rule parts; one primary score per encoder | After M2b (before Stage 2) |
| C3 | v2.5 | Pooled binomial RQ1 check; RQ2 + Wilcoxon; hospital-cluster bootstrap; leave-one-hospital-out (Barretos); diagnosis-standardised ΔAUROC; prevalence-standardised curves; 4×4 supportive only | After M4a (Stage 2 seen) |
| C4 | v2.6 | Hospital-cluster bootstrap as primary CI for later cross-site claims; oracle diagnosis-balanced centring (supplement) | After M4b |
| C5 | v2.8 | H6 paired test (descriptive ρ seen first); per-run CP failure rule; pooled guarantee check | After M3 |
| C6 | v2.9 | Cluster-bootstrap pooled-seed variant | After M3 addendum |
| C7 | v2.11 | M7 reporting decisions D1–D3 (after the M7 evaluation; C1/C3/C4 were fixed before it) | After M7 |
| C8 | v2.12–v2.14 | Promotion of ctrl_r1r3, c_r1r3_lcs, CMC from the exploration track (before the vault was drawn) | After the main study, on sandbox seeds |
| C9 | v2.15 | Reporting decisions after the vault; M5 confirmatory family | After V1 |
| C10 | v2.18 | Track T validity check split (code check ≥ 0.99; agreement descriptive) | After the M5 smoke test |
| C11 | v2.19 | M5 split rules | After M5 features, before any M5 split or score |
| C12 | v2.20 | TITAN layer extension; M5 left-out sensitivity | After the M5 report |
| C13 | M6e | Selective macro-F1, diagnosis / rarity breakdown, operating-point FNIR (A1–A3) | Planned in §12/§13, computed after all other results were known |
