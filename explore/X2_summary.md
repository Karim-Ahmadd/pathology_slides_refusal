# X2 summary — EXPLORATION, not a study result

Round X2 of the exploration track (`docs/exploration.md`, `prompts/next.md`), 2026-11-23. Same sandbox as X1: seeds
300–309 only (30 splits = 3 levels × 10 seeds), seen and unseen sites. Vault seeds 400–409 were never drawn; no study
seed or study result was used. Every attempt is in `explore/LOG.md`: **45 numbered attempts / 50 scores after X2**
(X2 added #26–#45). Every number below comes from `explore/results/x2_table.csv` and `x2_guarantee.csv`
(`explore/overview_x2.py`, pooling the per-split files of every idea).

**Goal of X2 (v2.13):** find a **single-encoder** method that beats the promoted single-encoder candidate
`ctrl_r1r3` = ½[F(r₁) + F(r₃)], and test ITC fairly with CONCH v1.

## Yardstick
- **Same as X1:**
  - AURC and AUROC;
  - seed-cells certified at α = 10% by the §6 risk-controlled rule (10% coverage start, δ = 0.05). At unseen sites a
    seed counts only if it is certified *and* holds (M7 C1);
  - mean coverage at α = 10%.
- **Counting units:**
  - "seed-cells" = 4 encoders × 3 levels × 2 sites × 10 seeds = **240**;
  - "FM" = the three foundation models only (180).
- **References:**
  - each encoder's primary score;
  - `ctrl_r1r3`;
  - CMC (X1 `cmc_soft4_x_primary`, the promoted secondary multi-model score).
- **Reference values (certified seed-cells at α = 10%):**

  | encoders | primary | ctrl_r1r3 | CMC |
  |---|---|---|---|
  | all four (of 240) | 30 | 99 | 157 |
  | FM only (of 180) | 30 | 99 | 124 |

## All X1 + X2 ideas (best variants; four study encoders unless stated)
F = archive-LOPO empirical CDF; "⅓[r₁+r₃+x]" = ⅓[F(r₁) + F(r₃) + F(x)].

**Columns:**
- **ΔAURC**: the mean over seed-cells, with the number of seed-cells where AURC is lower in brackets.
- **cert. 10%**: certified seed-cells at α = 10%, of 240 for all four encoders and of 180 for the FM column.
- **cov. 10%**: mean coverage at α = 10%.

| idea (round) | best variant | type | ΔAURC vs primary | ΔAURC vs ctrl_r1r3 | cert. 10% (all / FM) | cov. 10% | cost |
|---|---|---|---|---|---|---|---|
| primary score | r₁ or r₃ (§5) | single | — | +0.033 (38/240) | 30 / 30 | 0.02 | — |
| tile consensus (M7) | TC | single | −0.014 (152/240) | +0.019 (77/240) | 23 / 22 | 0.03 | CPU |
| **ctrl_r1r3** (X1 #25) | ½[r₁+r₃] | single | −0.033 (202/240) | — | 99 / 99 | 0.11 | free |
| CMC (X1) | `cmc` = cmc_soft4_x_primary | **multi** | −0.082 (239/240) | −0.048 (204/240) | **157** / 124 | 0.17 | 4 encoders per query |
| LRJ cross (X1) | lrj_gb_cross | **multi** | −0.104 (239/240) | −0.071 (226/240) | 154 / 116 | 0.20 | 4 encoders + fitted judge |
| LRJ own (X1) | lrj_gb_own | single | −0.063 (240/240) | −0.029 (180/240) | 112 / 111 | 0.12 | fitted judge |
| ITC QuiltNet (X1) | itc_prob_x_primary | multi | −0.009 (132/240) | +0.024 (65/240) | 22 / 22 | 0.02 | QuiltNet pass |
| SST (X1, CONCHv1.5 only, 60 seed-cells) | sst_share_x_primary | single | −0.048 (60/60) | +0.007 (12/60) | 39 (ctrl 39) | 0.19 | 5 extra passes |
| tile-split consensus (X2) | tsc_soft_x_primary | single | −0.056 (240/240) | −0.022 (161/240) | 96 / 94 | 0.12 | CPU |
| aggregation consensus (X2) | agc_soft_x_primary | single | −0.056 (240/240) | −0.023 (140/240) | 96 / 94 | 0.11 | CPU |
| layer consensus (X2) | lcs_soft_x_primary | single | −0.056 (234/240) | −0.023 (159/240) | 118 / 116 | 0.12 | layer embeddings |
| combination (X2) | ⅓[r₁+r₃+TC] | single | −0.051 (234/240) | −0.018 (151/240) | 112 / 112 | 0.13 | CPU |
| combination (X2) | **⅓[r₁+r₃+tsc_soft]** (`c_r1r3_tsc`) | single | −0.054 (235/240) | −0.021 (**219/240**) | 119 / 119 | 0.14 | CPU (20 half-retrievals) |
| combination (X2) | ⅓[r₁+r₃+agc_soft] | single | −0.055 (235/240) | −0.022 (209/240) | 112 / 112 | 0.13 | CPU |
| **combination (X2)** | **⅓[r₁+r₃+lcs_soft]** (`c_r1r3_lcs`) | **single** | −0.059 (236/240) | −0.026 (213/240) | **126 / 126** | 0.16 | layer embeddings, 3 extra searches |
| single-encoder judge (X2) | lrj_gb_single | single | −0.065 (238/240) | −0.032 (196/240) | 104 / 102 | 0.11 | fitted judge |
| single-encoder judge (X2) | lrj_gb_single_lcs | single | −0.070 (236/240) | −0.037 (203/240) | 123 / 118 | 0.15 | layers + fitted judge |
| ITC CONCH v1 (X2), study encoders | ⅓[r₁+r₃+itc_prob] | multi | −0.073 (236/240) | −0.040 (185/240) | 120 / 118 | 0.14 | CONCH v1 pass |
| ITC CONCH v1 (X2), CONCH v1 as base (60 seed-cells) | ⅓[r₁+r₃+itc_prob] | single | −0.061 (60/60) | −0.007 (41/60) | 32 (ctrl 42) | 0.14 | one model |

Per-encoder and per-site tables: `explore/results/single/vs_{primary,ctrl_r1r3,cmc}.csv`,
`explore/results/itc_conch/`. Figures: `explore/figures/x2_overview.png`, `single_yardstick.png`,
`itc_conch_yardstick.png`.

## Findings
1. **Best single-encoder score: layer consensus combined with r₁ and r₃ (`c_r1r3_lcs`, #38).**
   - **Against ctrl_r1r3:** lower mean AURC in 213 of 240 seed-cells (mean −0.026), and 126 vs 99 certified
     seed-cells at α = 10%.
   - **On the foundation models it matches CMC with one encoder:** 126 vs 124 certified, ΔAURC vs CMC −0.003, lower
     in 109 of 180 seed-cells.
   - **Draft:** `explore/PROMOTION_LCS.md`.
2. **The no-GPU alternative `c_r1r3_tsc` (#36) is almost as good.**
   - It needs no extra encoder pass: random tile halves, retrieved with the existing tile × patient matrix.
   - Lower AURC than ctrl_r1r3 in **219 of 240** seed-cells (all 24 cells on the mean), and 119 certified.
   - Its gain over ctrl_r1r3 is smaller than #38's on the foundation models (ΔAURC −0.007 vs −0.013).
3. **The gains over ctrl_r1r3 are small and mostly at seen sites.**
   - `c_r1r3_lcs`, per foundation model: seen ΔAURC −0.013…−0.023; unseen ΔAURC −0.006…−0.007, with lower AURC in
     21–22 of 30 unseen seeds.
   - The certification gain holds at both sites: seen 67 vs 53 and unseen 59 vs 46 counted seed-cells (FM, α = 10%).
4. **ResNet-50 is not helped by any single-encoder score**: 0 certified seeds, against 33 for CMC. CMC's extra
   value over the best single-encoder score is almost entirely ResNet-50, which borrows the foundation models'
   retrievals. For the three foundation models, one encoder already does as well as four.
5. **Simple consensus votes fail.** Vote-share scores (tsc_vote, agc_vote, lcs_vote) take only a few values, and
   their ties block the threshold scan; the "soft" top-5 shares work. Aggregation consensus adds little: the four
   aggregations almost always agree.
6. **ITC with CONCH v1 is not clearly promising.**
   - The text model is far better than QuiltNet: zero-shot accuracy 0.65 vs 0.22 over the 21 diagnoses.
   - The text check still does not beat ctrl_r1r3 for the foundation models. Best variant: FM ΔAURC −0.006 vs
     ctrl_r1r3, 118 certified, against 126 for `c_r1r3_lcs`.
   - Used as a single-encoder method on CONCH v1 itself, it certifies fewer seeds than ctrl_r1r3 (32 vs 42 of 60).
   - Its gain is ResNet-50, as a multi-model score. **No promotion draft.**
7. **CONCH v1 as a fifth retrieval encoder:**
   - Primary score r₁, by the §5 rule on the sandbox.
   - Its primary score certifies 8 of 60 seed-cells at α = 10%; ctrl_r1r3 certifies 42.
   - These are sandbox numbers only; no study claim.
8. **Learned judges add little over rank averages.** `lrj_gb_single_lcs` (#40) has a slightly lower AURC than #38
   but certifies fewer seeds (123 vs 126) and needs a fitted model.
9. **Guarantee (descriptive), pooled test risk over certified runs at α = 10%, seen / unseen:**

   | score | pooled risk | single unseen runs above α |
   |---|---|---|
   | #38 | 0.056 / 0.052 | 8 of 67 |
   | #36 | 0.048 / 0.043 | 5 of 62 |
   | CMC | 0.053 / 0.049 | 15 of 86 |
   | ctrl_r1r3 | 0.049 / 0.049 | 7 of 53 |

   The runs above α all have small answered sets.

## Cost of the round
- **GPU** (laptop RTX 3050 Ti), about **154 min** of the approved ~4 h. Some passes ran slower because CPU jobs ran
  in parallel.

  | pass | minutes |
  |---|---|
  | ResNet-50 layers | 2 |
  | CONCHv1.5 layers | 71 |
  | UNI2-h layers | 35 |
  | Virchow2 layers | 30 |
  | CONCH v1 image embeddings | 16 |

- **Download:** CONCH v1 weights, 0.80 GB (gated, CC-BY-NC-ND-4.0, PI approval D3; never redistributed).
- **CPU:**
  - consensus columns: 9–21 min per encoder;
  - layer retrieval: 3–4 min per encoder;
  - evaluation: a few minutes per script.
- **Disk:**
  - git-ignored: layer embeddings 3.0 GB, CONCH v1 features 0.12 GB, intermediate columns and base tables about
    11 MB;
  - committed: under 3 MB.
- **New exploration image:** `pathorefusal-explore:x2` (`explore/Dockerfile.x2`). It adds the pinned CONCH v1
  model code and transformers 4.46.3 / tokenizers 0.20.3, with no dependency changes. The study image is unchanged.

## Corrections to X1
- The QuiltNet zero-shot accuracy (0.217) is over the **21** PathoROB-TCGA diagnoses, not 32. The run.json key
  `_32` is a misnomer. `X1_summary.md` and `LOG.md` are corrected; no number changed.

## Decisions for the PI (before any vault split)
- **E1 — the single-encoder candidate:** promote `c_r1r3_lcs` (#38; best on every measure, needs layer embeddings
  from the same encoder pass) and/or `c_r1r3_tsc` (#36; CPU only, slightly weaker)?
  - The rule in §15c v2.13 allows ctrl_r1r3 to be "joined or replaced".
  - **My recommendation:** keep ctrl_r1r3 as the baseline, and promote **`c_r1r3_lcs`** as the primary
    single-encoder candidate, with `c_r1r3_tsc` as a second single-encoder candidate (Holm over the single-encoder
    candidates per cell, as §15c specifies).
- **E2 — ITC:** not promoted (finding 6). Agree?
- **E3 — CMC stays secondary.** On the sandbox it adds value over the best single-encoder score only for ResNet-50.
  The pre-specified secondary comparison "CMC vs the best single-encoder candidate" in §15c tests exactly this.
- **Caveats for any promoted result:**
  - **Selection effect:** #38 was chosen after 50 scores on the sandbox, so its sandbox numbers are optimistic.
  - **Size of the gain:** the gain over ctrl_r1r3 is small (unseen sites especially), so the vault test may not
    confirm it.
  - **Data reuse:** the vault reuses PathoROB-TCGA patients.
  - **Independent test:** M5 is the independent test.
