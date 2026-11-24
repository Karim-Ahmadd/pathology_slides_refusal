# V1 — Vault evaluation (post-study addition, methodology v2.14 §15c)

**Date:** 2026-11-24 · **Pre-registration:** `a89d857` (its `code_commit` moved to the guard fix `d9e7547` in `a7d2881`,
before any split existed) · **Splits drawn:** `6bd0883` · **Machine:** laptop (RTX 3050 Ti only for the layer check; the
rest on CPU)

> **POST-STUDY ADDITION, not part of the pre-registered study.** The candidates were chosen on sandbox seeds 300–309
> after **45 numbered attempts / 50 scores** (`explore/LOG.md`, "Count after X2"). The vault was opened once.

## What was done
- **Docs:** methodology v2.14 and the V1 instructions committed on their own (`7e6ba4b`).
- **Implementation (`edbbf1d`; guard fix `d9e7547`):** the code the candidates need moved from `explore/` into
  `src/refusal/`, unchanged in behaviour.
  - Modules: `vault_scores.py`, `vault_pipeline.py`, `layer_features.py`.
  - Scripts: `extract_layers.py`, `vault_splits.py`, `run_vault.py`, `vault_decide.py` (reuses the M7 statistics),
    `vault_sandbox_check.py`.
  - `figures/table_vault.py`, `vault.*` keys in `paper_numbers.json`, and 11 unit tests (`tests/test_vault_scores.py`).
- **Layer embeddings: reused from X2, because their fingerprint matches.**
  - Matched: the encoder-config hash (the same as the study features), the layers and dimensions, the 60,690 tiles, and
    a same-pass study embedding with cosine ≥ 0.9999996 to the cached features.
  - Copied to `features/layers/`; every file is pinned by SHA-256 in the pre-registration.
  - A fresh GPU re-extraction of 200 random tiles per encoder gave a minimum cosine of 1.000000 for all 12 layers.
- **Sandbox reproduction.** Run on 2 sandbox splits (far_seed300, very_near_seed309), at the clean pre-registration
  commit:
  - `ctrl_r1r3`, `c_r1r3_lcs`, `cmc` and `lcs_soft` are **bit-identical** to the exploration values on every row (archive
    LOPO, calibration, seen test, Group B), for all four encoders.
  - The vote is identical; r₁ and TC differ by ≤ 1.1e-16.
  - AURC, coverage, and the certified and counted flags match the sandbox yardstick at that file's %.6g precision.
- **Pre-registration (`a89d857`):** `configs/vault_scores.yaml` and `configs/vault_splits.yaml`, committed on their own
  and pushed.
  - They record the candidates, the layers and layer-file SHA-256s, the seeds, α, the §6 rules, and the decision rule with
    C1.
  - They also record the comparison families, the bootstraps and the guarantee check.
- **Vault draw:** seeds 400–409, drawn once from a clean tree.
  - Asserted different from seeds 0–9, 100–109, 200–209 and 300–309, and from every earlier split (1,200 pairs compared,
    none equal).
  - The splits were committed before any scoring.
- **Vault evaluation:** one run over all four encoders at seen and unseen sites, then the decision rule.

## Commands run
```
make vault-layers-adopt ; make vault-layers-check ; make vault-check      # before the pre-registration
make vault-eval ; make figures ; make paper-numbers                       # once, after it
```
Runtime: about 15 min for the run and about 1 min for the decision (CPU). Each layer similarity takes 20–56 s.

## Primary decision (ctrl_r1r3 and c_r1r3_lcs vs the primary score; Holm over the two)
- **Reading a cell:** better at that site (ΔAURC; counted certified seeds at α = 10%, candidate vs reference).
- **Better overall** = better at seen AND at unseen sites.
- **Primary score:** CONCHv1.5 and UNI2-h r₁; ResNet-50 and Virchow2 r₃.

| encoder | level | ctrl_r1r3 seen | ctrl_r1r3 unseen | c_r1r3_lcs seen | c_r1r3_lcs unseen |
|---|---|---|---|---|---|
| CONCHv1.5 | far | **yes** (-0.055; 7 vs 0) | **yes** (-0.041; 7 vs 0) | **yes** (-0.074; 8 vs 0) | **yes** (-0.043; 8 vs 0) |
| CONCHv1.5 | near | **yes** (-0.073; 8 vs 6) | **yes** (-0.045; 8 vs 6) | **yes** (-0.089; 9 vs 6) | **yes** (-0.052; 8 vs 6) |
| CONCHv1.5 | very_near | **yes** (-0.031; 5 vs 2) | **yes** (-0.026; 4 vs 2) | **yes** (-0.057; 4 vs 2) | **yes** (-0.041; 3 vs 2) |
| ResNet-50 | far | no (+0.011; 0 vs 0) | no (+0.085; 0 vs 0) | no (-0.072; 0 vs 0) | no (+0.004; 0 vs 0) |
| ResNet-50 | near | no (-0.018; 0 vs 0) | no (-0.007; 0 vs 0) | no (-0.071; 0 vs 0) | no (-0.061; 0 vs 0) |
| ResNet-50 | very_near | no (+0.003; 0 vs 0) | no (+0.040; 0 vs 0) | no (-0.065; 0 vs 0) | no (-0.034; 0 vs 0) |
| UNI2-h | far | **yes** (-0.025; 9 vs 0) | **yes** (-0.029; 9 vs 0) | **yes** (-0.035; 10 vs 0) | **yes** (-0.029; 10 vs 0) |
| UNI2-h | near | no (-0.028; 6 vs 6) | no (-0.034; 6 vs 6) | **yes** (-0.037; 9 vs 6) | **yes** (-0.048; 9 vs 6) |
| UNI2-h | very_near | no (-0.045; 1 vs 1) | no (-0.045; 1 vs 1) | **yes** (-0.062; 6 vs 1) | **yes** (-0.054; 5 vs 1) |
| Virchow2 | far | **yes** (-0.093; 4 vs 0) | **yes** (-0.059; 3 vs 0) | **yes** (-0.112; 8 vs 0) | **yes** (-0.061; 8 vs 0) |
| Virchow2 | near | **yes** (-0.052; 6 vs 1) | **yes** (-0.026; 6 vs 1) | **yes** (-0.076; 7 vs 1) | **yes** (-0.036; 7 vs 1) |
| Virchow2 | very_near | **yes** (-0.067; 2 vs 0) | **yes** (-0.044; 2 vs 0) | **yes** (-0.095; 4 vs 0) | **yes** (-0.051; 3 vs 0) |

- **c_r1r3_lcs: better in 9 of 12 cells.** This is every CONCHv1.5, UNI2-h and Virchow2 cell, at both seen and unseen
  sites.
  - ResNet-50 never passes: it has 0 certified seeds, although its seen-site AURC is significantly lower in every cell.
- **ctrl_r1r3: better in 7 of 12 cells.** It fails in UNI2-h near and very_near (equal certified counts) and in every
  ResNet-50 cell.
- **Counted certified seed-cells at α = 10%** (of 240; seen + unseen):

  | score | seed-cells | seen + unseen |
  |---|---|---|
  | primary scores | 32 | 16 + 16 |
  | ctrl_r1r3 | 94 | 48 + 46 |
  | c_r1r3_lcs | 126 | 65 + 61 |
  | CMC | 149 | 76 + 73; ResNet-50 accounts for 34 |

## Secondary comparisons (pre-specified; each a single comparison, so no Holm)
### (a) c_r1r3_lcs vs ctrl_r1r3: does layer consensus add beyond r₁+r₃?
| encoder | level | seen | unseen |
|---|---|---|---|
| CONCHv1.5 | far | **yes** (-0.019; 8 vs 7) | no (-0.001; 8 vs 7) |
| CONCHv1.5 | near | **yes** (-0.016; 9 vs 8) | no (-0.007; 8 vs 8) |
| CONCHv1.5 | very_near | no (-0.026; 4 vs 5) | no (-0.015; 3 vs 4) |
| ResNet-50 | far | no (-0.083; 0 vs 0) | no (-0.081; 0 vs 0) |
| ResNet-50 | near | no (-0.054; 0 vs 0) | no (-0.054; 0 vs 0) |
| ResNet-50 | very_near | no (-0.068; 0 vs 0) | no (-0.074; 0 vs 0) |
| UNI2-h | far | **yes** (-0.010; 10 vs 9) | no (-0.000; 10 vs 9) |
| UNI2-h | near | **yes** (-0.009; 9 vs 6) | no (-0.014; 9 vs 6) |
| UNI2-h | very_near | **yes** (-0.017; 6 vs 1) | no (-0.009; 5 vs 1) |
| Virchow2 | far | **yes** (-0.019; 8 vs 4) | no (-0.001; 8 vs 3) |
| Virchow2 | near | **yes** (-0.024; 7 vs 6) | no (-0.010; 7 vs 6) |
| Virchow2 | very_near | **yes** (-0.028; 4 vs 2) | no (-0.007; 3 vs 2) |

### (b) CMC vs the primary score
| encoder | level | seen | unseen |
|---|---|---|---|
| CONCHv1.5 | far | **yes** (-0.066; 8 vs 0) | **yes** (-0.052; 8 vs 0) |
| CONCHv1.5 | near | **yes** (-0.077; 7 vs 6) | **yes** (-0.050; 7 vs 6) |
| CONCHv1.5 | very_near | **yes** (-0.053; 5 vs 2) | **yes** (-0.045; 4 vs 2) |
| ResNet-50 | far | **yes** (-0.159; 6 vs 0) | **yes** (-0.179; 4 vs 0) |
| ResNet-50 | near | **yes** (-0.140; 8 vs 0) | **yes** (-0.142; 8 vs 0) |
| ResNet-50 | very_near | **yes** (-0.132; 4 vs 0) | **yes** (-0.153; 4 vs 0) |
| UNI2-h | far | **yes** (-0.034; 8 vs 0) | **yes** (-0.031; 8 vs 0) |
| UNI2-h | near | **yes** (-0.035; 8 vs 6) | **yes** (-0.045; 8 vs 6) |
| UNI2-h | very_near | **yes** (-0.053; 3 vs 1) | **yes** (-0.040; 3 vs 1) |
| Virchow2 | far | **yes** (-0.091; 5 vs 0) | **yes** (-0.060; 5 vs 0) |
| Virchow2 | near | **yes** (-0.074; 10 vs 1) | **yes** (-0.049; 10 vs 1) |
| Virchow2 | very_near | **yes** (-0.085; 4 vs 0) | **yes** (-0.053; 4 vs 0) |

### (c) CMC vs c_r1r3_lcs: do four encoders add beyond one?
| encoder | level | seen | unseen |
|---|---|---|---|
| CONCHv1.5 | far | no (+0.009; 8 vs 8) | no (-0.009; 8 vs 8) |
| CONCHv1.5 | near | no (+0.012; 7 vs 9) | no (+0.002; 7 vs 8) |
| CONCHv1.5 | very_near | no (+0.004; 5 vs 4) | no (-0.004; 4 vs 3) |
| ResNet-50 | far | **yes** (-0.088; 6 vs 0) | **yes** (-0.183; 4 vs 0) |
| ResNet-50 | near | **yes** (-0.068; 8 vs 0) | **yes** (-0.080; 8 vs 0) |
| ResNet-50 | very_near | **yes** (-0.068; 4 vs 0) | **yes** (-0.119; 4 vs 0) |
| UNI2-h | far | no (+0.001; 8 vs 10) | no (-0.002; 8 vs 10) |
| UNI2-h | near | no (+0.002; 8 vs 9) | no (+0.003; 8 vs 9) |
| UNI2-h | very_near | no (+0.009; 3 vs 6) | no (+0.014; 3 vs 5) |
| Virchow2 | far | no (+0.021; 5 vs 8) | no (+0.000; 5 vs 8) |
| Virchow2 | near | no (+0.002; 10 vs 7) | **yes** (-0.014; 10 vs 7) |
| Virchow2 | very_near | no (+0.010; 4 vs 4) | no (-0.002; 4 vs 3) |

- **(a) Better in 0 of 12 cells.** Layer consensus beats r₁+r₃ at seen sites in 8 cells: every foundation-model cell
  except CONCHv1.5 very_near, where it certifies one seed fewer.
  - **It passes at unseen sites in no cell.** In every foundation-model cell the AURC part fails at unseen sites: the mean
    ΔAURC is −0.007, lower in 75 of 90 seed-cells, but not significant after Holm and bootstrap. This is the caveat
    already seen on the sandbox.
  - It still counts more certified seeds at unseen sites in 7 cells.
- **(b) Better in 12 of 12 cells.** This includes ResNet-50, where CMC certifies 4–8 seeds per cell against 0.
- **(c) Better in 3 of 12 cells, all ResNet-50.**
  - For the three foundation models, CMC is never better than the single-encoder c_r1r3_lcs.
  - Its seen-site AURC is significantly *higher* (worse) in 4 cells: CONCHv1.5 far and near, Virchow2 far and very_near.
  - Virchow2 near passes only at unseen sites.
  - Consensus across encoders adds value only for the weak encoder.

## Guarantee check and coverage (`figures/out/vault_guarantee.*`, `vault_scores.*`)
- **Seen sites (the check), risk-controlled rule:**
  - Pooled risk is below α at 5, 10 and 20% for every candidate and encoder with certified runs (patient-cluster CI).
    For example, at α = 10% c_r1r3_lcs has 0.063 / 0.060 / 0.044 for CONCHv1.5 / UNI2-h / Virchow2.
  - No run has a Clopper–Pearson lower bound above α.
  - One exception: ResNet-50 c_r1r3_lcs at α = 20% (4 runs, pooled 0.206, CI includes α).
  - The hand-set rule (a sensitivity rule) has a few per-run CP failures (1–6 per group), as in earlier milestones.
- **Unseen sites (descriptive; the same patient-cluster CI, not a hospital-cluster one):**
  - Pooled risk is below α everywhere.
  - A few risk-controlled runs have a CP lower bound above α (at most 3 per group, CONCHv1.5 and Virchow2).
- **Mean test coverage of the risk-controlled threshold:** α = 10% and α = 20%, each as seen / unseen sites.

  | encoder | score | coverage at α = 10% | coverage at α = 20% |
  |---|---|---|---|
  | CONCHv1.5 | r₁ (primary) | 0.033 / 0.061 | 0.145 / 0.231 |
  | CONCHv1.5 | ctrl_r1r3 | 0.138 / 0.203 | 0.319 / 0.406 |
  | CONCHv1.5 | c_r1r3_lcs | 0.194 / 0.223 | 0.357 / 0.402 |
  | CONCHv1.5 | CMC | 0.167 / 0.219 | 0.334 / 0.413 |
  | UNI2-h | r₁ (primary) | 0.042 / 0.056 | 0.187 / 0.198 |
  | UNI2-h | ctrl_r1r3 | 0.138 / 0.165 | 0.349 / 0.408 |
  | UNI2-h | c_r1r3_lcs | 0.229 / 0.250 | 0.386 / 0.431 |
  | UNI2-h | CMC | 0.182 / 0.201 | 0.365 / 0.402 |
  | Virchow2 | r₃ (primary) | 0.010 / 0.012 | 0.116 / 0.147 |
  | Virchow2 | ctrl_r1r3 | 0.085 / 0.122 | 0.244 / 0.319 |
  | Virchow2 | c_r1r3_lcs | 0.143 / 0.169 | 0.318 / 0.381 |
  | Virchow2 | CMC | 0.150 / 0.180 | 0.295 / 0.357 |
  | ResNet-50 | r₃ (primary) | 0.000 / 0.000 | 0.007 / 0.006 |
  | ResNet-50 | c_r1r3_lcs | 0.000 / 0.000 | 0.016 / 0.011 |
  | ResNet-50 | CMC | 0.093 / 0.097 | 0.188 / 0.183 |

## Key numbers
| Item | Value |
|---|---|
| Pre-registration commit | `a89d857` (plus `a7d2881`: code_commit → `d9e7547`, guard fix only) |
| Primary: c_r1r3_lcs better | 9 / 12 cells (all foundation-model cells) |
| Primary: ctrl_r1r3 better | 7 / 12 cells |
| (a) c_r1r3_lcs vs ctrl_r1r3 | 0 / 12 (better at seen sites in 8, at unseen sites in 0) |
| (b) CMC vs primary | 12 / 12 |
| (c) CMC vs c_r1r3_lcs | 3 / 12 (ResNet-50 only) |
| Counted certified seed-cells, α = 10% (of 240) | primary 32, ctrl_r1r3 94, c_r1r3_lcs 126, CMC 149 |
| Exploration counts | 45 numbered attempts / 50 scores (sandbox seeds 300–309) |

All numbers come from `results/vault/eval/decision/` and `figures/out/vault_*` (paper keys `vault.*`).

## Checks
- **Tests:** 181 passed (`make test`; 11 new).
- **Reviewer subagent (on the implementation, before the pre-registration commit):**
  - **No problems found** with leakage, fitting on test data, query labels in a score, or LOPO in the retrievals (study,
    TC, each layer, the CMC encoders). The decision rule is as in §15c.
  - **Fixed after the review:**
    - the code now enforces `code_commit` and the layer-file SHA-256s;
    - `table_vault.py` is in `make figures`, with a skip-if-absent guard;
    - the sandbox check was rerun on the clean pre-registration commit;
    - a real label-free test (permuted query diagnoses);
    - an assertion that calibration and Group B hospitals are disjoint;
    - the earlier seeds are hard-coded;
    - the exploration counts are read from the config;
    - the captions state which CI is used at unseen sites;
    - the scratch dry run was deleted;
    - the splits were committed before scoring.
- **Dry run:** before the vault was opened, the whole pipeline ran on sandbox seeds 300–301 into a scratch folder (since
  deleted). It caught the CSV-precision issue described under Deviations.
- **Figures:** `make figures` rebuilds every earlier table unchanged; only the commit hash in the sidecar files changed.

## Deviations from the methodology (and why)
- **The pre-registration was amended once, before the draw.** The first draw attempt was refused by the new guard,
  because `configs/vault_splits.yaml` was wrongly listed as frozen code; nothing was drawn.
  - The guard was fixed (`d9e7547`), and `code_commit` was moved to that commit in a separate commit (`a7d2881`).
  - No definition, seed or rule changed.
- **Per-query files are read exactly.** pandas' default CSV parser can merge floats that differ in the last bit. This
  creates ties in the rank-averaged scores; in the dry run, the CMC AURC was off by about 4e-5.
  - The vault decision and figures read the per-query files with `float_precision="round_trip"`.
  - `m7_decide.py` gained an optional read setting; its default is unchanged, so M7 is not affected.
- **The bootstrap p decides, not "CI excludes 0".** As in M7, the Holm-adjusted two-sided bootstrap p decides and the CI
  is descriptive (§15c says "Holm-adjusted p").
- **Holm only in the primary family.** Each secondary comparison is a family of one, so no Holm adjustment applies. As
  in M7, there is no correction across the 12 cells.
- **Tile order of the adopted layer files.** For these files, the tile-order part of the fingerprint holds by
  construction. Two other checks back it: the exact sandbox match and the fresh 200-tile re-extraction (cosine 1.0).

## Caveats (§15c)
- **Selection effect:** this is a post-study addition, chosen after 45 attempts / 50 scores on the sandbox.
- **Not independent data:** the vault reuses PathoROB-TCGA patients in new splits, so it is not an independent dataset.
  M5 is the independent test.
- **Cost:**
  - CMC needs all four encoders per query (about 4× extraction).
  - c_r1r3_lcs needs three stored layer embeddings per tile (about 3× storage, from the same forward pass) and three
    extra patient searches.
- **No single-encoder help for ResNet-50:** no single-encoder candidate certifies any ResNet-50 seed.
- **Unseen sites:** layer consensus adds to r₁+r₃ at seen sites but not significantly at unseen sites.

## Open questions for review
1. **Which single-encoder score should the paper recommend?** c_r1r3_lcs passes the primary rule in all 9
   foundation-model cells; ctrl_r1r3 passes in 7.
   - Comparison (a) shows that the extra gain over the free ctrl_r1r3 is not significant at unseen sites.
   - Option 1: recommend c_r1r3_lcs.
   - Option 2: recommend ctrl_r1r3 as the free default, with c_r1r3_lcs as the option that certifies more at extra
     storage cost.
2. **Should CMC be presented as a remedy for weak encoders only?** For the foundation models, comparison (c) shows that
   four encoders add nothing beyond one; at seen sites their AURC is even worse in 4 cells.
3. **Should the M5 slide track also test c_r1r3_lcs and ctrl_r1r3?** M5's pre-specified confirmatory hypothesis is TC
   (M7 D3); these two would be tested next to it.

## Files changed
- **Configs:** `configs/vault_scores.yaml`, `configs/vault_splits.yaml`.
- **Source:** `src/refusal/{vault_scores,vault_pipeline,layer_features}.py`.
- **Scripts:** `scripts/{extract_layers,vault_splits,run_vault,vault_decide,vault_sandbox_check}.py`; `scripts/m7_decide.py`
  (optional read setting, default unchanged).
- **Figures:** `figures/table_vault.py`, `figures/paper_numbers.py`, `figures/make_all.py`; outputs `figures/out/vault_*`
  and `figures/out/paper_numbers*.json`.
- **Tests and build:** `tests/test_vault_scores.py`, `Makefile`.
- **Results:** `results/vault/{splits,eval,sandbox_check}/`, `results/vault_layers_*`.
- **Docs:** `REPRODUCE.md`, this report.
