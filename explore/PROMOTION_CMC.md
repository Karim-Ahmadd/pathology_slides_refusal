# DRAFT promotion request — cross-model consensus (CMC) — EXPLORATION, not a study result

Status: **draft for the PI and reviewer** (docs/exploration.md, Promotion step 1). Nothing here may enter the paper.
If accepted: methodology entry → pre-registration commit → one evaluation on vault seeds 400–409 (seen and unseen
sites) → M5 slide track if available.

## Frozen definition (no free parameters)
Name: **CMC** (`cmc_soft4_x_primary` in `explore/ideas/cmc.py`).

For a query patient Q, base encoder e ∈ {CONCHv1.5, ResNet-50, UNI2-h, Virchow2}:
1. **Vote unchanged:** d̂ = e's study vote (top-5 patient majority vote, §3a/§5). Errors are therefore the same as for
   e's primary score.
2. **Agreement:** for each of the four encoders m (including e), retrieve Q's top-5 archive patients with m's own
   features (the study's patient retrieval, same archive). share_m(Q) = fraction of those 5 patients whose diagnosis is
   d̂. A(Q) = mean of share_m(Q) over the four encoders.
3. **Rank average with the primary score:** CMC(Q) = ½ · [F_A(A(Q)) + F_P(P_e(Q))], where P_e is e's primary score
   (CONCHv1.5 / UNI2-h r₁; ResNet-50 / Virchow2 r₃) and F_x is the weak empirical CDF #{v ≤ x} / #{v} over the
   split's archive leave-one-patient-out values of the same quantity.
4. **Archive (threshold grid) values:** every encoder retrieves each archive patient leave-one-patient-out; d̂ is e's
   LOPO vote. Threshold: §6 risk-controlled rule on the Group A calibration set (grid = 100 quantiles of the archive
   LOPO CMC values + −∞, 10% coverage start, δ = 0.05), frozen for seen and unseen sites.
5. Label-free: only archive diagnoses, the four encoders' similarities and d̂; never the query's label.
   Ties: as `search_patients` (lowest archive column first).

Simpler fallback with almost the same evidence (if the PI prefers no primary-score component): A(Q) alone
(`cmc_soft4`).

## Sandbox evidence (seeds 300–309, 30 splits, 4 encoders × 3 levels × 2 sites)
From `explore/results/cmc/` and `explore/results/x1_overview.csv` / `x1_guarantee.csv`.

| encoder | site | ΔAURC vs primary | vs ctrl_r1r3 | seeds lower AURC vs ctrl | certified α=10%: CMC / primary / ctrl | coverage α=10%: CMC / primary |
|---|---|---|---|---|---|---|
| CONCHv1.5 | seen | −0.072 | −0.014 | 30/30 | 22 / 11 / 21 | 0.19 / 0.05 |
| CONCHv1.5 | unseen | −0.060 | −0.009 | 26/30 | 18 / 10 / 18 | 0.22 / 0.07 |
| ResNet-50 | seen | −0.144 | −0.141 | 30/30 | 19 / 0 / 0 | 0.11 / 0.00 |
| ResNet-50 | unseen | −0.151 | −0.184 | 30/30 | 14 / 0 / 0 | 0.09 / 0.00 |
| UNI2-h | seen | −0.044 | −0.007 | 25/30 | 23 / 4 / 18 | 0.21 / 0.02 |
| UNI2-h | unseen | −0.040 | −0.004 | 19/30 | 20 / 4 / 16 | 0.21 / 0.02 |
| Virchow2 | seen | −0.082 | −0.017 | 22/30 | 22 / 1 / 14 | 0.18 / 0.01 |
| Virchow2 | unseen | −0.060 | −0.011 | 22/30 | 19 / 0 / 12 | 0.18 / 0.01 |

`ctrl_r1r3` = rank average of the study r₁ and r₃ (no extra encoder), added as a reference after the SST control
showed it beats the CONCHv1.5 primary score (LOG #23, #25). **Against it, CMC's AURC gain for the three foundation
models is small (−0.004…−0.017); the large gain is ResNet-50.** Certification still rises for UNI2-h and Virchow2.

- vs tile consensus: lower AURC in 236/240 seed-cells; certified at α = 10%: 86 vs 12 (seen), 71 vs 11 (unseen).
- AUROC higher than the primary score on average (+0.04).
- Guarantee (descriptive): pooled test risk over certified runs 0.053 (seen) / 0.049 (unseen) at α = 10%,
  0.144 / 0.113 at α = 20%. Individual unseen-site runs exceed α in 15 of 86 runs at 10% (small answered sets).

## Attempts (docs/exploration.md rule 4)
CMC: 10 variants (LOG #1–#10); whole round: 25 numbered attempts / 30 scores (LOG "Count").
This variant was chosen after seeing all 10 on the sandbox, so the sandbox numbers are optimistic.

## Caveats
- Cost: every query must be encoded and searched with all four encoders (≈4× feature extraction and storage).
- It is an ensemble signal: the gain may come mostly from the foundation models agreeing; a single-encoder deployment
  cannot use it. (The single-encoder judge was tried and adds little over ctrl_r1r3; LOG.)
- The vault reuses PathoROB-TCGA patients in new splits; the independent test is M5 or another dataset.
- Alternative: LRJ-X (`PROMOTION_LRJ.md`) uses the same cross-model evidence through a learned judge; lower AURC
  (also against ctrl_r1r3: −0.010…−0.039 for the foundation models) with the same certification, but it needs a
  fitted model. Promote at most one of the two.
- Promote ctrl_r1r3 alongside? It is free and beats the CONCHv1.5 / UNI2-h / Virchow2 primary scores on the sandbox,
  but it was found post hoc; if promoted it must go to the vault like any other idea (PI decision).
