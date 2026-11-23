# DRAFT promotion request — layer consensus with r₁ and r₃ (`c_r1r3_lcs`) — EXPLORATION, not a study result

Status: **draft for the PI and reviewer** (docs/exploration.md, Promotion step 1). Nothing here may enter the paper.

- **Role:** a candidate for the **primary single-encoder** slot of §15c (v2.13), next to or in place of `ctrl_r1r3`.
- **If accepted:** methodology entry → pre-registration commit → one evaluation on vault seeds 400–409 (seen and
  unseen sites, together with the rest of the promoted set) → M5 slide track if available.

## Frozen definition (no free parameters)
**Name:** `c_r1r3_lcs` (`explore/ideas/lcs_encode.py`, `explore/ideas/lcs.py`, `explore/ideas/single.py`).
It uses **one encoder** e: the same frozen model, in the same forward pass that gives its study embedding.

**Inputs for a query patient Q:**
- d̂ = e's study vote (top-5 patient majority vote, §3a/§5), unchanged, so errors are the same as for e's primary
  score;
- r₁ and r₃ = e's study scores (§5).

**Step 1 — layer embeddings per tile, three per encoder:**
- **ViT encoders:** the outputs of three transformer blocks (0-based indices below) are passed through the ViT's
  final LayerNorm. Embedding = concat(CLS token, mean of the patch tokens); register tokens are skipped.

  | encoder | blocks (0-based) | of | dimension |
  |---|---|---|---|
  | CONCHv1.5 trunk | 7, 11, 17 | 24 | 2048 |
  | UNI2-h | 7, 11, 17 | 24 | 3072 |
  | Virchow2 | 10, 15, 23 | 32 | 2560 |

- **ResNet-50** (study embedding = pooled layer3): global-average-pooled layer1, layer2 and layer4 (256 / 512 /
  2048).
- Depths of about 1/3, 1/2 and 3/4 were fixed before any result and not tuned.

**Step 2 — per-layer retrieval:** for each layer L, the study patient retrieval with L's L2-normalised tile
embeddings:
- §3b patient similarity, the median over Q's tiles of the best cosine to any tile of the archive patient;
- the top-5 archive patients, ties to the lowest archive column, as `search_patients`;
- share_L(Q) = the fraction of those 5 patients with diagnosis d̂.

**Step 3 — layer agreement:** lcs_soft(Q) = [share_1 + share_2 + share_3 + r₃(Q)] / 4, where r₃ is the final-layer
share of d̂.

**Step 4 — score:** c_r1r3_lcs(Q) = ⅓ · [F₁(r₁) + F₃(r₃) + F_L(lcs_soft)]. Each F is the weak empirical CDF
#{v ≤ x} / #{v} over the split's archive leave-one-patient-out values of the same quantity.

**Step 5 — archive values and threshold:**
- Every archive patient is retrieved leave-one-patient-out in every layer, which gives the threshold grid.
- Threshold: the §6 risk-controlled rule on the Group A calibration set (grid = 100 quantiles of the archive LOPO
  values + −∞, 10% coverage start, δ = 0.05), frozen for seen and unseen sites.

**Label-free:** only archive diagnoses, e's similarities (four layers) and d̂; never the query's label.

**Checks:**
- The layer pass re-makes the study embedding (cosine ≥ 0.9999996 on all 60,690 tiles, for every encoder).
- The layer retrieval code, given the study features, reproduces the study vote and r₃ exactly
  (`explore/tests/test_explore.py`).

**No-GPU fallback with the same form:** `c_r1r3_tsc` (#36). It is ⅓[F(r₁) + F(r₃) + F(tsc_soft)], where tsc_soft is
the mean top-5 share of d̂ over 20 random tile halves: 10 splits per patient, numpy generator seeded with (2027,
patient code), one tile dropped when the count is odd (`explore/ideas/consensus.py`). It is slightly weaker (see
the table below).

## Sandbox evidence (seeds 300–309, 30 splits)
From `explore/results/single/vs_{primary,ctrl_r1r3,cmc}.csv`, `explore/results/x2_table.csv` and
`x2_guarantee.csv`. Mean over 3 levels × 10 seeds per row.

**Columns:**
- **ΔAURC vs primary / vs ctrl_r1r3 / vs CMC:** with the number of seeds (of 30) with lower AURC in brackets.
- **certified α=10%:** this score / primary / ctrl_r1r3 / CMC.

| encoder | site | ΔAURC vs primary | ΔAURC vs ctrl_r1r3 | ΔAURC vs CMC | certified α=10% | coverage α=10% (this / ctrl) |
|---|---|---|---|---|---|---|
| CONCHv1.5 | seen | −0.080 (30/30) | −0.022 (30/30) | −0.008 (24/30) | 24 / 11 / 21 / 22 | 0.24 / 0.17 |
| CONCHv1.5 | unseen | −0.058 (30/30) | −0.007 (22/30) | +0.003 (14/30) | 21 / 10 / 18 / 18 | 0.23 / 0.20 |
| ResNet-50 | seen | −0.071 (30/30) | −0.068 (30/30) | +0.073 (0/30) | 0 / 0 / 0 / 19 | 0.00 / 0.00 |
| ResNet-50 | unseen | −0.030 (27/30) | −0.062 (30/30) | +0.121 (0/30) | 0 / 0 / 0 / 14 | 0.00 / 0.00 |
| UNI2-h | seen | −0.050 (30/30) | −0.013 (28/30) | −0.006 (23/30) | 23 / 4 / 18 / 23 | 0.23 / 0.16 |
| UNI2-h | unseen | −0.043 (29/30) | −0.007 (21/30) | −0.003 (18/30) | 21 / 4 / 16 / 20 | 0.23 / 0.18 |
| Virchow2 | seen | −0.088 (30/30) | −0.023 (30/30) | −0.006 (20/30) | 20 / 1 / 14 / 22 | 0.17 / 0.08 |
| Virchow2 | unseen | −0.055 (30/30) | −0.006 (22/30) | +0.005 (10/30) | 17 / 0 / 12 / 19 | 0.17 / 0.09 |

- **Totals, all four encoders (240 seed-cells):** ΔAURC vs ctrl_r1r3 −0.026, lower in 213 of 240; certified 126 vs
  ctrl_r1r3 99 (primary 30, CMC 157).
- **Foundation models only (180 seed-cells):**
  - against ctrl_r1r3: ΔAURC −0.013, lower in 153 of 180;
  - against CMC: certified 126 vs 124, and ΔAURC −0.003, lower in 109 of 180.
- **Fallback `c_r1r3_tsc`:**
  - all four encoders: ΔAURC vs ctrl_r1r3 −0.021, lower in 219 of 240; certified 119;
  - foundation models: ΔAURC −0.007, lower in 159 of 180.
- **Guarantee (descriptive), pooled test risk over certified runs at α = 10%:** 0.056 (seen) and 0.052 (unseen);
  ctrl_r1r3: 0.049 and 0.049.
  - 8 of 67 single unseen-site runs are above α, all on small answered sets.

## Attempts (docs/exploration.md rule 4)
- **Layer consensus:** 3 variants (LOG #32–#34) plus the combination (#38) and the judge with layer features (#40).
- **Whole exploration track:** 45 numbered attempts / 50 scores (LOG "Count after X2").
- **The combination form** ⅓[r₁ + r₃ + x] was suggested by the PI's X2 instructions. It was tried with four choices
  of x (#35–#38); #38 was chosen after seeing all four, so the sandbox numbers are optimistic.

## Caveats
- **The gain over ctrl_r1r3 is small, especially at unseen sites:** ΔAURC −0.006…−0.007 for the foundation models,
  with lower AURC in 21–22 of 30 seeds. The certification gain is clearer: unseen 59 vs 46 counted seed-cells for the
  foundation models.
  - The §15c decision rule needs a significant AURC gain *and* strictly more certified seeds. On the vault, the AURC
    part may fail at unseen sites.
- **No help for ResNet-50:** 0 certified, the same as ctrl_r1r3.
- **Cost:**
  - three extra embeddings per tile, from the same forward pass (no extra pass if stored at extraction time; existing
    archives need one re-extraction);
  - about 3× embedding storage;
  - three extra patient searches per query.
- **Layer choice:** the layers are a fixed, untuned choice; another choice could do better or worse. This is not
  explored further, to avoid tuning on the sandbox.
- **Data reuse:** the vault reuses PathoROB-TCGA patients in new splits; the independent test is M5 or another
  dataset.
