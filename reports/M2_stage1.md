# M2: splits and Stage 1 (seen-site refusal, PathoROB-TCGA)

**Date:** 2026-11-10

**Code commit:** `c207223`. All splits and Stage 1 results were generated from it, and every `run.json` shows `git_dirty: false`. The threshold simulation comes from `a8212fd`.

**Machine:** laptop (RTX 3050 Ti Laptop 4 GB for the feature extraction; 16-core CPU for everything in M2), Docker image `pathorefusal:0.2.0`.

**Status: done, with one main finding that needs your decision.** On this data the pre-registered risk-controlled rule (30% coverage start) certifies nothing at α ≤ 20%, for both encoders (open question 1).

**Commits in this round:**

| Commit | Content |
|---|---|
| `a8212fd` | Part A: v2.2 §6 thresholds; methodology v2.2 and next.md as provided |
| `b5f3806` | Part B code; UNI2-h config |
| `f2d301c` | CONCHv1.5 weight hash |
| `89482e2` | M1: CONCHv1.5 subset |
| `c207223` | M2 code |
| this commit | results, reports, docs |

## What was done

### Part A: threshold rules, methodology v2.2 §6
- `select_threshold_risk_controlled` and `select_threshold_handset` take `min_coverage_start`. The scan starts at the first grid point with calibration coverage ≥ 30% **and** n ≥ n_min, counted from scores only. The configs pre-register 0.30.
- The plain n_min start (`min_coverage_start=0`) is kept as a sensitivity check.
- The no-early-stop hand-set variant now uses the same grid and start.
- `threshold_grid_from_scores` appends **−∞** (answer everything) as the loosest point.
- Item 7 of `methodology-reviewer` was updated to v2.2 and item 21 was added (CIs resample patients).

Guarantee simulation (`make simulate`; AUROC 0.95, 1/3 no-match, 600 calibration queries, 300 runs, grid = 100 quantiles + −∞). "Violation" is the share of runs with test risk > α; it must be ≤ δ = 0.05.

| α | Wrong votes among matches | Rule | Violation | Mean coverage |
|---|---|---|---|---|
| 5% | 0% | risk-controlled, 30% start (main) | 0.040 | 0.470 |
| 5% | 0% | risk-controlled, n_min start | 0.037 | 0.383 |
| 5% | 0% | SGR | 0.010 | 0.336 |
| 5% | 0% | hand-set, 30% start | 0.427 | 0.579 |
| 5% | 3% | risk-controlled, 30% start (main) | 0.033 | 0.072 |
| 5% | 3% | risk-controlled, n_min start | 0.010 | 0.028 |
| 5% | 3% | SGR | 0.000 | 0.013 |
| 5% | 3% | hand-set, 30% start | 0.480 | 0.386 |
| 10% | 0% | risk-controlled, 30% start (main) | 0.033 | 0.639 |
| 10% | 0% | risk-controlled, n_min start | 0.033 | 0.623 |
| 10% | 0% | SGR | 0.007 | 0.613 |
| 10% | 0% | hand-set, 30% start | 0.397 | 0.686 |
| 10% | 3% | risk-controlled, 30% start (main) | 0.033 | **0.524** |
| 10% | 3% | risk-controlled, n_min start | 0.023 | 0.137 |
| 10% | 3% | SGR | 0.010 | 0.404 |
| 10% | 3% | hand-set, 30% start | 0.463 | 0.636 |
| 20% | 0% | risk-controlled, 30% start (main) | 0.017 | 0.781 |
| 20% | 0% | risk-controlled, n_min start | 0.017 | 0.773 |
| 20% | 0% | SGR | 0.007 | 0.763 |
| 20% | 0% | hand-set, 30% start | 0.363 | 0.819 |
| 20% | 3% | risk-controlled, 30% start (main) | 0.020 | 0.747 |
| 20% | 3% | risk-controlled, n_min start | 0.017 | 0.420 |
| 20% | 3% | SGR | 0.003 | 0.726 |
| 20% | 3% | hand-set, 30% start | 0.420 | 0.790 |

- The guarantee holds in every risk-controlled and SGR cell; the largest violation is 0.040 (Monte Carlo SE ≈ 0.011).
- The hand-set rule exceeds α in 36–48% of runs.
- The 30% start restores coverage at α = 10% with 3% wrong votes (0.14 → 0.52), as M0 Q5 predicted.
- At α = 5% with 3% wrong votes coverage stays low (0.07), because α is close to the wrong-vote rate.

### Part B: M1 on all data
- ResNet-50: all 60,690 PathoROB-TCGA tiles at 634 tiles/s and all 22,402 Camelyon tiles at 637 tiles/s.
- CONCHv1.5: all PathoROB-TCGA tiles at 20.3 tiles/s (48 min).
- 10-tile checks (10 random tiles per dataset): cosine 1.000000 everywhere.
- Details are in the Update section of `reports/M1_pathorob_subset.md`.

### Part C: M2

**1. Hospitals** (`configs/hospitals_tcga.yaml`):
- 26 PathoROB centres map to **23 canonical hospitals**. Three alias pairs are merged: MSKCC + Memorial Sloan Kettering, UCSF + University of California San Francisco, UNC + University of North Carolina.
- **Tissue brokers** (never Group B): Asterand, Cureline, ILSBio, International Genomics Consortium.

**2. Diagnoses** (`configs/diagnoses_tcga.yaml`). Please check this mapping.

| Organ | Diagnoses (abbr.) | Sibling group |
|---|---|---|
| bladder | BLCA | – |
| brain | LGG, GBM | brain (gliomas) |
| breast | BRCA | – |
| cervix | CESC | – |
| colorectum | COAD, READ | colorectum |
| oesophagus | ESCA | – |
| head and neck | HNSC | – |
| kidney | KICH, KIRC, KIRP | kidney (RCC subtypes) |
| liver | LIHC | – |
| lung | LUAD, LUSC | lung |
| pancreas | PAAD | – |
| prostate | PRAD | – |
| skin | SKCM | – |
| stomach | STAD | – |
| thyroid | THCA | – |
| uterus | UCEC | – |

Difficulty levels (§7):
- **far:** whole organs are held out (no diagnosis of that organ stays in the archive).
- **very_near:** single diagnoses of a sibling group are held out, with at least one sibling staying in the archive.
- **near is empty.** It means "other, non-sibling diagnosis from an organ present". Every PathoROB-TCGA organ with more than one diagnosis contains only siblings, so no diagnosis qualifies. As instructed, I did not improvise a definition (open question 2). Only far and very_near are generated.

**3. Splits** (`scripts/make_splits.py`, `configs/m2_splits.yaml`, `results/splits/`). There are 10 seeds × 2 levels = 20 splits.

*Group B (unseen hospitals):*
- Non-broker hospitals are drawn in random order. One is added only if every diagnosis it contributes keeps ≥ 10 patients in Group A (the §8 rule, checked jointly for all of Group B).
- Drawing stops once Group B holds ≥ 15% of patients. This share is my choice (open question 3).
- All 19 non-broker hospitals pass the rule individually. Each split records the eligible and chosen hospitals.
- Group B depends only on the seed, so far and very_near of the same seed share it.

*Held-out diagnoses:*
- Units are drawn at random (organs for far, single diagnoses for very_near). A unit is added only while the held-out Group A patients stay ≤ 32% of Group A; drawing stops at ≥ 20%.
- The draw is repeated deterministically (attempt number recorded) when the set repeats an earlier seed of that level, **or when it leaves a Group A hospital with no archive patients** (reviewer B1).

*Roles and calibration:*
- Group A patients are split into archive / calibration / seen-site test, stratified by hospital × diagnosis, using largest-remainder rounding:
  - 60 / 20 / 20 for match diagnoses;
  - 50 / 50 (calibration / test) for held-out diagnoses.
- Group B patients form the cross-site test, unused until Stage 2.
- Calibration uses **one random tile per patient** (fixed seed). The seen-site test uses all 30 tiles of each test patient.

*Assertions in `check_split`, run for every split before it is written:*
- no patient overlap across roles;
- no Group B hospital in the archive, calibration or seen-site test;
- no brokers in Group B, and the §8 rule holds;
- held-out diagnoses absent from the archive;
- every seen-site query's hospital has archive patients;
- far: the held-out organs are absent from the archive;
- very_near: a sibling diagnosis stays in the archive;
- every calibration tile belongs to its patient.

| | far | very_near |
|---|---|---|
| Archive patients (tiles) | 735–812 (22,050–24,390) | 758–832 (22,740–24,960) |
| Calibration patients = queries | 442–502 | 426–472 |
| Seen-site test patients (tiles) | 417–476 (12,540–14,280) | 400–448 (12,000–13,440) |
| No-match share, calibration / seen-site test | 39–50% / 41–50% | 35–45% / 36–46% |
| Group B patients (unused in Stage 1) | 309–406 | 309–406 |

Held-out sets: `results/splits/summary.csv`. Examples:
- `far_seed0`: BLCA, COAD, LIHC, PAAD, PRAD, READ.
- `very_near_seed0`: GBM, KIRC, KIRP, LUAD, READ.

**4. Search and scores** (`src/refusal/retrieval.py`):
- **Search:** FAISS flat inner product on L2-normalised features (cosine), top-5 archive tiles.
- **Archive leave-one-patient-out** (for the grid): an archive tile never retrieves tiles of its own patient. This covers TCGA-50-5066's two slides.
- **r₁:** S₁.
- **r₂:** S₁ − S₂′, where S₂′ is the best similarity over the **whole archive** among tiles whose diagnosis differs from the top-1 tile's. It is computed exactly, as a per-diagnosis maximum.
- **r₂ plain:** S₁ − S₂.
- **r₃:** majority share of the top-5. Ties go to the tied diagnosis with the best-ranked tile, so N1 in concepts §17 gives "ductal".
- **r₃ rank:** the 1/rank-weighted share of the vote diagnosis.
- **Vote:** the top-5 majority.
- **Unit tests:** the concepts §17 values (M1 → 0.88 / 0.08 / 0.8, N1 → 0.84 / 0.01 / 0.4, plus M2 and N2), r₂ beyond the top-5, and leave-one-patient-out against brute force. A test also shows that permuting the test queries' labels changes no score and no threshold (CLAUDE.md rule 5).

**5. Thresholds** (`src/refusal/stage1.py`):
- For each score, the grid is 100 quantiles of the archive leave-one-patient-out scores plus −∞.
- Calibration errors are no-match queries or wrong votes.
- **Main rules**, at α ∈ {5, 10, 20}% and δ = 0.05: hand-set and risk-controlled, both with the 30% start.
- **Sensitivity rules:** risk-controlled with the n_min start, SGR, and hand-set without early stop.

**6. Baselines:**
1. Top-5 without refusal.
2. The global r₁ hand-set threshold. In Stage 1 this is the same as the r₁ hand-set variant, and every score is compared against it.
3. The **feature-level far-OOD gate** (`maha`), our label-free stand-in for ACIR's image-level gate:
   - Mahalanobis distance of the query embedding to the whole archive (Ledoit–Wolf shrinkage covariance), thresholded with the same rules.
   - Its archive scores for the grid are cross-fitted in 5 folds by patient. Leave-one-patient-out is too costly to refit.

**7. Metrics and statistics:**
- **Metrics:** AUROC, FPR@95%TPR, FNIR@FPIR 1% / 5%, AURC, and per frozen threshold the test risk, coverage, false-refusal rate and FPIR; closed-set top-1 and top-5 macro-F1 on match queries.
- **CIs:**
  - patient-level **Poisson bootstrap**, 1,000 replicates;
  - each TCGA patient gets one count per replicate, shared by every split and both encoders, which keeps replicates paired across seeds and scores;
  - computed from the committed per-query files.
- **Differences vs r₁:** bootstrap CIs, plus paired Wilcoxon across the 10 seeds.

**8. Outputs** (`results/m2_stage1/`):
- one per-query file per encoder and split (scores, top-5 tiles / diagnoses / similarities, vote, decisions of the main rules);
- `thresholds.csv` (τ for every rule, with calibration counts);
- `split_metrics.csv`, `summary.{csv,md}`, `differences.csv`, `wilcoxon.csv`, `plausibility.json`.

## Commands run
All commands ran in `pathorefusal:0.2.0` from a clean clone of the repo at the commit stated above, with `data/`, `features/` and `results/` mounted. `make` is still not installed on this machine, so these are the exact commands the `make` targets run.
```
python -m pytest -q                                   # 84 passed
python scripts/simulate_thresholds.py --run-id m2_threshold_simulation      # a8212fd
python scripts/extract_features.py / check_features.py ...                  # see M1 report update
python scripts/make_splits.py --config configs/m2_splits.yaml               # c207223
python scripts/run_stage1.py --config configs/m2_stage1.yaml --encoder resnet50    # 43 min
python scripts/run_stage1.py --config configs/m2_stage1.yaml --encoder conch_v15   # 20 min
python scripts/summarise_stage1.py --config configs/m2_stage1.yaml          # 4 min, 1,000 replicates
```

## Key numbers
All values are the mean over 10 seeds with a 95% patient-bootstrap CI; full tables are in `results/m2_stage1/summary.md`.

**Level 1: score quality (seen-site test)**

| Encoder | Level | r₁ AUROC | r₂ AUROC | r₃ AUROC | Mahalanobis gate AUROC | r₁ FNIR@FPIR 5% | r₂ FNIR@FPIR 5% | r₁ AURC | r₂ AURC | r₃ AURC |
|---|---|---|---|---|---|---|---|---|---|---|
| CONCHv1.5 | far | **0.734** [0.722, 0.745] | 0.619 | 0.708 | 0.678 | **0.724** | 0.785 | **0.394** | 0.412 | 0.425 |
| CONCHv1.5 | very_near | **0.684** [0.668, 0.700] | 0.563 | 0.589 | **0.684** | **0.788** | 0.902 | **0.397** | 0.434 | 0.447 |
| ResNet-50 | far | 0.572 [0.560, 0.584] | 0.566 | **0.602** | 0.544 | 0.964 | **0.885** | 0.726 | 0.594 | **0.616**ᵃ |
| ResNet-50 | very_near | **0.575** [0.556, 0.594] | 0.525 | 0.547 | 0.552 | 0.969 | **0.933** | 0.743 | **0.632** | 0.638 |

ᵃ The lowest ResNet-50 far AURC is r₃-rank, 0.586.

- r₂-plain (S₁ − S₂) is *below* chance: AUROC 0.40–0.49. A probable cause is that top-1 and top-2 often come from the same archive slide (a near-duplicate pair with a tiny gap), and this happens more for match queries. In CONCHv1.5 `far_seed0`: 23% of match vs 17% of no-match queries, with mean S₁ − S₂ of 0.0066 for match vs 0.0100 for no-match.
- r₃ and r₃-rank give FNIR@FPIR = 1.000 by construction. r₃ takes only 5 values and many no-match queries have r₃ = 1 (all 5 neighbours agree), so no threshold lets through only 1% or 5% of no-match queries.

**RQ1 comparisons:**

| Encoder | Comparison | Result |
|---|---|---|
| CONCHv1.5 | r₂ vs r₁ | r₁ is better on every Level-1 metric, at both levels |
| CONCHv1.5 | r₃ vs r₁ | r₁ is better on every Level-1 metric, at both levels |
| ResNet-50 | r₂ vs r₁ | r₂ is better on FNIR@FPIR and AURC, at both levels |
| ResNet-50 | r₃ vs r₁ | r₃ is better on AURC at both levels and on AUROC for far |

- CONCHv1.5, r₂ − r₁ AUROC: −0.115 [−0.128, −0.102] for far (Wilcoxon p = 0.002) and −0.121 for very_near.
- ResNet-50 far: r₂ − r₁ FNIR@5% = −0.078 [−0.091, −0.067], p = 0.002; r₂ − r₁ AURC = −0.133, p = 0.002.
- **So with the encoder that has the better features, the plain closeness score r₁ wins, and the RQ1 decision rule ("best score beats the r₁ baseline") is *not* met by r₂ or r₃ for CONCHv1.5.**

**Baselines and closed-set check**

| Encoder | Level | No-refusal risk | Top-1 macro-F1 | Top-5 macro-F1 | No-match share | Hospital-only AUROC |
|---|---|---|---|---|---|---|
| CONCHv1.5 | far | 60.5% | 0.637 | 0.667 | 44.6% | 0.540 |
| CONCHv1.5 | very_near | 58.4% | 0.632 | 0.666 | 41.0% | 0.535 |
| ResNet-50 | far | 74.0% | 0.409 | 0.429 | 44.6% | 0.540 |
| ResNet-50 | very_near | 74.1% | 0.376 | 0.401 | 41.0% | 0.535 |

- Among match queries, the top-5 vote is wrong for about 28% (CONCHv1.5, `far_seed0`) and about 53% (ResNet-50).
- Lei 2026 and Alfasly 2025 report slide-level numbers, so they do not apply to this single-tile track; no comparison is made.

**Level 2: frozen thresholds (main rules)**
- **Risk-controlled with the 30% coverage start (main rule): not certifiable in any split**, for both encoders, all 6 scores, both levels and α = 5%, 10%, 20%. τ = +∞, coverage 0.
- The reason is not a code fault. At 30% calibration coverage, the observed risk is already above 20% for every score. CONCHv1.5 r₁ FNIR@FPIR 5% is 0.72, so the most confident 30% of queries still contain many no-match tiles and wrong votes.
- **Hand-set rule (30% start):**
  - passes only at α = 20%, only for CONCHv1.5 far: r₁ in 2/10 seeds, r₂ in 1, r₃ in 1;
  - test risk over those seeds is 24.7% (r₁), 27.2% (r₂) and 17.5% (r₃);
  - mean coverage is 3–6% including the refuse-everything seeds;
  - ResNet-50: nothing passes.
- **Sensitivity rule, plain n_min start (v2.1):**
  - certifies CONCHv1.5 r₁ in 6/10 far seeds at α = 20% (test risk 10.6%, coverage 7.9%) and 2/10 at α = 10% (test risk 6.6%, coverage 2.4%);
  - very_near: 4/10 at α = 20%;
  - SGR: 5/10 far and 2/10 very_near at α = 20%;
  - certified calibration coverage is 3–26% (median 12%), below the 30% start;
  - where certified, the test risk stays below α, with one very_near seed above α (as δ = 5% allows).
- **ResNet-50:** only r₂ with the n_min start certifies at α = 20% (1 seed per level).
- **These Level-2 CIs are too narrow** (reviewer I1). They hold τ fixed and do not resample calibration or the held-out diagnoses, yet those drive most of the variation here (refuse-everything in 8 of 10 seeds). For example, a Level-2 coverage difference whose CI excludes 0 has Wilcoxon p = 0.18. Use `sd_over_seeds`, the seed counts and Wilcoxon for Level 2.

## Checks
- **Tests:** 84 passed (`pytest` in the container).
- **Methodology reviewer** (one full pass on the M2 code). Everything flagged was fixed before the final runs, except where noted:
  - **B1 (blocking):** in 5 far splits, some "seen-site" queries came from a Group A hospital whose only diagnoses were held out, so it had no archive cases. Fixed: the held-out draw is repeated (attempt number recorded; 5 far and 3 very_near splits needed a redraw, for B1 or for a repeated set), plus an assertion and two tests.
  - **B2:** the splits came from uncommitted code. Fixed: everything was regenerated from clean commit `c207223`.
  - **I1:** the CIs treated seeds as independent. Fixed with a Poisson patient bootstrap shared across seeds; `sd_over_seeds` is reported, and the remaining limitation is stated above.
  - **I2:** no CIs for score differences. Added `differences.csv` and Level-2 comparisons against r₁ hand-set.
  - **I3:** CIs could not be regenerated from committed files. The bootstrap now recomputes from the per-query files.
  - **I5:** REPRODUCE sections added.
  - **Minor items fixed:**
    - assertion that no-match diagnoses are absent from the archive inside `run_split`;
    - label-invariance test;
    - whole-patient bootstrap test;
    - very_near sibling assertion at diagnosis level;
    - data config (with file hashes) recorded with the splits;
    - top-5 diagnoses, seed and level columns in the per-query files.
  - **Reported here, not changed:** I4 (ResNet-50 not certifiable), I6 (open question 4), and minor items 5, 6, 7, 11 and 12 (see Deviations and the notes above).
- **Plausibility (prompt step 9):** `plausibility.json` has 0 flags.
  - There is no AUROC near 1.
  - The scores are not identical. r₃ and r₃-rank AUROC differ slightly; for ResNet-50 very_near they are 0.547 vs 0.546.
  - No threshold reaches risk 0 at coverage above 50%.
  - **Hospital-only AUROC is 0.53–0.54**: a score built from the query hospital's share of the archive barely predicts no-match. After the B1 fix the site signal is therefore not a shortcut in Stage 1. Before the fix it would have been.
- **Provenance:** splits, both Stage 1 runs and the summary come from `c207223` with `git_dirty: false`; simulation from `a8212fd`; extraction runs as in the M1 update.

## Deviations from the methodology (and why)
1. **near is not run.** It is empty in PathoROB-TCGA (open question 2).
2. **Mahalanobis archive scores for the grid are cross-fitted in 5 folds by patient** instead of leave-one-patient-out. Refitting the 1,024-d shrinkage covariance about 800 times per split is too costly; 5-fold is the standard approximation.
3. **Group B share (15% of patients) and the held-out window (20–32% of Group A patients)** are not set by the methodology. I chose them to get a test set of about 40–50% no-match and about 300–400 Group B patients, and they are recorded in `configs/m2_splits.yaml`.
4. **Bootstrap:** a Poisson patient bootstrap (shared across seeds) instead of a stratified multinomial resample per split. This keeps replicates paired across seeds and encoders. Thresholds stay fixed; calibration and held-out sets are not resampled.
5. **Splits are not independent:**
   - in very_near, KIRC is held out in 8/10 splits and LUAD in 7/10;
   - Group B is shared between the two levels of a seed;
   - test patients overlap across seeds.

   Wilcoxon across seeds treats the seeds as exchangeable, not independent.
6. **Rounding:** largest-remainder rounding sends a 1-patient stratum to the archive and a 2-patient stratum to archive + calibration. Rare strata are therefore slightly under-represented in the seen-site test.
7. **Some kept siblings are small:** GBM has 6 archive patients in `very_near_seed3` and READ 7 in `very_near_seed6`. These very_near no-match queries face a thin sibling.

## Open questions for review
1. **The pre-registered 30% coverage start blocks certification on real data (main question).**
   - The simulation assumed a strong score (AUROC 0.95) and a low wrong-vote rate (3%). Real tile-level retrieval has AUROC 0.68–0.73 (CONCHv1.5) and 28% wrong votes among matches, so every point the bound certifies (n_min start) lies at 3–26% calibration coverage.
   - Options:
     - (a) keep the 30% start and report "not certifiable" for Stage 1, which is honest but leaves Stages 2 and 3 with nothing to measure at Level 2;
     - (b) make the plain n_min start the main rule again (it certifies CONCHv1.5 r₁ at α = 20% in 6/10 far seeds, test risk 10.6% at 7.9% coverage);
     - (c) pre-register a lower coverage start (e.g. 5%);
     - (d) add α = 30% / 50% as exploratory levels;
     - (e) change the unit of a query, e.g. aggregate a patient's tiles, or use the slide track, where votes are far more accurate.
   - Any change must be fixed *before* looking at Stage 2.
2. **near difficulty:**
   - (a) drop it for the tile track;
   - (b) redefine "organ" more broadly, e.g. organ system: GI tract = ESCA / STAD / COAD / READ / PAAD / LIHC; gynaecological = CESC / UCEC / BRCA; squamous = HNSC / LUSC / CESC;
   - (c) keep it for the slide track only.
3. **Group B size (15% of patients) and the held-out window (20–32%):** are these acceptable as pre-registered values?
4. **Stage 2 stability (reviewer I6):** the no-match share among Group B queries ranges from 13% to 39%. Some seeds have only about 40 Group B no-match patients, which makes FNIR@FPIR 1% unstable. Should split generation require a minimum number of Group B no-match patients, which would change the splits?
5. **RQ1 outcome:**
   - For CONCHv1.5 the simple r₁ beats r₂ and r₃ on every Level-1 metric, the reverse of the motivating example in concepts §17.
   - r₂'s weakness may come from near-duplicate neighbours: the 5 nearest tiles often come from one archive slide.
   - A slide-diverse variant (count each archive slide once among the top-k, related to the r₄ idea in §15) would be a natural candidate. Should I add it as a sensitivity check in M3?
6. **TCGA 4×4 confound check (prepared in `configs/m4_tcga4x4.yaml`, not run):** two of its four OOD centres (Cureline, International Genomics Consortium) are tissue brokers, which v2.2 bars from Group B. Keep PathoROB's published design for this check, or use only Greater Poland Cancer Center + Johns Hopkins?
7. **make:** still not installed on this machine; all targets were run as their exact `docker` commands.

## Files changed
- **New:**
  - `src/refusal/{splits,retrieval,stage1,simulation}.py`
  - `scripts/{make_splits,run_stage1,summarise_stage1,simulate_thresholds}.py`
  - `configs/{hospitals_tcga,diagnoses_tcga,m2_splits,m2_stage1,m4_tcga4x4}.yaml`
  - `configs/encoders/uni2_h.yaml`
  - `tests/test_retrieval_splits.py`
  - `results/{splits,m2_stage1,m2_threshold_simulation}/`
  - `results/m1_*_full`, `results/m1_check_*`, `results/m1_extract_conch_v15`
  - `reports/M2_stage1.md`
- **Changed:**
  - `src/refusal/metrics.py` (v2.2 start, −∞, FPR@TPR, macro-F1), `tests/test_metrics.py`
  - `scripts/{check_features,benchmark_encoders}.py`
  - `configs/encoders/conch_v15.yaml`, `data/MANIFEST.yaml` (CONCHv1.5 SHA-256)
  - `Makefile` (extract-full, check-full, simulate, splits, stage1)
  - `.claude/agents/methodology-reviewer.md`
  - `README.md` (release policy), `REPRODUCE.md` (M1 full data, M2)
  - `reports/M1_pathorob_subset.md` (update)
  - `docs/methodology.md` v2.2 and `prompts/next.md`, as provided
