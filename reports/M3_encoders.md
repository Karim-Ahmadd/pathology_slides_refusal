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
  - **Rule part (pooled, post hoc v2.5), at α = 10% and 20%:** the risk-controlled rule fails far less often than the hand-set rule. UNI2-h 2/20 and 3/64 runs vs 26/55 and 32/80 (Fisher p = 0.003 and < 0.001). Virchow2 0/9 and 2/43 vs 18/30 and 25/73.
- **RQ2 (cross-site), hospital-cluster bootstrap primary for the new encoders (v2.6):**
  - **UNI2-h:** degradation declared only for the Mahalanobis gate at near (ΔAUROC +0.090, cluster CI [+0.011, +0.223]).
  - **Virchow2:** degradation declared only for r₃ at very_near (+0.054 [+0.001, +0.197]), which is borderline.
  - **Patient bootstrap:** it would declare 7 of 12 cells (UNI2-h) and 8 of 12 (Virchow2), but with the cluster bootstrap almost all CIs include 0. This is the same pattern as CONCHv1.5 (0 of 12 under the cluster bootstrap), so the cross-site "gaps" depend on which hospitals are unseen.
- **RQ3:** **no repair works for any of the four encoders, under either bootstrap.**
  - Centring and ComBat lower AUROC at far and near and cost 2–9 points of top-5 accuracy, for every encoder.
  - Reinhard (now all four encoders, v2.7) is neutral: primary-score AUROC change −0.016 to +0.004, top-5 accuracy change −0.0 to +2.5 points.
  - Z-norm and local recalibration raise the standardised risk where they can be computed.
- **H6: partly supported.**
  - **Across four encoders:** better seen-site AUROC goes with a smaller drop (Spearman ρ < 0 in 8 of 9 level × score cells, −0.2 to −0.8). This is driven by ResNet-50, which is near chance and drops most.
  - **Among the three foundation models:** the drops overlap (all cluster CIs overlap).
  - **PathoROB's ranking:** its robustness index does not predict the order of the drops. ρ > 0 in 8 of 9 cells, but the RI values differ by only 0.017.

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

**Old encoders unchanged (asserted when each aggregate was rebuilt):** every CONCHv1.5 / ResNet-50 row is byte-identical to the committed M2b / M4a / M4b version:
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
6. **Reinhard for all four (v2.7):** ResNet-50 re-encoded (~3 min) and run through Stage 3 Reinhard only (`run_stage3_patient.py --only reinhard`), so its other Stage 3 outputs were not rewritten. Addendum in `reports/M4b_stage3_patient.md`.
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
| Virchow2 | 14 "does not work", 17 "not computable", rest "no degradation declared" or "no gap" | 3 "does not work", 8 "not computable", rest "no degradation declared" |
| CONCHv1.5 / ResNet-50 | unchanged from M4b | CONCHv1.5: all "no degradation declared"; ResNet-50: 7 "does not work", 15 "not computable" |

**No "works" anywhere.** Effects on each encoder's primary score, as AUROC change vs no repair (patient CI) and top-5 accuracy change:

| Repair | UNI2-h r₁ (far / near / very_near) | Virchow2 r₃ (far / near / very_near) |
|---|---|---|
| Centring | −0.014 / −0.030 / +0.008; top-5 −2.1 / −2.0 / −2.2 points | −0.004 / −0.027 / +0.001; top-5 −2.4 / −3.5 / −4.4 points |
| ComBat | similar to centring | similar to centring |
| Reinhard | −0.002 / +0.004 / +0.003; top-5 +1.1 / +0.4 / +1.0 points | +0.001 / −0.001 / +0.004; top-5 +0.3 / +0.6 / +0.9 points |
| Z-norm (UNI2-h near) | standardised risk at α = 10%: 0.058 → 0.104 | — |
| Z-norm (Virchow2 far / near) | — | standardised risk at α = 20%: 0.210 → 0.450 and 0.151 → 0.271 |
| Recalibration (Virchow2) | — | where computable, standardised risk rises (e.g. recal30 far α = 20%: 0.130 → 0.198); most cells "not computable": τ̂_B refuses everything at that hospital |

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
- **The cluster bootstrap removes most cross-site degradation**, for the new encoders as for CONCHv1.5, because the 10 seeds share a small pool of 17 Group B hospitals. The CIs (width about 0.1–0.2) are wide for every foundation model.
- **The Reinhard identity control** gives cosine ≥ 0.99997 for every encoder. The normalisation pipeline itself is not what moves the features.
- **Plausibility flags:** 8 new flags, all UNI2-h, in the TCGA 4×4 GPCC + JHU sensitivity subset (`results/m4a_tcga4x4/unseen_gpcc_jhu/plausibility.json`): risk exactly 0 at about 54% coverage. With so few unseen patients a run without errors is expected, and that subset is a supportive check only. No flags in the main tracks.
- **Primary score margins:** the Virchow2 primary score margin is small (r₃ 0.331 vs r₁ 0.335 mean AURC). Its RQ3 decisions on r₃ should be read with that in mind; the embedding-repair results for r₁, r₂ and r₃ are in `stage3_*` tables and show the same pattern.

## Checks
- **Tests:** 150 passed (`pytest -q` in the container). New: `tests/test_encoders.py` (2), plus the figure-script guard for `fig_m3_encoders.py`.
- **Asserted at run time:**
  - frozen Stage 1 thresholds equal in every Stage 2 / 3 split;
  - the no-repair Group B table equals Stage 2;
  - the archive is byte-identical after every repair (`archive_unchanged_everywhere: true` for both new encoders and ResNet-50 Reinhard);
  - the Reinhard statistics recomputed for each encoder equal the committed M4b `stats.csv`;
  - the old encoders' aggregate rows are unchanged.
- **Leakage:** the splits and the frozen thresholds are the committed v2.3 ones; no new split was drawn.
- **Reviewer subagent:** see the section at the end.

## Deviations from the methodology (and why)
1. **Virchow2 fp16 weights (`half_weights: true`), approved in the instructions:** the whole network runs in float16 to fit 4 GB VRAM; the other encoders use fp16 autocast with fp32 weights. Re-extraction reproduces the stored features (cosine 0.999998). The effect against an fp32-weight reference was not measured; that would need more than 4 GB of VRAM.
2. **TCGA 4×4 check, patient bootstrap only:** its Group B is a fixed set of 4 centres, so a cluster bootstrap over 4 clusters is not meaningful. It stays supportive only (v2.5).
3. **Oracle comparison, patient bootstrap only:** as decided in the v2.7 instructions.
4. **Primary scores of UNI2-h and Virchow2:** set by the §5 rule's result (v2.6 states no expected value), computed and committed before each encoder's Stage 2.
5. **Compute side note:** the first UNI2-h load ran out of RAM in the 7.6 GB Docker VM, because Virchow2's Stage 2 was running in parallel. The checkpoint is now memory-mapped (`torch.load(mmap=True)`). Numerically identical; no features had been written.

## Open questions for review
1. **H6 decision rule:** §13 says H6 is decided "comparing ΔAUROC and the drop in (AUROC − 0.5)" but gives no threshold. I report it as partly supported: the near-chance baseline degrades most, and the foundation models are indistinguishable, with PathoROB's RI not predictive. Is that the intended reading? Alternatives:
   - a pre-set rule such as ρ < 0 in a majority of cells (met: 8 of 9);
   - or no decision with 4 encoders.
2. **Mostly non-degradation under the cluster bootstrap:** UNI2-h and Virchow2 each have one declared cell. Should the paper state RQ2 as "no robust cross-site degradation for foundation models on PathoROB-TCGA" and treat the patient-bootstrap results as within-hospital-pool evidence?
3. **Virchow2 r₁ vs r₃:** the primary score r₃ wins by 0.004 mean AURC. Should the paper add r₁ results for Virchow2 as a sensitivity in the main text?
4. **UNI2-h and Reinhard:** Reinhard moves UNI2-h's features the most (mean cosine 0.949), yet its retrieval and refusal do not change. Worth a sentence in the paper about "the stain direction is not the direction that matters for retrieval"?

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
