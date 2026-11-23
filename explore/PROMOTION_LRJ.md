# DRAFT promotion request — learned refusal judge with cross-model evidence (LRJ-X) — EXPLORATION, not a study result

Status: **draft for the PI and reviewer** (docs/exploration.md, Promotion step 1). Nothing here may enter the paper.
It is an **alternative to `PROMOTION_CMC.md`**, not an addition: both use the same cross-model evidence, so at most
one should be promoted. The single-encoder judge (`lrj_gb_own`) is **not** proposed: it beats the free r₁+r₃ rank
average only marginally (LOG, reference after #23).

## Frozen definition (no free parameters)
Name: **LRJ-X** (`lrj_gb_cross` in `explore/ideas/lrj.py`), computed per split and per base encoder e.

1. **Training data (archive only):** two kinds of simulated queries built from the split's archive, for all four
   encoders on the same rows:
   - every archive patient queried leave-one-patient-out against the rest of the archive; y = 1 if e's top-5 vote is
     wrong, else 0;
   - for each archive diagnosis d (in order), all archive patients of d removed from the archive and each of them
     queried against the rest (no-match by construction, y = 1); skipped if fewer than 5 archive hospitals remain.
   Never calibration, seen-test or Group B queries.
2. **Features (24):**
   - e's own: top-1..5 patient similarities, r₁, r₂, r₃, TC, r₄, CN (§5, §15b; for simulated queries computed against
     the archive they were queried against);
   - cross-model agreement with e's vote d̂: cmc_vote (share of the other 3 encoders whose vote is d̂), cmc_soft (mean
     top-5 share of d̂ over the other 3), cmc_soft_fm (same over the other foundation models), cmc_soft4 (mean over
     all 4 encoders);
   - each other encoder's r₁, r₃ and TC (with respect to its own vote).
3. **Model:** scikit-learn 1.5.2 `HistGradientBoostingClassifier(max_depth=3, max_iter=200, learning_rate=0.05,
   random_state=0)`, other parameters default (no early stopping at these sample sizes: < 10,000 rows).
4. **Score:** LRJ-X(Q) = 1 − P(wrong | features of Q), model fitted on all training rows.
5. **Archive (threshold grid) values:** out-of-fold predictions for the archive LOPO rows from 5-fold `GroupKFold`
   (groups = patient). Threshold: §6 risk-controlled rule on the Group A calibration set (100-quantile grid + −∞,
   10% coverage start, δ = 0.05), frozen for seen and unseen sites.
6. e's vote d̂ is unchanged. The query's label is never read (`explore/tests/test_explore.py` permutes query labels
   and checks identical scores).

## Sandbox evidence (seeds 300–309; `explore/results/lrj/`, `explore/results/x1_overview.csv`, `x1_guarantee.csv`)
| encoder | site | ΔAURC vs primary | vs ctrl_r1r3 | seeds lower AURC vs ctrl | certified α=10%: LRJ-X / primary / ctrl | coverage α=10%: LRJ-X / primary |
|---|---|---|---|---|---|---|
| CONCHv1.5 | seen | −0.087 | −0.029 | 30/30 | 21 / 11 / 21 | 0.21 / 0.05 |
| CONCHv1.5 | unseen | −0.078 | −0.027 | 30/30 | 18 / 10 / 18 | 0.22 / 0.07 |
| ResNet-50 | seen | −0.189 | −0.186 | 30/30 | 21 / 0 / 0 | 0.15 / 0.00 |
| ResNet-50 | unseen | −0.206 | −0.238 | 30/30 | 17 / 0 / 0 | 0.13 / 0.00 |
| UNI2-h | seen | −0.051 | −0.014 | 27/30 | 23 / 4 / 18 | 0.22 / 0.02 |
| UNI2-h | unseen | −0.046 | −0.010 | 20/30 | 19 / 4 / 16 | 0.24 / 0.02 |
| Virchow2 | seen | −0.104 | −0.039 | 30/30 | 20 / 1 / 14 | 0.21 / 0.01 |
| Virchow2 | unseen | −0.073 | −0.024 | 29/30 | 15 / 0 / 12 | 0.22 / 0.01 |

- vs tile consensus: lower AURC in 239/240 seed-cells; certified at 10%: 85 vs 12 (seen), 69 vs 11 (unseen).
- AUROC vs primary: +0.03 to +0.11 per encoder and site.
- Guarantee (descriptive): pooled test risk over certified runs 0.059 (seen) / 0.060 (unseen) at α = 10%,
  0.146 / 0.110 at α = 20%; 16 of 85 single unseen-site runs exceed α = 10% (small answered sets).

## Attempts
LRJ: 6 variants (LOG #11–#16); whole round: 25 numbered attempts / 30 scores (LOG "Count"). Chosen after seeing all.

## Caveats
- Cost: needs all four encoders' features and retrievals per query (as CMC), plus per-split model fitting (~1–2 s).
- Against the free r₁+r₃ rank average, the gain for the foundation models is moderate (ΔAURC −0.010…−0.039); the large
  gain is for ResNet-50, which borrows the foundation models' retrievals.
- The simulation hides one diagnosis at a time; real no-match sets hide several (§7).
- The vault reuses PathoROB-TCGA patients; the independent test is M5.
