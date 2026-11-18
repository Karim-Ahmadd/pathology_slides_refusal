# M4b: Stage 3 (repairs) at patient level, ResNet-50 and CONCHv1.5 (methodology v2.5 §9)

**Date:** 2026-11-15

**Machine:** laptop. Reinhard re-encoding on the RTX 3050 Ti (fp16); everything else on CPU. Image `pathorefusal:0.3.0`.

**Status: done.** I did not start M3 or M7. The optional combined run (best label-free repair + recalibration, §9) was not run, because no label-free repair worked (see below).

**Main findings:**
- **RQ3: no repair works in any cell** (`figures/out/stage3_rq3_decision.md`). No repair closes ≥ 50% of a Stage 2 gap with ≤ 2 points of closed-set loss, for either encoder.
- **Centring and ComBat (embedding level) make things worse:**
  - They lower the AUROC of CONCHv1.5 r₁ and r₃ and of ResNet-50 r₃ at far and near. ResNet-50 near r₁, where Stage 2 declared no degradation, is the exception: 0.626 → 0.628 with centring and 0.645 with ComBat.
  - They cost 5.6–9.4 points of closed-set top-5 accuracy for CONCHv1.5 and 1.9–5.7 points for ResNet-50 (`stage3_closed_set.md`).
  - The one cell where they close the AUROC gap (CONCHv1.5 far r₂: 82% and 96%) fails on that closed-set loss.
  - My first explanation was that a hospital's mean embedding carries its case mix as well as its site signature. **The oracle check in the addendum does not settle it:** diagnosis-balanced centring loses as much, but it moves μ_B only a little (median 10–13% of the centring shift; identical in 35% of hospital-splits), so it is a weak test.
- **Reinhard (image level, CONCHv1.5) costs nothing in closed-set accuracy but does not help refusal:**
  - Closed-set top-5 accuracy change −0.0 to +0.3 points.
  - Small but consistent AUROC decreases for r₁ and r₃ (5 of 6 cells; near r₃ +0.001). The CI excludes 0 in 4 of 9 cells, all of them decreases: far r₁ −0.011, far r₃ −0.014, very_near r₁ −0.016, very_near r₃ −0.012.
  - It moves the features (mean cosine 0.977 to the originals), but the shift is not the one that hurts retrieval.
- **Z-norm** does not close the standardised-risk gap.
  - Example: CONCHv1.5 near r₁, α = 20%: seen 12.7%, no repair 21.2%, Z-norm 20.3% (gap closed 0.10 [−0.25, 0.39]).
  - It raises the risk at far and very_near.
  - Pooled over hospitals it also lowers AUROC at far (CONCHv1.5 r₁ 0.805 → 0.714).
- **Local recalibration rarely certifies a threshold, so it mostly refuses everything:**
  - Only 39% of Group B hospitals (72% of Group B patients) are eligible (≥ 60 patients in the split).
  - It costs 57 labelled patients per split on average.
  - CONCHv1.5 found a τ̂_B in 8 of 57 hospital × split cases at α = 20% and 0 of 57 at α = 10%. ResNet-50 found none.
  - Where it certifies, coverage drops sharply (e.g. CONCHv1.5 near, α = 20%: standardised coverage 27.3% → 3.4%).
  - Most cells have fewer than 3 seeds with values on all sides, so they get no verdict.
- **Barretos Cancer Hospital, CONCHv1.5 r₁, α = 20%, risk among answered:**
  - No repair: 77.5% (20.7% answered).
  - Centring: 88.2% (6.9% answered); ComBat 80.0%; Reinhard 75.5%; Z-norm 79.4% (26.6% answered).
  - So no repair fixes it. This fits the M4a reading that Barretos is mostly case mix, not stain.

**Commits in this round:**

| Commit | Content |
|---|---|
| `d4e3691` | Docs: methodology v2.5, M4b instructions (as provided) |
| `d9e5c4e`, `2e70fae`, `baa15b2` | Part A: M4a follow-ups (code, results / figures / addendum, H6 margin table) |
| `6723a5c` | Stage 3 repairs code, Reinhard re-encoding script |
| `de1b223` | RQ3 analysis, Stage 3 tables and figures |
| `da116f9` | Reviewer fixes to the RQ3 rules, **before the Stage 3 results were read** (see "Disclosure") |
| `3bdc791`, `d52cb82` | Reinhard identity control; figure fix (display only) |
| `8cc53c1` | Stage 3 results |
| this commit | `figures/out/`, this report, REPRODUCE.md |

**Provenance** (all from clean clones; all 16 `run.json` files show `git_dirty: false`):
- Reinhard re-encoding: `6723a5c`.
- ResNet-50 Stage 3: `de1b223`. `run_stage3_patient.py` changed afterwards only in its docstring (`da116f9`).
- CONCHv1.5 Stage 3 and RQ3: `da116f9`.
- Identity control: `3bdc791`.

## What was done
1. **Repairs** (`src/refusal/repairs.py`, `scripts/run_stage3_patient.py`, `configs/m4b_stage3.yaml`). Each is switched on alone, on Group B queries only, against the same archive with the frozen Stage 1 thresholds:
   - **Centring:** x − μ_B + μ_A per tile embedding, with μ_B from the hospital's unlabelled Group B tiles in the split and μ_A from the split's archive tiles; then L2-normalised and patient similarities recomputed (§3b).
   - **ComBat:** neuroCombat 0.2.12, reference batch = archive, one batch per Group B hospital, parametric EB, no covariates.
   - **Reinhard (CONCHv1.5 only):** lαβ statistics over tissue pixels (luminance < 220), each hospital's tiles mapped to the archive target, re-encoded (101,340 tiles, 84 min, 20 tiles/s; `features/conch_v15_reinhard/`, resumable, fingerprinted).
   - **Z-norm:** on the primary score (CONCHv1.5 r₁, ResNet-50 r₃); m_B and σ_B from the hospital's unlabelled query scores, m_A and σ_A from the Group A calibration queries.
   - **Local recalibration:** 30 labelled patients per hospital with ≥ 60 patients; the §6 risk-controlled rule (same grid, 10% start, δ); the rest of the hospital's patients are its test queries. Sensitivity checks: 50 patients (hospitals ≥ 100), and one pooled τ̂_B over the eligible hospitals. α = 10% and 20%.
2. **Metrics** (`scripts/rq3_stage3.py`). On the same Group B queries, repaired vs no repair vs seen, all three averaged over the same seeds:
   - AUROC;
   - risk, coverage, FPIR and wrong-vote rate at the frozen thresholds, plus standardised risk and coverage (unseen reweighted to the seen no-match share);
   - closed-set top-5 accuracy and true-label macro-F1.
   - 95% CIs come from the joint patient bootstrap shared with RQ2 (seed 2026, 1,000 replicates); Wilcoxon over seeds.
3. **RQ3 decision (§13)**, only where Stage 2 declared degradation (v2.5 rule):
   - The gap must exist in the metric (no repair worse than seen) and needs ≥ 3 seeds with values on all sides.
   - Embedding and image repairs are judged on AUROC; Z-norm and recalibration on standardised risk at the risk-controlled threshold, with the coverage change reported next to it.
   - "Works" = gap closed ≥ 0.5 and closed-set loss ≤ 2 points on both closed-set measures.
4. **Tables and figures** (scripts in `figures/`):
   - Tables: `stage3_rq3_decision`, `stage3_primary`, `stage3_closed_set`, `stage3_recalibration`, `stage3_hospitals`.
   - Figures: `stage3_gap_closed`, `stage3_risk_coverage` (prevalence-standardised), `stage3_closed_set`.
   - `paper_numbers.json` gained `stage3.*` keys.

## Commands run
```
make reinhard-encode            # GPU, from a clean clone of 6723a5c
python scripts/reinhard_identity_check.py --config configs/m4b_stage3.yaml   # GPU, 3bdc791
make stage3-patient             # ResNet-50 at de1b223; CONCHv1.5 + rq3 at da116f9 (clean clones)
make figures
```
(`make` is not installed on the laptop; the exact `docker run` commands from the Makefile were used.)

## Key numbers

**RQ3 verdicts** (`stage3_rq3_decision.md`; one row per encoder × level × score × α):

| Encoder | Repair | Does not work | No degradation declared | No gap in metric | Not computable (< 3 seeds) | Works |
|---|---|---|---|---|---|---|
| CONCHv1.5 | centring | 7 | 2 | 0 | 0 | 0 |
| CONCHv1.5 | ComBat | 7 | 2 | 0 | 0 | 0 |
| CONCHv1.5 | Reinhard | 7 | 2 | 0 | 0 | 0 |
| CONCHv1.5 | Z-norm | 3 | 2 | 1 | 0 | 0 |
| CONCHv1.5 | recalibration (30 / 50 / pooled) | 0 | 2 each | 0 / 2 / 0 | 4 / 2 / 4 | 0 |
| ResNet-50 | centring | 7 | 2 | 0 | 0 | 0 |
| ResNet-50 | ComBat | 7 | 2 | 0 | 0 | 0 |
| ResNet-50 | Z-norm | 1 | 0 | 0 | 5 | 0 |
| ResNet-50 | recalibration (30 / 50 / pooled) | 0 | 0 | 0 | 6 each | 0 |

**AUROC, primary scores** (seen → no repair → repaired; `stage3_rq3_decision.md`):

| Encoder, level | Centring | ComBat | Reinhard |
|---|---|---|---|
| CONCHv1.5 r₁, near | 0.809 → 0.761 → 0.733 | 0.727 | 0.752 |
| CONCHv1.5 r₁, very_near | 0.711 → 0.653 → 0.653 | 0.653 | 0.637 |
| ResNet-50 r₃, near | 0.655 → 0.576 → 0.536 | 0.534 | – |

**Closed-set top-5 accuracy change** (points [95% CI], `stage3_closed_set.md`):
- CONCHv1.5:
  - Centring: −5.6 [−7.3, −3.9] (far) to −9.0 [−10.8, −7.3] (very_near).
  - ComBat: −6.5 to −9.4.
  - Reinhard: −0.0 to +0.3.
- ResNet-50:
  - Centring: −1.9 to −4.5.
  - ComBat: −3.1 to −5.7.

**Primary score at the frozen risk-controlled threshold, α = 20%, CONCHv1.5 r₁, near** (`stage3_primary.md`). Standardised risk and coverage (%) are seen → no repair → repaired:

| Repair | Std. risk % | Std. coverage % |
|---|---|---|
| Centring | 12.7 → 21.2 → 12.0 | 26.1 → 25.1 → 16.1 |
| ComBat | 12.7 → 21.2 → 8.6 | 26.1 → 25.1 → 12.9 |
| Reinhard | 12.7 → 21.2 → 18.9 | 26.1 → 25.1 → 22.5 |
| Z-norm | 12.7 → 21.2 → 20.3 | 26.1 → 25.1 → 22.9 |

At the threshold, centring and ComBat lower the standardised risk at near, but only by answering about half as much. Their verdict uses AUROC, which they worsen. This is the coverage-vs-risk question below.

**Cost of local recalibration** (`stage3_recalibration.md`):

| | 30 cases | 50 cases | Pooled τ̂_B (30) |
|---|---|---|---|
| Eligible hospitals per split | 1.9 [1, 3] | 1.4 [1, 2] | 1.9 [1, 3] |
| Group B hospitals eligible | 39% | 29% | 39% |
| Group B patients covered | 72% | 61% | 72% |
| Labelled patients per split | 57.0 | 70.0 | 57.0 |
| τ̂_B certified, CONCHv1.5, α = 10% / 20% | 0/57, 8/57 | 2/42, 10/42 | 0/30, 5/30 (per split) |
| τ̂_B certified, ResNet-50 | 0 | 0 | 0 |

**Reinhard:**
- **Identity control** (`results/m4b_stage3/reinhard/identity_check/identity_check.json`, 200 tiles), mean cosine to the original features:
  - Identity mapping: 0.9999997 (minimum 0.999996).
  - Real mapping: 0.977 (minimum 0.913).
  - Re-extraction vs the stored Reinhard features: 1.000.
- **Target vs per-split archives:** across seeds and levels, the per-seed target differs from the per-split archive target by at most 0.030 in mean l and 0.019 in SD l. Group B hospital means of l span −0.693 to −0.449 (`reinhard/stats.csv`).

## Checks
- **Tests:** 145 passed in `pathorefusal:0.3.0`. New tests:
  - centring = ComBat with the scale fixed to 1 and no shrinkage;
  - ComBat leaves the archive batch unchanged;
  - query similarity = rows of the full matrix;
  - Z-norm hand example;
  - lαβ round trip;
  - Reinhard hits the target statistics and keeps the background;
  - rescoring unrepaired tiles = Stage 2;
  - label-free repairs give identical scores when Group B labels are permuted;
  - recalibration patients excluded and eligibility;
  - gap-closed direction;
  - RQ3 verdict cases;
  - weighted metrics and pooled RQ1.
- **Asserted in every one of the 60 split runs:**
  - archive embeddings SHA-256 unchanged before and after every repair (`checks/*.json`: `archive_unchanged` true everywhere);
  - thresholds equal to the committed Stage 1 thresholds;
  - no-repair Group B table equal to the committed Stage 2 per-query file;
  - recalibration patients disjoint from test queries.
- **No Group B label in a label-free repair:** true by construction (inputs are features, hospital names and scores) and unit-tested. It is not checked at run time.
- **Figures:** `make figures` is byte-identical on rerun; all sidecars `code_dirty: false`.
- **Methodology reviewer** (code, before results). Items 1–9, 11, 12, 14, 17, 18 and 21 PASS. Item 22 FAILED on uncommitted outputs; fixed in this commit.
  - **Blocking items fixed in `da116f9`:**
    - B1: gap closed had no direction check;
    - B2: unpaired seed means;
    - pooled-τ̂_B certified count;
    - Makefile;
    - docstring and REPRODUCE wording.
  - **Completed in the final commit:** B5, commit hygiene (`stage2_h6_margin.*` and every `stage3_*` output regenerated from the committed results).
  - **Follow-up review of the results:** every report and REPRODUCE number checked against the generated tables; RQ3 and figures reproduced from a fresh clone. Its four wording corrections are applied here.
  - **Blocking items left to you:**
    - B3: disclosure, below;
    - B4: the Reinhard target deviation, open question 4.
  - **Suggestions implemented:** the Reinhard identity control; the coverage change shown next to Z-norm and recalibration verdicts.

## Disclosure (reviewer B3)
- **What ran before the RQ3 decision code was committed (`de1b223`):** a smoke test of the pipeline on 2 splits (ResNet-50, near seeds 0 and 1) and 20 bootstrap replicates, plus a 1-split CONCHv1.5 trial (near seed 1). I saw:
  - ResNet-50 near centring and ComBat AUROC and closed-set numbers (closed-set loss 4.7 and 7.2 points);
  - CONCHv1.5 near seed-1 AUROC and retrieval accuracy for centring, ComBat and Z-norm;
  - the recalibration certification on that split.
- **Code changed afterwards:**
  - The RQ3 rules were changed only in `da116f9`, following the reviewer's B1 / B2. That was before any full Stage 3 result existed, and on the reviewer's input, not on those numbers.
  - No repair setting (statistics, ComBat options, recalibration sizes, α, rule) changed after the trial runs.
- **The full ResNet-50 run** started before `da116f9` was committed and finished after it. I watched only its progress lines and did not open its outputs until all runs and the RQ3 analysis were complete.
- **Clean-up:** the temporary outputs were deleted, and every `figures/out/stage3_*` file was regenerated from the committed results.

## Plausibility
- **Rescoring control:** recomputing Group B with unrepaired tiles reproduces Stage 2 exactly (asserted), so repair effects are not pipeline artefacts.
- **Repairs that subtract a per-hospital statistic lose closed-set accuracy, while Reinhard does not.**
  - My first reading, that Group B hospital means carry case mix, is **neither supported nor refuted**: the oracle check loses as much, but it barely changes μ_B (see the addendum's norm diagnostic).
- **Z-norm and AUROC:** per-hospital Z-norm is monotone within each hospital, but it changes the pooled Group B AUROC, sometimes by a lot (`stage3_primary.md`).
  - CONCHv1.5 r₁: far 0.805 → 0.714; near 0.761 → 0.762; very_near 0.653 → 0.651.
  - ResNet-50 r₃: far 0.599 → 0.554.
  - Mapping every hospital to the same mean and SD discards between-hospital differences that were informative. A plausible mechanism, not tested: at far, a hospital whose queries are mostly no-match has its scores pulled up.
  - It is not judged on AUROC (§9), but this explains why Z-norm raises the risk at far.
- **Recalibration certification:** with 30 cases, α = 10% needs ≥ 29 of 30 answered with zero errors, and α = 20% needs ≥ 14 answered with zero errors (more with one error). That few certify is expected (§9 note). The "not computable" cells reflect this, not a bug.
- **ResNet-50:** its frozen risk-controlled thresholds certify in 0–3 seeds, so its Z-norm and recalibration cells are almost all "not computable".

## Deviations from the methodology (and why)
1. **Reinhard target:** one target per seed, from the archive patients common to all three levels of the seed (4,170–5,670 tiles), instead of one per split.
   - Why: Group B is shared by the levels of a seed, so its ~10k tiles are re-encoded once per seed (85 min) instead of three times (≈ 4 h).
   - Size: the target differs from the per-split archive targets by ≤ 0.030 (mean l) and ≤ 0.019 (SD l).
   - It never uses calibration or test patients. Its diagnosis mix differs from each split's archive (open question 4).
2. **neuroCombat 0.2.12 on numpy 2.1:** its reference-batch path calls `np.int`, removed in numpy ≥ 1.24.
   - `refusal.repairs._np_int_shim` sets `np.int = int` (process-wide) when it is missing.
   - The package version is recorded in `checks/*.json`.
3. **Recalibration:** the risk-controlled rule only (the hand-set rule is not recalibrated). The pooled-τ̂_B variant pools and tests only the eligible hospitals (open question 3).
4. **Z-norm:** σ uses ddof = 0. A hospital with σ_B = 0 is left unchanged (did not occur for r₁; possible for the discrete r₃).
5. **No optional combined run,** since no label-free repair worked.
6. **Gap-closed CIs** are percentiles over the bootstrap replicates in which a gap exists, so they are conditional and can be very wide where the gap is small. Verdicts use point estimates.
7. **RQ3 rule details fixed by me before reading results** (`da116f9`; open question 1):
   - gap direction;
   - paired seeds;
   - ≥ 3 seeds per verdict;
   - risk-only verdict for Z-norm and recalibration, with coverage reported next to it;
   - a verdict per α.

## Open questions for review
1. **RQ3 for Z-norm and recalibration:**
   - Should "gap closed in risk/coverage terms" also require no coverage loss (or a coverage gap closed ≥ 50%)?
   - Is a verdict at either α enough?
   - Should an uncertified τ̂_B count as "does not work" (coverage 0) instead of "not computable"?
   - With the current data the answer does not change any verdict to "works", but it changes how recalibration is described.
2. **Case mix in embedding repairs** (checked by the v2.6 oracle; a weak test, not settled, see the addendum):
   - Centring and ComBat with per-hospital statistics remove part of the hospital's diagnosis mix along with its site signature.
   - Should a sensitivity version estimate μ_B on a diagnosis-balanced subsample? That needs Group B labels, which §9 forbids for label-free repairs, so it would be an oracle analysis.
   - Or is the negative result reported as is?
3. **Pooled τ̂_B scope:** pool 30 patients from every Group B hospital, including those with < 60 patients, and test them all? Or only eligible hospitals, as implemented?
4. **Reinhard target:** accept the per-seed common-archive target (deviation 1), or rerun with per-split targets (about 4 h GPU)? Given Reinhard's neutral effect and the small target difference, I expect no change.
5. **Z-norm reference:** m_A and σ_A come from Group A calibration queries, whose no-match share is higher than Group B's, so Z-norm partly corrects case mix. Keep it as in §9 with this caveat, or add a version with prevalence-reweighted calibration statistics?
6. **Hospital-cluster bootstrap:** carried over from the M4a addendum. It removes every CONCHv1.5 RQ2 degradation, so the "gaps" that Stage 3 tries to close for CONCHv1.5 are themselves not robust to which hospitals are unseen. Should this be the primary CI for cross-site claims?

## Files changed
- **New:**
  - `src/refusal/repairs.py`
  - `scripts/{run_stage3_patient,rq3_stage3,reinhard_encode,reinhard_identity_check,rq2_posthoc}.py`
  - `configs/{m4b_stage3,m4a_posthoc}.yaml`
  - `figures/{tables_stage3,fig_stage3,table_rq2_sensitivity}.py`
  - `tests/{test_repairs,test_stage3_decisions}.py`
  - `results/m4b_stage3/` (19 MB), `results/m4a_stage2/rq2_posthoc/`
  - this report
- **Changed:**
  - `src/refusal/{stage1,metrics}.py`
  - `figures/{figlib,fig_stage2,tables_stage1,tables_stage2,table_rq1,paper_numbers,make_all}.py`
  - `tests/{test_metrics,test_stage2_decisions,test_figures}.py`
  - `Makefile` (`stage2-posthoc`, `reinhard-encode`, `stage3-patient`)
  - `REPRODUCE.md`
  - `reports/M4a_stage2_patient.md` (addendum)
- **Unchanged:** `data/MANIFEST.yaml` (no new external files; Reinhard uses the M1 tiles and pinned weights).

## M4b addendum (v2.6 decisions; oracle check)
- **Provenance:**
  - Oracle per-query files: commit `7911150`.
  - Oracle analysis: `9e04eb0`. Both from clean clones (`git_dirty: false`).
- **Inputs:** `results/m4b_stage3_oracle/`, and plain centring from `results/m4b_stage3/rq3/repair_metrics.csv`.
- **Outputs:** `figures/out/oracle_centring.md` (table) and `oracle_centring_closed.png` (figure).

**Oracle diagnosis-balanced centring — uses Group B labels, NOT a deployable repair (supplement only, §9 v2.6).**
- **Method:** μ_B = mean of the hospital's per-diagnosis mean tile embeddings; otherwise identical to plain centring (μ_A = archive tile mean, L2-normalised, frozen thresholds).
- **Result: the oracle loses as much closed-set accuracy as plain centring.** Top-5 accuracy change, points [95% CI]:

| | Plain centring | Oracle |
|---|---|---|
| CONCHv1.5, far | −5.6 [−7.3, −3.9] | −5.4 [−6.9, −3.8] |
| CONCHv1.5, near | −6.6 | −6.8 |
| CONCHv1.5, very_near | −9.0 | −9.5 |
| ResNet-50, far | −1.9 | −2.3 |
| ResNet-50, near | −4.2 | −3.6 |
| ResNet-50, very_near | −4.5 | −4.3 |

- **AUROC:** within 0.02 of plain centring in every cell (e.g. CONCHv1.5 near r₁: none 0.761, centring 0.733, oracle 0.729).
- **Norm diagnostic (v2.7 follow-up; `figures/out/oracle_norm_diagnostic.md`, `results/m4b_stage3_oracle/norm_diagnostic.csv`, run at `96f4a30` from a clean clone):** ratio ‖μ_B,oracle − μ_B,plain‖ / ‖μ_B,plain − μ_A‖ per Group B hospital and split (147 hospital-splits per encoder).
  - **The two μ_B are close.** Median ratio 0.13 (IQR 0.00–0.26, max 0.59) for CONCHv1.5 and 0.10 (0.00–0.17, max 0.38) for ResNet-50, about the same at every level. The oracle moves μ_B by a median 0.033 (CONCHv1.5) and 0.013 (ResNet-50), against a plain centring shift of 0.22 and 0.10.
  - **In 35% of hospital-splits the oracle *is* plain centring** (ratio 0). Those hospitals have the same number of tiles for every diagnosis in PathoROB-TCGA, e.g. Alberta Health Services and University Health Network (300 tiles each), so the mean of per-diagnosis means equals the tile mean.
  - So the oracle changes centring only a little, and the "same loss" result is partly true by construction.
- **Conclusion (softened after the norm diagnostic):** the oracle check is a **weak test** of the case-mix explanation, and it does not refute it.
  - What it shows: rebalancing the *proportions* of diagnoses within a hospital does not change the result, but in this dataset that rebalancing barely moves μ_B.
  - What it cannot test: which diagnoses a hospital has at all. A hospital with two diagnoses still has a μ_B that sits near those two diagnoses, while μ_A covers all of them. Subtracting μ_B and adding μ_A then moves that hospital's tiles towards the other diagnoses, whichever proportions are used.
  - The case-mix explanation in the summary and in Plausibility is therefore "not tested well", not "argued against".
- **Other explanations, not tested:**
  - In these embeddings the site signature may not be a common mean shift.
  - The shift needed per diagnosis may differ, so one vector per hospital fits none of them.
  - With μ_A taken over the archive's own diagnosis mix, the target point is itself mix-dependent; the oracle balances only μ_B, as §9 v2.6 specifies.

**Wording under the v2.6 decisions:**
- **Uncertified τ̂_B:** where the recalibration rule finds no τ̂_B, local recalibration refuses everything at that hospital (coverage 0).
  - In the RQ3 table such seeds drop out, so most recalibration cells are "not computable".
  - For CONCHv1.5 at α = 20% this happened in 49 of 57 hospital × split cases (30 cases) and 32 of 42 (50 cases).
  - Coverage is always given next to the risk: e.g. near, α = 20%, standardised coverage 27.3% → 3.4% for 30 cases (`stage3_primary.md`).
- **Z-norm caveat (§9 kept):** m_A and σ_A come from the Group A calibration queries, whose no-match share is higher than Group B's. Z-norm therefore also shifts Group B scores towards a different case mix, not only across sites.
- **Hospital-cluster bootstrap:** primary for every cross-site claim from v2.6 on. The M4a/M4b decisions keep the pre-registered patient bootstrap; the cluster version is in `stage2_main_rq2_sensitivity.md`.
- **Pooled τ̂_B and Reinhard target:** kept as implemented (eligible hospitals only; per-seed target).

- **CIs:** the patient bootstrap, as in M4b, so the oracle pairs replicate by replicate with the plain-centring numbers. v2.6 makes the hospital-cluster bootstrap primary for new cross-site claims; this supplementary comparison does not use it (open question 2 below).
- **Decisions (v2.7 instructions):** the norm diagnostic is added (above); the oracle comparison keeps the patient bootstrap; no diagnosis-balanced μ_A is computed.

**Open questions (addendum):** none left from the oracle check. The case-mix explanation stays open: the only stronger oracle would condition on the diagnoses present, i.e. compare each hospital only with the archive restricted to its own diagnoses, and that was ruled out together with a balanced μ_A.

## M4b addendum 2 (v2.7): Reinhard for ResNet-50
- **Why:** v2.7 applies Reinhard to all four encoders (the M4b run was CONCHv1.5 only). ResNet-50's other Stage 3 results are unchanged; only its Reinhard rows are new.
- **Provenance:** code `cc18039`, clean clone; results `93d599a`. `results/m4b_stage3/reinhard/resnet50/`, `reinhard/encode_resnet50/`, `reinhard/identity_check_resnet50/`, `checks/resnet50_only_reinhard.json`.
  - The RQ3 rows were recomputed in the M3 aggregate run (`6721c54`); every earlier row of `rq3/*.csv` is unchanged.
- **Method:** the same per-seed archive targets and Group B source statistics as CONCHv1.5. The recomputed `stats.csv` was asserted equal to the committed one.
- **Identity control:** cosine 1.000 (identity mapping vs original). Reinhard vs original 0.993 on average.
- **Result** (primary score r₃; `stage3_primary.md`, `stage3_closed_set.md`):
  - AUROC change vs no repair: −0.002 / −0.010 / −0.005 (far / near / very_near). Every patient-bootstrap CI includes 0.
  - Top-5 accuracy change: +2.5 / +1.1 / +1.0 points.
  - RQ3 verdict: "does not work" wherever Stage 2 declared degradation. Gap closed at most 10.4% (near r₂); all others ≤ 5.4% or negative.
  - As for CONCHv1.5, Reinhard costs no closed-set accuracy and does not help refusal.
