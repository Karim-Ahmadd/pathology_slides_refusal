# M3 — UNI2-h and Virchow2 through Stages 1–3; four-encoder comparison and H6

**Date:** 2026-11-18 · **Commit:** see "Provenance" (results) and the final commit of this report · **Machine:** laptop (RTX 3050 Ti, 4 GB VRAM; Docker VM 7.6 GB RAM)

Methodology v2.7. Frozen v2.5/v2.6 rules, existing scripts. Every number below comes from a committed result file through a `figures/` script (tables in `figures/out/`, numbers in `figures/out/paper_numbers.json`).

## Summary
- **Extraction:** both encoders were run on the laptop. No rented GPU was needed.
  - All 60,690 PathoROB-TCGA tiles each.
  - UNI2-h: 22.4 tiles/s, peak 2.9 GiB VRAM.
  - Virchow2: 21.9 tiles/s, peak 2.4 GiB VRAM, fp16 weights (deviation 1).
  - 10-tile re-extraction check: min cosine 0.999995 (UNI2-h) and 0.999998 (Virchow2).
- **Primary score (§5 rule, computed by `figures/primary_score.py` before each encoder's Stage 2):**
  - UNI2-h: **r₁**. Mean Stage 1 AURC 0.257 vs 0.303 (r₂) and 0.306 (r₃).
  - Virchow2: **r₃**, by a narrow margin: 0.331 vs 0.335 (r₁) and 0.338 (r₂).
- **Stage 1:** UNI2-h is the best seen-site encoder of the four.
  - r₁ patient AUROC: 0.907 / 0.888 / 0.803 (far / near / very_near).
  - Virchow2 r₁: 0.857 / 0.747 / 0.743.
  - CONCHv1.5 r₁: 0.787 / 0.809 / 0.711.
- **RQ1:**
  - **Signal part, UNI2-h:** r₂ and r₃ never beat r₁; they are worse on several metrics.
  - **Signal part, Virchow2:** met only at near (r₂: better FNIR@FPIR 5% and AURC; r₃: better AUROC).
  - **Rule part, pre-registered per cell (`rq1_rule.md`, 9 level × score cells per α).** Per cell: "met" / "not met" (incl. ties with the hand-set rule) / "not certifiable".

    | Encoder | α = 5% | α = 10% | α = 20% |
    |---|---|---|---|
    | UNI2-h | 1 / 2 / 6 | 2 / 3 / 4 | 5 / 4 / 0 |
    | Virchow2 | 1 / 1 / 7 | 4 / 0 / 5 | 7 / 2 / 0 |

  - **Coverage is low wherever the rule certifies.** Risk-controlled coverage, median over cells (range):

    | Encoder | α = 10% | α = 20% |
    |---|---|---|
    | UNI2-h | 2.2% (0–15.4%) | 19.1% (5.2–35.0%) |
    | Virchow2 | 0% (0–9.4%) | 7.3% (2.0–30.2%) |

    For example, UNI2-h far r₁ at α = 10% is met with 2.2% coverage.
  - **Rule part, pooled (post hoc v2.5):**
    - At α = 10% and 20% the risk-controlled rule fails far less often than the hand-set rule. UNI2-h 2/20 and 3/64 runs vs 26/55 and 32/80 (Fisher p = 0.003 and < 0.001). Virchow2 0/9 and 2/43 vs 18/30 and 25/73.
    - **At α = 5%**, UNI2-h's risk-controlled runs fail 2/5 = 0.40 [0.05, 0.85], which is *not* consistent with ≤ δ = 0.05 failures. Virchow2 fails 1/3.
    - So at α = 5% the guarantee is not supported on these few certified runs.
- **RQ2 (cross-site), hospital-cluster bootstrap primary for the new encoders (v2.6):**
  - **UNI2-h:** degradation declared only for the Mahalanobis gate at near (ΔAUROC +0.090, cluster CI [+0.011, +0.223]).
  - **Virchow2:** degradation declared only for r₃ at very_near (+0.054 [+0.001, +0.197]), which is borderline.
  - **Patient bootstrap:** it would declare 7 of 12 cells (UNI2-h) and 8 of 12 (Virchow2).
  - **Degradation is therefore not established under the hospital-cluster bootstrap.** Its CIs are about 0.1–0.2 wide, but the ΔAUROC point estimates are positive in 11 of 12 cells (UNI2-h) and 10 of 12 (Virchow2). The cluster bootstrap widens the CIs; it does not remove the effect.
  - **Other encoders:** CONCHv1.5 keeps 0 of 12 cells under the cluster bootstrap, ResNet-50 5 of 12.
- **RQ3:** **no repair met the RQ3 criterion in any cell where it could be judged**, for any encoder and either bootstrap.
  - Under the cluster bootstrap, UNI2-h and CONCHv1.5 have no declared Stage 2 cell, so RQ3 does not apply to them.
  - Many cells are "not computable" (< 3 paired seeds; e.g. ResNet-50 23 of 33 and Virchow2 17 of 33 primary-score cells, patient bootstrap).
  - **Direct harms of centring and ComBat:** they lower AUROC at far and near for most encoders (e.g. UNI2-h near r₁ −0.030 [−0.040, −0.021]). They cost about 2–9 points of top-5 accuracy; ResNet-50 far centring −1.9 [−3.7, +0.1] is the mildest.
  - **Reinhard (now all four encoders, v2.7) has small effects:** primary-score AUROC change −0.016 to +0.004 (CONCHv1.5 far and very_near −0.011 and −0.016, patient CIs excluding 0), top-5 accuracy change −0.0 to +2.5 points.
  - **Z-norm and local recalibration mostly raise the standardised risk.** Exception: Virchow2 very_near, where Z-norm at α = 20% lowers it from 38.2% to 17.7% (gap closed 85%, coverage −8.7 points). The diff is −20.5 points, patient CI [−26.3, −14.8] but hospital-cluster CI, which is primary for Virchow2, [−35.2, +4.7]. recal30 lowers it from 14.6% to 6.5%, CIs including 0. Both cells are "not computable" (< 3 paired seeds).
- **H6: provisional reading, pending your decision on the rule (open question 1). §13 gives no H6 decision rule; the ρ summaries are post hoc and descriptive.**
  - **Across four encoders:** Spearman ρ(seen AUROC, ΔAUROC) < 0 in 8 of 9 level × score cells (−0.2 to −0.8).
  - **Foundation models only (n = 3):** ρ < 0 in 7 of 9 cells. ResNet-50 has the largest drop in 6 of 9 cells, not all; at near r₁ it has the smallest.
  - **No paired between-encoder test of ΔAUROC was made.** The cluster CIs of the foundation models overlap in every cell; overlap is not a test.
  - **PathoROB's TCGA robustness index** (0.836–0.853) does not predict the order of the drops among the three foundation models (ρ > 0 in 8 of 9 cells).
  - With n = 3–4 encoders, none of these ρ values carries inferential weight.

## Provenance
- Every result was produced from clean clones (`git_dirty: false` in every `run.json`).
- Inputs mounted: `data/`, `weights/`, `features/`, `results/`.

| Commit (code) | Results commit | What |
|---|---|---|
| `cc18039` | `93d599a` | ResNet-50 Reinhard re-encoding, identity control, Stage 3 Reinhard only (v2.7 addendum to M4b) |
| `c69cd47` | `e0fbaf5`, `75349fe` | Virchow2 extraction, 10-tile check, Stage 1, Reinhard re-encoding (+ identity control at `97f2ead`) |
| `97f2ead` / `86eef00` | `b7ea382`, `782486c` | Virchow2 Stage 2, TCGA 4×4, Stage 3 |
| `86eef00` | `b3369e2`, `78c849c` | UNI2-h extraction, check, Reinhard, Stage 1, 4-encoder Stage 1 summary |
| `200bb86` | `b198e5e` | UNI2-h Stage 2, TCGA 4×4, Stage 3 |
| `b198e5e` | `6721c54` | 4-encoder summaries, RQ2, RQ2 post hoc, RQ3 (patient + cluster), oracle + norm diagnostic |
| `97f2ead`, `200bb86` | — | primary scores (Virchow2, UNI2-h) committed before each encoder's Stage 2 |

**Old encoders unchanged (checked when each aggregate was rebuilt, by comparing with the committed files in pandas, and by git diff: 0 deleted lines in every result commit):** every CONCHv1.5 / ResNet-50 row is byte-identical to the committed M2b / M4a / M4b version:
- Stage 1 / Stage 2 / 4×4 summaries;
- `rq2/*.csv`, `rq2_posthoc/*.csv`, `rq3/repair_metrics.csv`, `rq3/decisions.csv`;
- oracle metrics and the norm diagnostic.

The only additions for the old encoders are ResNet-50's Reinhard rows (v2.7) and the `*_cluster.csv` RQ3 files.

## What was done
1. **Access and weights:**
   - `scripts/check_hf_access.py`: both repos accessible at the pinned revisions (token never printed).
   - `scripts/download_weights.py` (`make m3-weights`): pinned download, SHA-256 verified. Virchow2 `model.safetensors` 2,525,001,112 B; UNI2-h `pytorch_model.bin` 2,725,669,217 B.
   - Entries in `data/MANIFEST.yaml` and in the encoder configs.
2. **Encoder builders (`src/refusal/encoders.py`):**
   - **UNI2-h:** timm ViT with the model card's kwargs; CLS token, 1536-d. The checkpoint is memory-mapped on load.
   - **Virchow2:** timm ViT-H/14; output = CLS concatenated with the mean patch token, register tokens skipped (model card), 2560-d.
   - Both load with `strict=True`.
   - The first Virchow2 attempt failed on a position-embedding shape: the checkpoint covers CLS + 4 register tokens, so `no_embed_class=False`. Fixed before any feature was written.
   - `tests/test_encoders.py` checks both output heads on a tiny ViT.
3. **Extraction (`make m3-extract`):**
   - Full PathoROB-TCGA extraction, the 10-tile re-extraction check, Reinhard re-encoding with the same per-seed targets as CONCHv1.5, and the identity-mapping control. `features/<enc>/`, `features/<enc>_reinhard/`.
   - Run statistics in `results/m3_extract_<enc>_tcga_full/`.
4. **Stages 1–3 for the new encoders:**
   - Stage 1 (v2.3 splits, patient level), then the primary score by script (`figures/primary_score.py`), added to `configs/m4b_stage3.yaml` and committed before that encoder's Stage 2.
   - Stage 2 (v2.3 splits and TCGA 4×4).
   - Stage 3: centring, ComBat, Reinhard, Z-norm, recalibration 30 / 50 / pooled.
5. **Same analyses as for CONCHv1.5 / ResNet-50 (4b):**
   - the TCGA 4×4 check;
   - the M4a post hoc sensitivities: Wilcoxon-also, hospital-cluster bootstrap, without Barretos, leave-one-hospital-out, diagnosis-standardised ΔAUROC, prevalence-standardised curves;
   - the pooled RQ1 rule part;
   - the oracle centring check with its norm diagnostic.
   Skipped as instructed: the single-tile track and the v2.2-split check.
6. **Reinhard for all four (v2.7):** ResNet-50 re-encoded (8 min) and run through Stage 3 Reinhard only (`run_stage3_patient.py --only reinhard`), so its other Stage 3 outputs were not rewritten. Addendum in `reports/M4b_stage3_patient.md`.
7. **Hospital-cluster bootstrap for RQ3 (`scripts/rq3_stage3.py`):**
   - Same hospital counts as `rq2_posthoc.py` (seed 2027) times the same patient counts.
   - Writes `repair_metrics_cluster.csv` and `decisions_cluster.csv`. The cluster decisions use the Stage 2 cells declared under the cluster bootstrap.
   - The point estimates are identical to the patient-bootstrap files (checked).
8. **Four-encoder tables and figure (`figures/fig_m3_encoders.py`):**
   - Tables: `m3_extraction`, `m3_rq2`, `m3_h6`, `m3_h6_rank`, `m3_rq3`. Both CI types for all four encoders.
   - Figure: `m3_h6.png`.
   - Existing Stage 2/3 figures and tables now take every encoder with results.
   - `paper_numbers.json` adds `m3.*` and `stage3_cluster.*`.
9. **Part A (M4b follow-up):** the norm diagnostic, in the M4b addendum (separate commits `96f4a30`–`b97b977`).

## Commands run (all inside `pathorefusal:0.3.0`, from clean clones)
```
python scripts/check_hf_access.py configs/encoders/uni2_h.yaml configs/encoders/virchow2.yaml
make m3-weights                      # scripts/download_weights.py
make m3-extract                      # extract_features, check_features, reinhard_encode, reinhard_identity_check
make reinhard-encode REINHARD_ENCODERS=resnet50
python scripts/run_stage3_patient.py --config configs/m4b_stage3.yaml --encoder resnet50 --only reinhard
make m3-stage1                       # run_stage1_patient (new encoders), summarise_stage1, primary_score
                                     # -> primary_score added to configs/m4b_stage3.yaml and committed
make m3-stage23                      # Stage 2 + 4x4, summaries, rq2_stage2, rq2_posthoc, Stage 3, rq3 (both), oracle
make figures                         # figures/make_all.py (incl. fig_m3_encoders.py, paper_numbers.py)
```

## Key numbers

### Extraction (`figures/out/m3_extraction.md`)
| Encoder | Embedding | Input | Precision | Tiles/s | Wall time | Peak VRAM | 10-tile check (min cosine) |
|---|---|---|---|---|---|---|---|
| CONCHv1.5 (M1) | 768 | 448 | fp16 autocast | 20.3 | 48 min | 1,394 MiB | 1.000000 |
| ResNet-50 (M1) | 1024 | 224 | fp16 autocast | 634.3 | 2 min | 225 MiB | 1.000000 |
| UNI2-h | 1536 | 224 | fp16 autocast | 22.4 | 45 min | 2,899 MiB | 0.999995 |
| Virchow2 | 2560 | 224 | fp16 weights | 21.9 | 46 min | 2,436 MiB | 0.999998 |

The M1 runs show 58,530 tiles because the 2,160 subset tiles were already stored. All four feature stores hold all 60,690 tiles.

**Reinhard identity control** (200 Group B tiles, seed 0). The identity mapping does not move the features (cosine ≥ 0.99997), and re-extraction reproduces the stored Reinhard features (cosine ≥ 0.99997) for all three new runs. Mean cosine of the Reinhard features to the originals:

| Encoder | Mean cosine | Min |
|---|---|---|
| CONCHv1.5 | 0.977 | — |
| Virchow2 | 0.986 | — |
| ResNet-50 | 0.993 | — |
| UNI2-h | 0.949 | 0.787 |

UNI2-h's embedding is the most stain-sensitive of the four.

### RQ2, both bootstraps (`figures/out/m3_rq2.md`; primary: patient for CONCHv1.5 / ResNet-50, cluster for UNI2-h / Virchow2)
| Encoder | Cells declared, patient bootstrap (of 12) | Cells declared, cluster bootstrap (of 12) |
|---|---|---|
| CONCHv1.5 | 9 | 0 |
| ResNet-50 | 8 | 5 |
| UNI2-h | 7 | **1** (Mahalanobis gate, near: ΔAUROC +0.090 [+0.011, +0.223]) |
| Virchow2 | 8 | **1** (r₃, very_near: +0.054 [+0.001, +0.197]) |

**Post hoc sensitivities for the new encoders (`stage2_main_rq2_sensitivity.md`):**
- **Wilcoxon also required:** only UNI2-h near r₁ and Mahalanobis gate, and Virchow2 near r₁, stay declared.
- **Without Barretos Cancer Hospital** (patient bootstrap): 5 of 12 cells stay declared for each new encoder, vs 7 (UNI2-h) and 8 (Virchow2) with all hospitals.
- **Diagnosis-standardised ΔAUROC:** CI > 0 in 7 of 12 cells for each new encoder (CONCHv1.5 3, ResNet-50 7).

**TCGA 4×4 (supportive only):**
- UNI2-h: degradation only for the Mahalanobis gate with BRCA held out.
- Virchow2: r₁ and the Mahalanobis gate with BRCA held out (ΔAUROC 0.314 [0.164, 0.462]).
- All other held-out diagnoses: none.

### H6 (`figures/out/m3_h6.md`, `m3_h6_rank.md`, `m3_h6.png`; hospital-cluster CIs)
| Primary score | far: seen → ΔAUROC [cluster CI] | near | very_near | Share of margin lost (far / near / very_near) | PathoROB RI (TCGA 2×2) |
|---|---|---|---|---|---|
| UNI2-h r₁ | 0.907 → 0.010 [−0.033, 0.066] | 0.888 → 0.041 [−0.011, 0.094] | 0.803 → 0.022 [−0.034, 0.083] | 0.02 / 0.11 / 0.07 | 0.836 |
| Virchow2 r₃ | 0.776 → 0.052 [−0.003, 0.202] | 0.801 → 0.035 [−0.028, 0.102] | 0.708 → 0.054 [0.001, 0.197] | 0.19 / 0.12 / 0.26 | 0.848 |
| CONCHv1.5 r₁ | 0.787 → −0.018 [−0.109, 0.057] | 0.809 → 0.048 [−0.025, 0.107] | 0.711 → 0.059 [−0.046, 0.118] | −0.06 / 0.16 / 0.28 | 0.853 |
| ResNet-50 r₃ | 0.664 → 0.065 [0.024, 0.126] | 0.655 → 0.078 [0.032, 0.160] | 0.615 → 0.042 [−0.005, 0.097] | 0.40 / 0.51 / 0.36 | not reported |

**Spearman ρ between seen-site AUROC and ΔAUROC** (four encoders, per level × main score; descriptive, n = 4):

| Level | r₁ | r₂ | r₃ |
|---|---|---|---|
| far | −0.20 | −0.40 | −0.80 |
| near | +0.20 | −0.80 | −0.80 |
| very_near | −0.80 | −0.40 | −0.40 |

- **PathoROB RI vs ΔAUROC** (three foundation models): ρ = +0.5 or +1.0 in 8 of 9 cells, −1.0 at far r₁.
- **H6 decision (my reading, open question 1):**
  - "Seen-site quality predicts a smaller drop" holds only in the coarse sense that the near-chance ImageNet baseline degrades most, in ΔAUROC and especially in the share of its above-chance margin lost.
  - Among the three foundation models, no ordering is supported. Their cluster CIs overlap in every cell.
  - PathoROB's TCGA robustness index (0.836–0.853, a range of 0.017) does not predict which model drops less.

### RQ3 (`figures/out/m3_rq3.md`, `stage3_rq3_decision.md`; primary score per encoder)
| Encoder | Verdicts, patient bootstrap | Verdicts, cluster bootstrap |
|---|---|---|
| UNI2-h | 5 "does not work", 4 "not computable", rest "no degradation declared" or "no gap" | all "no degradation declared" |
| Virchow2 | 14 "does not work", 17 "not computable", 2 "no gap in this metric" | 3 "does not work", 8 "not computable", rest "no degradation declared" |
| CONCHv1.5 / ResNet-50 | unchanged from M4b | CONCHv1.5: all "no degradation declared"; ResNet-50: 7 "does not work", 15 "not computable" |

**No "works" in any judged cell.** Effects on each encoder's primary score, as AUROC change vs no repair (patient CI) and top-5 accuracy change:

| Repair | UNI2-h r₁ (far / near / very_near) | Virchow2 r₃ (far / near / very_near) |
|---|---|---|
| Centring | −0.014 / −0.030 / +0.008; top-5 −2.1 / −2.0 / −2.2 points | −0.004 / −0.027 / +0.001; top-5 −2.4 / −3.5 / −4.4 points |
| ComBat | similar to centring | similar to centring |
| Reinhard | −0.002 / +0.004 / +0.003; top-5 +1.1 / +0.4 / +1.0 points | +0.001 / −0.001 / +0.004; top-5 +0.3 / +0.6 / +0.9 points |
| Z-norm (UNI2-h near) | standardised risk at α = 10%: 5.8% → 10.4%, standardised coverage −0.7 points | — |
| Z-norm (Virchow2 far / near) | — | standardised risk at α = 20%: 21.0% → 45.0% and 15.1% → 27.1%; standardised coverage −13.3 and −23.3 points |
| Z-norm (Virchow2 very_near) | — | α = 20%: 38.2% → 17.7% (gap closed 85%, coverage −8.7 points; cluster CI of the change includes 0), < 3 paired seeds ("not computable") |
| Recalibration (Virchow2) | — | where judged, standardised risk rises (recal30 far α = 20%: 13.0% → 19.8%, coverage +0.5 points; recal50 far 13.4% → 22.7%, coverage +8.3 points). Most cells "not computable": τ̂_B refuses everything at that hospital |

**Oracle centring (supplement; `oracle_centring.md`, `oracle_norm_diagnostic.md`):**
- **Loss:** for both new encoders the oracle again loses as much top-5 accuracy as plain centring.
  - UNI2-h: oracle −2.2 / −1.9 / −1.9 points vs centring −2.1 / −2.0 / −2.2 (far / near / very_near).
  - Virchow2: oracle −2.6 / −3.9 / −5.0 points vs centring −2.4 / −3.5 / −4.4.
- **The oracle μ_B is again close to the plain μ_B:**
  - median ratio 0.12–0.15;
  - plain centring shift 0.24–0.29;
  - the oracle moves μ_B by a median 0.036;
  - identical in 35% of hospital-splits.
- **So it remains a weak test**, as in the M4b addendum.

## Plausibility
- **Seen-site ranking (UNI2-h > Virchow2 ≈ CONCHv1.5 > ResNet-50 on r₁)** puts the ImageNet baseline last, as expected; ResNet-50 stays near chance (r₁ 0.53–0.63), as in M2b. I did not check the order of the three foundation models against a published retrieval benchmark.
- **Under the cluster bootstrap, cross-site degradation is mostly not established** for the foundation models, because the 10 seeds share a small pool of 17 Group B hospitals. The CIs are about 0.1–0.2 wide, but the point estimates stay mostly positive.
- **The Reinhard identity control** gives cosine ≥ 0.99997 for every encoder. The normalisation pipeline itself is not what moves the features.
- **UNI2-h / Virchow2 preprocessing:** checked against each repo's `config.json` at the pinned revision (`pretrained_cfg`): UNI2-h bilinear, Virchow2 bicubic, both crop 1.0 with ImageNet mean and SD. This matches the configs as run.
- **Virchow2 TCGA 4×4, BRCA held out:** r₁ ΔAUROC 0.314 [0.164, 0.462] is very large. It comes from the supportive 4×4 check with 4 fixed unseen centres and was not examined per hospital; do not quote it without that check.
- **Plausibility flags:** 8 new flags, all UNI2-h, in the TCGA 4×4 GPCC + JHU sensitivity subset (`results/m4a_tcga4x4/unseen_gpcc_jhu/plausibility.json`): risk exactly 0 at about 54% coverage. With so few unseen patients a run without errors is expected, and that subset is a supportive check only. No flags in the main tracks.
- **Primary score margins:** the Virchow2 primary score margin is small (r₃ 0.331 vs r₁ 0.335 mean AURC). Its RQ3 decisions on r₃ should be read with that in mind; the embedding-repair results for r₁, r₂ and r₃ are in `stage3_*` tables and show the same pattern.

## Checks
- **Tests:** 151 passed (`pytest -q` in the container). New: `tests/test_encoders.py` (3, incl. the checkpoint token layout: pos_embed 1×261×1280 for Virchow2), plus the figure-script guard for `fig_m3_encoders.py`.
- **Asserted at run time:**
  - frozen Stage 1 thresholds equal in every Stage 2 / 3 split;
  - the no-repair Group B table equals Stage 2;
  - the archive is byte-identical after every repair (`archive_unchanged_everywhere: true` for both new encoders and ResNet-50 Reinhard);
  - the Reinhard statistics recomputed for each encoder equal the committed M4b `stats.csv`;
  - the old encoders' aggregate rows are unchanged.
- **Leakage:** the splits and the frozen thresholds are the committed v2.3 ones; no new split was drawn.
- **Reviewer subagent:** see the section at the end.

## Deviations from the methodology (and why)
0. **Not deviations but analysis choices, labelled in the tables:**
   - the H6 Spearman summaries and the share of margin lost are post hoc descriptive summaries;
   - the share of margin lost is unstable near chance (ResNet-50 far r₁: 4.03, because the seen AUROC is 0.535).
1. **Virchow2 fp16 weights (`half_weights: true`), approved in the instructions:** the whole network runs in float16 to fit 4 GB VRAM; the other encoders use fp16 autocast with fp32 weights. Re-extraction reproduces the stored features (cosine 0.999998). The effect against an fp32-weight reference was not measured; that would need more than 4 GB of VRAM.
2. **TCGA 4×4 check, patient bootstrap only:** its Group B is a fixed set of 4 centres, so a cluster bootstrap over 4 clusters is not meaningful. It stays supportive only (v2.5).
3. **Oracle comparison, patient bootstrap only:** as decided in the v2.7 instructions.
4. **Primary scores of UNI2-h and Virchow2:** set by the §5 rule's result (v2.6 states no expected value), computed and committed before each encoder's Stage 2.
5. **Compute side note:** the first UNI2-h load ran out of RAM in the 7.6 GB Docker VM, because Virchow2's Stage 2 was running in parallel. The checkpoint is now memory-mapped (`torch.load(mmap=True)`). Numerically identical; no features had been written.

## Open questions for review
1. **H6 decision rule:** §13 says H6 is decided "comparing ΔAUROC and the drop in (AUROC − 0.5)" but gives no threshold. Options:
   - (a) pairwise paired ΔAUROC differences between encoders under the cluster bootstrap. The replicates are shared, so this is possible, but not computed yet: about 20 min CPU with a small extension of `rq2_posthoc.py`.
   - (b) a majority-of-cells ρ rule. This would be post hoc, since the result (8 of 9) is already known.
   - (c) no decision with 4 encoders: report descriptively.

   My provisional reading is "the near-chance baseline drops most; the foundation models are not distinguishable".
2. **RQ2 wording for the foundation models:** UNI2-h and Virchow2 each have one declared cell under the cluster bootstrap, with mostly positive point estimates. Should the paper say "degradation not established under the hospital-cluster bootstrap (point estimates mostly positive)", with the patient-bootstrap results described as evidence within this hospital pool?
3. **Virchow2 r₁ vs r₃:** the primary score r₃ wins by 0.004 mean AURC. Should the paper add r₁ results for Virchow2 as a sensitivity in the main text?
4. **UNI2-h and Reinhard:** Reinhard moves UNI2-h's features the most (mean cosine 0.949), yet its retrieval and refusal do not change. Worth a sentence in the paper about "the stain direction is not the direction that matters for retrieval"?
5. **Virchow2 very_near Z-norm** (85% of the gap closed, but < 3 paired seeds): mention it in the main text as "not computable but notable"?
6. **PathoROB RI values** were copied from arXiv v1. The Nature Communications version was not accessible; can someone check it?

## Files changed
- **Code:**
  - `src/refusal/encoders.py`; `scripts/download_weights.py` (new), `check_hf_access.py`;
  - `scripts/reinhard_encode.py`, `reinhard_identity_check.py` (any encoder), `run_stage3_patient.py` (`--only`), `rq3_stage3.py` (cluster bootstrap), `oracle_centring.py` (norm diagnostic, `--encoders`).
- **Figures:**
  - `figures/fig_m3_encoders.py` (new), `primary_score.py`, `paper_numbers.py`, `figlib.py`;
  - `fig_stage2.py`, `fig_stage3.py`, `table_tile_vs_patient.py`, `fig_oracle_centring.py`, `make_all.py`.
- **Tests:** `tests/test_encoders.py` (new), `tests/test_figures.py`.
- **Configs and manifest:** `configs/m4b_stage3.yaml`, `configs/encoders/{uni2_h,virchow2}.yaml`, `configs/pathorob_robustness.yaml` (new, external input with citation); `data/MANIFEST.yaml`; `Makefile` (`m3-*`, `reinhard-encode` for all encoders).
- **Results:** `results/m3_*`, `results/m2b_stage1/{uni2_h,virchow2}`, `results/m4a_stage2/…`, `results/m4a_tcga4x4/…`, `results/m4b_stage3/…`, `results/m4b_stage3_oracle/…`; `figures/out/`.
- **Reports:** `reports/M3_encoders.md` (this), `reports/M4b_stage3_patient.md` (norm diagnostic, ResNet-50 Reinhard addendum); `REPRODUCE.md`.

## Reviewer subagent (methodology-reviewer) and fixes
- **Blocking, both fixed:**
  - **B1:** the four-encoder Stage 2/3 tables had only patient-bootstrap CIs. Now `stage2_main_{delta_auroc,frozen,rq2_decision}` and `stage3_{rq3_decision,closed_set}` show the cluster CI, the decision or verdict under each bootstrap, and the primary CI per encoder. `stage2_main_pooled_fnir` and `stage3_primary` state in their captions that they show point estimates / patient bootstrap only.
  - **B2:** the per-cell RQ1 decision, coverage and the α = 5% pooled result were added to the Summary.
- **Should-fix, applied:**
  - S1: coverage next to risk (here and in `m3_rq3`).
  - S2/S3: H6 labelled provisional; foundation-model-only ρ added to `m3_h6_rank`; "no paired test made" stated; share-of-margin caveat.
  - S4/S5: RQ2 and RQ3 wording.
  - S6: the Virchow2 very_near Z-norm counter-example.
  - S7: REPRODUCE timings, level-1 path, gated-embeddings note.
  - S8: `check_primary_scores` asserts the config equals `figures/out/primary_score.json`, in `rq3_stage3.py` and `run_stage3_patient.py`.
- **Notes, applied:**
  - N1: preprocessing checked against `config.json`.
  - N2: layout test for both architectures.
  - N3: unused input removed.
  - N4, N5, N7, N8: wording.
  - N6, N9: added as caveats and open question 6.
- **Checks the reviewer ran:**
  - a fresh clone reproduces every figure, table and `paper_numbers.json` byte for byte;
  - every report number it checked matches;
  - commit order confirms each primary score was committed before that encoder's Stage 2.

## M3 addendum (methodology v2.8; 2026-11-19)
Both analyses are **post hoc** (v2.8): the H6 ρ summaries and the per-cell RQ1 results above were seen first. No Stage 1–3 rerun; everything comes from committed per-query files.

### Decisions applied (prompts/next.md)
- **RQ2 wording:** cross-site degradation for the foundation models is **not established under the hospital-cluster bootstrap (point estimates mostly positive)**.
  - UNI2-h and Virchow2 each have 1 of 12 cells declared under the cluster bootstrap (primary for them); CONCHv1.5 has 0 of 12.
  - The ΔAUROC point estimates are positive in 11 of 12 (UNI2-h) and 10 of 12 (Virchow2) cells.
  - The patient-bootstrap results (7, 8 and 9 of 12 cells for UNI2-h, Virchow2 and CONCHv1.5) are evidence **within this pool of 17 Group B hospitals** only.
  - ResNet-50 keeps 5 of 12 cells under the cluster bootstrap.
- **UNI2-h and Reinhard:** one sentence for the paper. Reinhard moves UNI2-h's features the most of the four encoders (mean cosine 0.949), but its retrieval and refusal do not change.
- **Supplement only:** Virchow2 r₁ as a primary-score sensitivity; the Virchow2 very_near Z-norm cell.
- **PathoROB robustness index:** you are checking it against the published version.

### H6 test (`figures/out/m3_h6_pairs.md`; `scripts/h6_pairs.py`, `results/m3_h6_pairs/`)
- **Method (v2.8):**
  - Each encoder on its primary score: CONCHv1.5 r₁, ResNet-50 r₃, UNI2-h r₁, Virchow2 r₃.
  - Per level, the cross-site drop is ΔAUROC (= drop in AUROC − 0.5) and the share of the seen above-chance margin lost.
  - For each of the 6 encoder pairs, the difference A − B is bootstrapped with the hospital-cluster bootstrap, using replicates shared by all encoders, so the differences are paired.
  - The replicates are exactly those of `rq2_posthoc.py`: the script asserts that each encoder's own ΔAUROC and cluster CI equal the committed `sensitivity.csv`, and they do.
  - Reported: 95% percentile CI, two-sided bootstrap p, and p Holm-adjusted over the 6 pairs per level × metric (1000 replicates; smallest possible p = 0.002).
- **Result: no pair of encoders differs in its cross-site drop after Holm correction**, at any level, for either metric.
  - ΔAUROC: the smallest Holm-adjusted p is 0.34 (far, CONCHv1.5 − ResNet-50 = −0.083 [−0.196, +0.001]). No unadjusted CI excludes 0.
  - Share of margin lost: the smallest Holm-adjusted p values are 0.072 (far) and 0.096 (near), both ResNet-50 − UNI2-h (+0.37 [+0.12, +0.75] and +0.40 [+0.08, +0.96]).
  - Unadjusted CIs exclude 0 in 5 of 18 share-of-margin pairs, all ResNet-50 vs a foundation model at far or near (ResNet-50 loses more). They do not survive Holm.
- **H6 statement for the paper:** "With four encoders and 17 unseen hospitals, the cross-site AUROC drop could not be shown to differ between encoders (paired hospital-cluster bootstrap, Holm over six pairs, post hoc). The ImageNet baseline tends to lose the largest share of its above-chance margin, but this does not survive multiplicity correction. The ρ summaries are descriptive only."
  - H6 is therefore **not supported**: better seen-site encoders are not shown to degrade less.

### RQ1 guarantee check at small answered sets (`figures/out/rq1_rule_pooled_errors.md`; `figures/table_rq1_guarantee.py`)
- **Method (v2.8):**
  - Per track, encoder, α and rule, all certified runs (seed × level × r₁/r₂/r₃) that answer at least one test query are pooled.
  - **Pooled:** Σ errors / Σ answered, with the two-sided Clopper–Pearson 95% CI that v2.8 names.
    - That CI is only nominal. The same patients are answered in several runs (seeds, levels, r₁/r₂/r₃; e.g. UNI2-h α = 20%: 8,407 answers from 1,576 patients), and CP treats repeated answers as independent.
    - So I added a patient-cluster bootstrap 95% CI: one Poisson(1) count per patient, shared by all runs, with the n_boot and seed of `rq2_stage2.py`. This CI decides "below α" (upper end ≤ α), "above α" (lower end > α) or "includes α".
  - **Per run:** a failure only if the lower end of the two-sided CP 95% CI of that run's test risk exceeds α (my choice of level; see open question A2).
  - Counts are recomputed from the per-query files and match `split_metrics.csv` (asserted in code).
- **Tile track:** the risk-controlled rule certifies no run at any α (CONCHv1.5, ResNet-50), so there is nothing to check there. The hand-set rule's 4 CONCHv1.5 runs at α = 20% have pooled risk 0.232 [0.207, 0.257] (tiles resampled by patient), above α.
- **Patient track, risk-controlled rule:**
  - **No run fails** under the per-run CP criterion, for any encoder at any α.
  - **The pooled risk is never above α.** It is below α in every cell except α = 5% for UNI2-h and Virchow2, where the CI includes α. The CIs below are the patient-cluster CIs.

    | Encoder | α = 5%: runs, median answered, pooled risk | α = 10% | α = 20% |
    |---|---|---|---|
    | CONCHv1.5 | 3 runs, 54 patients, 2/173 = 0.012 [0.000, 0.031] | 18, 66, 0.057 [0.040, 0.075] | 56, 114, 0.118 [0.106, 0.132] |
    | ResNet-50 | not certifiable | not certifiable | 4, 51, 0.147 [0.101, 0.196] |
    | UNI2-h | 5 runs, 65 patients, 14/331 = 0.042 [0.023, 0.065] | 20, 74, 0.059 [0.046, 0.075] | 64, 144, 0.129 [0.116, 0.142] |
    | Virchow2 | 3 runs, 68 patients, 6/215 = 0.028 [0.009, 0.052] | 9, 66, 0.056 [0.039, 0.075] | 43, 128, 0.128 [0.113, 0.144] |

- **This revises the α = 5% reading in the Summary above.**
  - UNI2-h's 2 of 5 "failures" at α = 5% are runs with about 60 answered patients each. Neither run's CP lower bound exceeds 5%, and the pooled risk of all 5 runs is 4.2%.
  - So the raw failures are consistent with test-sample noise. The data do not show the guarantee failing at α = 5%. But with 3–5 certified runs and 54–68 answered patients per run, they cannot confirm it either.
- **Hand-set rule, for comparison:**
  - Its pooled risk is close to α (CI includes α) at α = 5% and 10% for every foundation model, and it is above α for ResNet-50 at α = 10% (0.147 [0.101, 0.196]).
  - Per-run CP failures: 0–4 runs per cell, e.g. Virchow2 α = 10% 4/30, UNI2-h α = 5% 3/28. The CI on the share of failing runs is nominal too, because runs share patients.
  - This is the expected behaviour of a threshold set without a bound.

### Checks
- `pytest`: 154 passed (new: Holm and bootstrap-p unit tests on hand-computed examples; figure scripts registered in the hard-coded-number guard).
- `make figures` from scratch: every earlier figure and table is byte-identical; only their sidecars (commit hash) changed. New outputs: `m3_h6_pairs`, `rq1_rule_pooled_errors`, and the new `paper_numbers.json` keys `m3.h6_pairs.*` and `rq1_guarantee.*`.

### Open questions (addendum)
- **A1.** The H6 test supports "no difference shown". Should the paper also say that the ResNet-50 share-of-margin result is suggestive (unadjusted p 0.012 and 0.016), or leave it to the table?
- **A2.** For the per-run failure I used the lower end of the **two-sided** CP 95% interval (one-sided 97.5%), matching the other CIs. v2.8 does not fix the level. I checked a one-sided 95% bound with a one-off script (not committed, not quoted in the paper). It changes no risk-controlled result (still 0 failing runs everywhere); only the hand-set counts rise by 1–2 runs in 7 cells (e.g. UNI2-h α = 10%: 1 → 3 of 55). Keep two-sided? v2.8 also does not define "compared with α" for the pooled check; I used the CI's upper end ≤ α for "below α".
- **A3.** v2.8 names a Clopper–Pearson CI for the pooled check. Because pooled answers repeat patients, I report CP as nominal and decide with the patient-cluster bootstrap CI. Is that acceptable, or should the pooled check be split per score (r₁, r₂, r₃) instead?
- **A4.** Holm is applied over the 6 pairs **per level × metric** (6 families). v2.8 says "per level × primary score", which I read as the same thing, since each encoder has one primary score. Should the family instead span the 3 levels (18 pairs per metric)? The conclusion would not change: no pair survives even the current, smaller families.

- **A5 (found while fixing the review; affects every hospital-cluster CI since M4a).**
  - In a cluster replicate, a seed whose Group B hospitals all draw a count of 0 has no unseen queries. Its ΔAUROC is then undefined, and that seed is left out of the replicate's mean over seeds. `rq2_posthoc.py` and `rq3_stage3.py` do the same (`nanmean`), and `h6_pairs.py` keeps it so its CIs equal the committed ones.
  - This is frequent: 471 (far), 463 (near) and 603 (very_near) of 1000 replicates leave out at least one seed, and up to 4, 7 and 6 of the 10 seeds (`results/m3_h6_pairs/encoder_drops.csv`).
  - The same seeds are left out for every encoder in a replicate, so the H6 pairing is unaffected.
  - Within one encoder, though, those replicates average over fewer seeds, which probably widens the cluster CIs somewhat.
  - Alternatives: resample hospitals once per replicate and compute AUROC on the pooled query set of all seeds; or report this as a caveat only. I have not changed anything, since the cluster CIs are already committed and quoted. Your call.

### Reviewer subagent (methodology-reviewer) on the addendum, and fixes
- **Checks that passed:**
  - The pairing is real: all four encoders have identical patient, hospital and no-match sets in all 30 seen and 30 unseen splits.
  - The bootstrap p-value agrees with the CI; the Holm correction and its family are correct.
  - The share of margin lost matches `m3_h6`.
  - No leakage; the §4 error definition is used.
  - The `split_metrics.csv` check actually ran (677 certified rows).
  - Certified-run counts and raw "risk > α" counts equal `rq1_rule_pooled`.
  - Every report number it spot-checked matches; no hard-coded numbers; sidecars present.
- **Blocking, fixed:** the pooled CP CI treats repeated patients as independent. CP is now labelled nominal, and a patient-cluster bootstrap CI decides the comparison with α (see above). The only verdict that changed: ResNet-50 risk-controlled at α = 20% moves from "includes α" to "below α".
- **Should-fix, applied:**
  - Results and figures were regenerated from committed code, so `run.json` and the sidecars record a clean commit.
  - A missing `results/m3_h6_pairs/pairs.csv` now stops `make figures` and `make paper-numbers` instead of silently dropping the table.
  - `h6_pairs.py` asserts that no replicate's ΔAUROC or share of margin lost is undefined (`n_nonfinite_replicates`, all 0). It also records how often a seed is left out of a replicate (see A5).
  - It also asserts each Holm family has exactly 6 finite p-values.
- **Notes:** the Holm-family wording and the CP level are open questions A2–A4. A REPRODUCE line now says `primary_score.py` must run before `make h6-pairs` on a fully clean rebuild.

## M3 addendum 2 (methodology v2.9; 2026-11-19): cluster-bootstrap sensitivity (A5)
**Decisions applied:**
- A1: one cautious sentence in the paper about ResNet-50's share of margin; but see the H6 bullet below.
- A2: two-sided CP lower bound kept; the one-off one-sided script is not committed.
- A3: CP reported as nominal; the patient-cluster CI decides.
- A4: Holm over 6 pairs per level × metric.
- A5: this sensitivity; the committed CIs stay primary.

**Method** (`scripts/cluster_pooled.py`, `configs/cluster_pooled.yaml` → `results/cluster_pooled/`; tables `figures/out/cluster_bootstrap_variants.md` and `cluster_variants_{rq2,h6,rq3,differences}.md`; post hoc):
- The replicates are exactly the committed shared ones: patient Poisson counts (seed 2026), times Group B hospital Poisson counts (seed 2027) on the unseen sides, 1000 replicates.
- Each AUROC is computed on the **pooled queries of all 10 seeds of a level** (seen queries pooled likewise), so no replicate loses a seed. No replicate is non-finite.
- Point estimate = the pooled difference on the original data, so it differs slightly from the committed mean over seeds.
- Analyses:
  - RQ2 ΔAUROC for all four encoders (r₁, r₂, r₃, Mahalanobis gate). The risk part of the rule is unchanged.
  - H6 pairs, with Holm as before.
  - RQ3 AUROC gap closed for Reinhard, centring and ComBat, with the frozen rule and the variant's own Stage 2 declaration.
- **Caveat (reviewer): pooling also changes what is estimated, not only the seed drop-out.**
  - Seeds are weighted by their number of match × no-match pairs, not equally.
  - Match queries of one seed are ranked against no-match queries of another seed, whose archive and missing diagnosis differ. This matters most for the Mahalanobis gate, whose scale is specific to each archive (ResNet-50 far: no-match median about −775 to −1222 across seeds).
  - The pooled ΔAUROC point estimates differ from the committed ones by −0.043 to +0.019 (−0.027 to +0.019 for r₁/r₂/r₃; column "Pooled − committed point" in `cluster_variants_rq2`). That is the same order as the effects.
  - So part of every changed conclusion below comes from this different estimate, not only from fixing the seed drop-out.
- The RQ2 risk part (unseen risk at frozen thresholds) stays the committed per-seed mean, which has the same seed drop-out; v2.9 covers the AUROC only.

**What differs** (`cluster_variants_differences.md`; every cell where a conclusion changes):

| Analysis | Committed (primary) | Pooled variant | Cells that differ |
|---|---|---|---|
| RQ2 cells declared (of 12): CONCHv1.5 / ResNet-50 / UNI2-h / Virchow2 | 0 / 5 / 1 / 1 | 1 / 7 / 1 / 0 | 4 |
| H6 pairs significant after Holm (of 36) | 0 | 2 | 2 |
| RQ3 "works" (of 108 embedding / image repair cells) | 0 | 0 | 0 |
| RQ3 "does not work" | 15 | 21 | 12 |

- **RQ2: borderline cells move in both directions.**
  - Newly declared:
    - CONCHv1.5 near r₁: +0.056 [+0.005, +0.125].
    - ResNet-50 very_near r₁: +0.062 [+0.002, +0.129].
    - ResNet-50 very_near r₃: +0.041 [+0.000, +0.090].
  - No longer declared: Virchow2 very_near r₃, +0.066 [−0.002, +0.186] (committed +0.054 [+0.001, +0.197]).
  - Every changed cell has a CI end within 0.005 of 0. The CI widths are about the same overall: the median ratio of pooled to committed width is 0.93 (far), 1.02 (near) and 1.00 (very_near), with a range of 0.74–1.29.
  - **RQ2 statement unchanged:** for the foundation models, degradation is not established under the hospital-cluster bootstrap (0–1 cells of 12 under either variant; point estimates mostly positive). For the record, under the pooled variant the one declared foundation-model cell is CONCHv1.5 near r₁ instead of Virchow2 very_near r₃.
- **H6: the conclusion differs, so both are stated (v2.9).**
  - ΔAUROC: no pair differs under either variant (pooled: smallest Holm p 0.18).
  - Share of margin lost at **far**: under the pooled variant ResNet-50 loses more than CONCHv1.5 (−0.50 [−0.88, −0.14] for CONCHv1.5 − ResNet-50, Holm p 0.048) and more than UNI2-h (+0.41 [+0.16, +0.68], Holm p 0.048). Under the committed variant the Holm p values are 0.12 and 0.072.
  - **This result is fragile.** Both pooled raw p values are 8/1001, i.e. only 3 of 1000 replicates fall on the other side of 0, and Holm multiplies by 6. One more crossing replicate would make it non-significant. I did not increase the number of replicates: choosing it after seeing the result would be choosing the analysis. No other level or metric differs.
  - **Suggested wording (main text):** "No encoder pair differs in ΔAUROC. ResNet-50 tends to lose a larger share of its above-chance margin than the foundation models; this is not significant after Holm correction in the primary analysis." The pooled-variant result goes in the supplement as "borderline in a post hoc sensitivity (Holm p = 0.048, far level only)".
  - H6 as stated (better seen-site encoders degrade less) remains **not supported** among the foundation models.
- **RQ3: unchanged; no repair works under either variant.**
  - The 12 changed verdicts all follow from the changed Stage 2 declarations.
  - The newly declared CONCHv1.5 near and ResNet-50 very_near cells get "does not work": every repair moves AUROC away from the seen value (gap closed −7% to −68%).
  - The Virchow2 very_near r₃ repairs move from "does not work" (gap closed 2–8%) to "no degradation declared".

**Checks:**
- `pytest`: 156 passed. New: `auroc_weighted_many` equals the row-wise `auroc_weighted`, ties included, and gives 8/9 on the methodology example.
- `make figures` from scratch: every earlier table and figure is byte-identical; only the sidecars changed.
- Results were regenerated from the committed code (`git_dirty: false`).

**Open question (addendum 2):**
- **B1.** H6 share of margin at far: is the suggested wording acceptable (main text gives the primary result; the borderline pooled result, Holm p 0.048 resting on 3/1000 replicates, goes to the supplement)?
- **B2.** Pooling across seeds measures something slightly different (seeds weighted by query pairs; pairs across archives). Is it acceptable as the v2.9 sensitivity as is? Or should it be limited to r₁/r₂/r₃ and leave out the Mahalanobis gate, whose scale is archive-specific? None of the 4 changed RQ2 cells is a Mahalanobis cell, so this choice would change no listed difference.

### Reviewer subagent (methodology-reviewer) on addendum 2, and fixes
- **No blocking issues.**
- **Checks it ran:**
  - Rebuilt the replicates and reproduced the committed per-seed-mean CIs to 5 decimals; RQ3 uses the same replicates.
  - Rerun is byte-identical.
  - RQ2 rule and RQ3 verdict order match `rq3_stage3.py`.
  - All 4 RQ2 and 12 RQ3 changes are listed in the differences table.
  - No leakage; figure rules met.
- **Should-fix, applied:**
  - The pooling caveat now has numbers, and a "Pooled − committed point" column was added.
  - The H6 fragility is stated (3/1000 replicates), with supplement-only wording.
  - The run now records every config it reads and the effective n_boot.
  - The closed-set loss check is NaN-safe, as in `decisions()`; no NaN occurs, so no result changes.
- **Notes, applied:**
  - RQ2 CIs are shown with 4 decimals (ResNet-50 very_near r₃ pooled CI low = +0.0002).
  - One line now says the risk part keeps the per-seed mean.
