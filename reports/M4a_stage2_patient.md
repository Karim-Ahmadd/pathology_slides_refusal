# M4a: Stage 2 (cross-site) at patient level, ResNet-50 and CONCHv1.5 (methodology v2.4)

**Date:** 2026-11-14

**Code commit:** `6948cb1`. The stored test counts, the 4x4 splits, every Stage 2 run, the summaries and RQ2 were generated from a clean clone of this commit. All 13 `run.json` / `recompute_split_metrics.json` files show `git_dirty: false`. Results are in `81d2d20`. Figures and tables were built from the committed results; all sidecars show `code_dirty: false`.

**Machine:** laptop, 16-core CPU, Docker image `pathorefusal:0.3.0`. Cached M1 features only; no GPU.

**Status: done.** I did not start Stage 3 (repairs) or M7.

**Main findings:**
- **RQ2 by AUROC (§13 rule):** degradation is declared in 7 of 9 CONCHv1.5 r-score cells (ΔAUROC +0.04 to +0.07). The exceptions are far r₁ and very-near r₃.
- **RQ2 by frozen-threshold risk:** the risk part of the §13 rule fires only once (CONCHv1.5 far r₃, α = 10%, 2 certified seeds).
  - Unseen sites have a much lower no-match share (25.7% vs about 43%), which hides the shift.
  - Reweighted to the seen-site no-match share, the unseen risk is higher in 9 of 10 certified CONCHv1.5 r₁ / r₃ cells.
  - The driver is wrong votes among answered match queries, which roughly double (e.g. near r₁, α = 20%: 5.9% → 10.8%).
- **Per hospital:** one Group B hospital (Barretos Cancer Hospital) accounts for 79 of the 305 errors CONCHv1.5 r₁ makes at α = 20%.
- **Primary score (§5 v2.4):** recomputed by script, CONCHv1.5 → r₁ and ResNet-50 → r₃, as the methodology states.

**Commits in this round:**

| Commit | Content |
|---|---|
| `e84acc9` | Docs: methodology v2.4, M7 protocol, M4a instructions (as provided) |
| `6948cb1` | M4a code (Stage 2, 4x4 design, stored counts, RQ2/H6, figures). It also records the deletion of `figures/out/`, which this commit regenerates. |
| `81d2d20` | Stage 2 results; stored test counts added to the M2 / M2b results |
| this commit | `figures/out/`, report, REPRODUCE.md |

## What was done

### Decisions on the M2b questions (implemented)
1. **r₂-plain and r₃-rank** move to the supplement. They stay in the result files, but the Stage 2 tables show r₁ / r₂ / r₃ plus the Mahalanobis gate as a baseline.
2. **Whole-seed Group B redraw:** already implemented in M2b; no change.
3. **Per-held-out-unit breakdown:** `figures/table_heldout_units.py` → `figures/out/heldout_units.md`. It gives, per held-out diagnosis, the AUROC of its no-match patients against all match patients of the split, and the share answered at the frozen risk-controlled threshold (α = 20%), for seen and unseen sites. Each encoder's primary score and the Mahalanobis gate are shown.
   - **Is CONCHv1.5 far driven by kidney?** Partly. At seen sites, held-out KIRC is the hardest far diagnosis for r₁ apart from bladder: AUROC 0.706 vs 0.806 (KICH) and 0.916 (KIRP). BLCA is worst at 0.585. The gliomas, KIRP and LIHC are all above 0.9.
4. **RQ1 in two parts (§13 v2.4):**
   - The signal part is unchanged (`figures/out/rq1_decision.md`).
   - The rule part is new (`figures/out/rq1_rule.md`), for the tile and patient tracks: per score and α, risk-controlled vs hand-set, with the seeds answering, the seeds with test risk > α, and the coverage of both rules.
5. **Primary score:** `figures/primary_score.py` recomputes it and exits with an error on a mismatch.
   - CONCHv1.5: r₁ 0.306, r₃ 0.321, r₂ 0.364 → r₁.
   - ResNet-50: r₃ 0.514, r₂ 0.517, r₁ 0.655 → r₃.
   - Both match §5 (`figures/out/primary_score.json`).
6. **α = 5%:** stays in every table; "not certifiable" where nothing passes.
7. **Stored test counts:** `query_metrics` now also stores n_queries, n_nomatch, n_answered and n_errors_answered for every score, rule and α.
   - `scripts/recompute_split_metrics.py` added them to the committed M2 / M2b results from their per-query files, without re-running retrieval.
   - It asserts every pre-existing value is unchanged, and the rerun summaries keep every pre-existing mean and CI identical (checked: 0 of 6,264 summary rows changed).

### Stage 2 (`make stage2-patient`)
- **`run_split_patient(..., unseen=True)`:** also queries every Group B patient against the same archive with the same thresholds.
  - The Mahalanobis fit, grid and thresholds come from Group A only; Group B patients are only scored.
  - A Group B patient is a match query if its diagnosis is in that split's archive (asserted).
- **`scripts/run_stage2_patient.py`:** recomputes each split and **asserts the thresholds equal the committed `results/m2b_stage1/*/thresholds.csv`**, so they are provably the frozen ones. Output: `results/m4a_stage2/<encoder>/` (one row per Group B patient, with its hospital).
- **TCGA 4x4 design** (`scripts/make_splits_4x4.py`, `configs/m4a_tcga4x4.yaml`), used as published:
  - Group A = its 4 ID centres × 4 diagnoses; Group B = its 4 OOD centres, brokers included.
  - One split = (held-out diagnosis, seed), giving levels `ho_BRCA`, `ho_COAD`, `ho_LUAD`, `ho_LUSC` × 10 seeds.
  - The GPCC + Johns Hopkins sensitivity check is the same run with unseen queries filtered to those two hospitals.
  - Outputs: `results/m4a_tcga4x4/{seen,unseen,unseen_gpcc_jhu}/`.
- **RQ2 and H6** (`scripts/rq2_stage2.py` → `results/m4a_stage2/rq2/`):
  - **Bootstrap:** patient-level Poisson, 1,000 replicates, one count per patient shared by seen and unseen queries, all seeds and both encoders. Differences and the H6 encoder comparison are therefore paired per replicate.
  - **Wilcoxon** over seeds.
  - **Frozen thresholds:** seeds certified; share of certified seeds whose unseen risk > α (Clopper–Pearson); unseen risk with bootstrap CI; coverage; false-refusal rate.
  - **Prevalence-free operating point (reviewer suggestion S1, §12 Level 2):** FPIR, the wrong-vote rate among answered match queries, and the unseen risk standardised to the seen-site no-match share of the same split.
  - **FNIR@FPIR 1% / 5%** pooled over seeds, seen and unseen.
- **Closed-set check:** `macro_f1` gained a `labels="true"` option (F1 averaged over the diagnoses present among the match queries), and top-5 accuracy is stored.
  - The M2 / M2b definition (union of true and voted labels) is kept unchanged.
  - The reviewer showed the union definition makes the unseen drop look about 6× too large: Group B covers only some diagnoses, so each wrongly voted absent diagnosis adds an F1 of 0. Stage 2 tables therefore use the new definition plus accuracy.

## Commands run
All from a clean clone of `6948cb1`, with `data/`, `features/` and `results/` mounted from the main repo. These are the exact commands of `make stage1-counts splits-4x4 stage2-patient figures` (`make` is not installed):
```
docker run ... pathorefusal:0.3.0 python scripts/recompute_split_metrics.py results/m2_stage1 results/m2b_stage1 results/m2b_stage1_v22splits
docker run ... python scripts/summarise_stage1.py --config configs/{m2_stage1,m2b_stage1,m2b_stage1_v22splits}.yaml
docker run ... python scripts/make_splits_4x4.py --config configs/m4a_tcga4x4.yaml
docker run ... python scripts/run_stage2_patient.py --config configs/{m4a_stage2,m4a_tcga4x4}.yaml --encoder {resnet50,conch_v15}
docker run ... python scripts/summarise_stage1.py --config configs/m4a_stage2.yaml
docker run ... python scripts/summarise_stage1.py --config configs/m4a_tcga4x4.yaml --out-dir results/m4a_tcga4x4/{seen,unseen,unseen_gpcc_jhu}
docker run ... python scripts/rq2_stage2.py --config configs/m4a_stage2.yaml
docker run ... python figures/make_all.py
```
**Time:** about 25 min in total.
- Stored counts + summaries: about 10 min.
- Stage 2: about 30 s for the similarity matrix per encoder and run, then about 3 s per split.
- Four summaries: a few minutes.
- RQ2 bootstrap: a few minutes.
- Figures: about 1 min.

## Key numbers

All tables below are pasted verbatim from `figures/out/*.md`, the generated files. Where only some rows are shown, the full table is named.

### Primary score (§5 v2.4)

| Encoder | Mean AURC r₁ | Mean AURC r₂ | Mean AURC r₃ | Primary score |
|---|---|---|---|---|
| CONCHv1.5 | 0.306 | 0.364 | 0.321 | r₁ |
| ResNet-50 | 0.655 | 0.517 | 0.514 | r₃ |

### RQ2 decision, v2.3 splits (`figures/out/stage2_main_rq2_decision.md`)


| Encoder | Level | Score | ΔAUROC [95% CI] | Wilcoxon p | AUROC drop | Unseen risk, risk-controlled | Degradation declared (§13) |
|---|---|---|---|---|---|---|---|
| CONCHv1.5 | far | r₁ | -0.018 [-0.042, 0.006] | 0.6250 | no | α=0.05: not above α [1/1 seeds > α] (few seeds); α=0.1: not above α [1/3 seeds > α]; α=0.2: not above α [1/6 seeds > α] | no |
| CONCHv1.5 | far | r₂ | 0.044 [0.015, 0.076] | 0.1934 | yes | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not above α [1/1 seeds > α] (few seeds) | yes |
| CONCHv1.5 | far | r₃ | 0.036 [0.015, 0.060] | 0.2754 | yes | α=0.05: not certifiable; α=0.1: above α [1/2 seeds > α] (few seeds); α=0.2: not above α [2/10 seeds > α] | yes |
| CONCHv1.5 | far | Mahalanobis gate | 0.039 [0.017, 0.063] | 0.2754 | yes | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | yes |
| CONCHv1.5 | near | r₁ | 0.048 [0.025, 0.073] | 0.0645 | yes | α=0.05: not above α [1/1 seeds > α] (few seeds); α=0.1: not above α [1/7 seeds > α]; α=0.2: not above α [2/10 seeds > α] | yes |
| CONCHv1.5 | near | r₂ | 0.041 [0.014, 0.069] | 0.0195 | yes | α=0.05: not above α [0/1 seeds > α] (few seeds); α=0.1: not above α [1/3 seeds > α]; α=0.2: not above α [0/9 seeds > α] | yes |
| CONCHv1.5 | near | r₃ | 0.044 [0.021, 0.070] | 0.0840 | yes | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not above α [0/8 seeds > α] | yes |
| CONCHv1.5 | near | Mahalanobis gate | 0.067 [0.036, 0.099] | 0.1055 | yes | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | yes |
| CONCHv1.5 | very_near | r₁ | 0.059 [0.032, 0.085] | 0.2324 | yes | α=0.05: not certifiable; α=0.1: not above α [0/3 seeds > α]; α=0.2: not above α [1/9 seeds > α] | yes |
| CONCHv1.5 | very_near | r₂ | 0.071 [0.042, 0.099] | 0.0371 | yes | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not above α [0/2 seeds > α] (few seeds) | yes |
| CONCHv1.5 | very_near | r₃ | 0.009 [-0.018, 0.037] | 0.6953 | no | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not above α [0/1 seeds > α] (few seeds) | no |
| CONCHv1.5 | very_near | Mahalanobis gate | -0.028 [-0.054, 0.001] | 0.2754 | no | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | no |
| ResNet-50 | far | r₁ | 0.141 [0.105, 0.175] | 0.0020 | yes | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | yes |
| ResNet-50 | far | r₂ | 0.026 [-0.004, 0.056] | 0.1309 | no | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | no |
| ResNet-50 | far | r₃ | 0.065 [0.041, 0.093] | 0.0039 | yes | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not above α [1/1 seeds > α] (few seeds) | yes |
| ResNet-50 | far | Mahalanobis gate | 0.132 [0.101, 0.166] | 0.0059 | yes | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | yes |
| ResNet-50 | near | r₁ | 0.002 [-0.031, 0.036] | 0.9219 | no | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | no |
| ResNet-50 | near | r₂ | 0.056 [0.028, 0.084] | 0.0371 | yes | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | yes |
| ResNet-50 | near | r₃ | 0.078 [0.048, 0.107] | 0.0020 | yes | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not above α [2/3 seeds > α] | yes |
| ResNet-50 | near | Mahalanobis gate | 0.028 [-0.007, 0.062] | 0.6953 | no | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | no |
| ResNet-50 | very_near | r₁ | 0.067 [0.038, 0.097] | 0.0039 | yes | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | yes |
| ResNet-50 | very_near | r₂ | 0.080 [0.051, 0.107] | 0.0020 | yes | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | yes |
| ResNet-50 | very_near | r₃ | 0.042 [0.016, 0.068] | 0.0840 | yes | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | yes |
| ResNet-50 | very_near | Mahalanobis gate | -0.012 [-0.041, 0.020] | 0.6953 | no | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | no |

**What the RQ2 decision shows:**
- **CONCHv1.5:** degradation is declared in 7 of 9 r-score cells, every time through the AUROC drop. ΔAUROC is +0.04 to +0.07; far r₁ (−0.018) and very-near r₃ (+0.009) are not significant.
- **ResNet-50:** degradation is declared in 7 of 9 r-score cells. The largest drop is far r₁ (+0.141), where the unseen AUROC goes below chance.
- **Bootstrap CI vs Wilcoxon:** many CONCHv1.5 "yes" cells have Wilcoxon p > 0.05 across seeds (e.g. far r₂ p = 0.19, near r₁ p = 0.06). The patient bootstrap keeps the drawn Group B hospitals fixed, so its CI is narrower than the seed-to-seed spread (open question 2).
- **Risk part of the rule:** the CI of the unseen risk at the frozen risk-controlled threshold lies above α only for CONCHv1.5 far r₃ at α = 10%, which rests on 2 certified seeds. ResNet-50 certifies almost nothing, so its risk part is mostly "not certifiable".

### Frozen thresholds: what changes at unseen sites (CONCHv1.5, risk-controlled)
These are the risk-controlled rows of `figures/out/stage2_main_frozen.md`, rows with at least one certified seed, for r₁ and r₃. All columns are as generated.

| Encoder | Level | Score | Rule | α | Seeds certified | Unseen test risk (%) | Seen test risk (%) | Seeds unseen risk > α [CP 95% CI] | Unseen risk at seen no-match share (%) | Coverage seen → unseen (%) | False-refusal seen → unseen (%) | FPIR seen → unseen (%) | Wrong votes among answered matches, seen → unseen (%) | Risk degradation (CI > α) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| CONCHv1.5 | far | r₁ | risk-controlled | 0.05 | 1/10 | 7.1 [0.0, 23.1] | 0.0 [0.0, 0.0] | 1/1 [0.03, 1.00] | 7.1 [0.0, 23.1] | 1.2 → 0.4 | 98.0 → 99.4 | 0.0 → 0.0 | 0.0 → 7.1 | no |
| CONCHv1.5 | far | r₁ | risk-controlled | 0.1 | 3/10 | 8.1 [3.2, 14.0] | 4.3 [0.9, 9.0] | 1/3 [0.01, 0.91] | 11.8 [4.6, 19.3] | 3.6 → 4.0 | 94.1 → 95.1 | 0.2 → 0.5 | 2.2 → 4.2 | no |
| CONCHv1.5 | far | r₁ | risk-controlled | 0.2 | 6/10 | 14.2 [11.0, 18.0] | 13.2 [9.7, 16.9] | 1/6 [0.00, 0.64] | 17.7 [13.5, 22.3] | 11.0 → 14.3 | 82.9 → 81.8 | 2.2 → 3.4 | 5.1 → 9.6 | no |
| CONCHv1.5 | far | r₃ | risk-controlled | 0.1 | 2/10 | 18.0 [12.8, 23.9] | 7.9 [4.5, 11.7] | 1/2 [0.01, 0.99] | 20.8 [14.9, 27.3] | 6.6 → 7.3 | 89.4 → 90.7 | 0.8 → 0.9 | 3.3 → 15.4 | yes |
| CONCHv1.5 | far | r₃ | risk-controlled | 0.2 | 10/10 | 12.3 [10.1, 14.8] | 9.3 [7.3, 11.4] | 2/10 [0.03, 0.56] | 15.2 [12.6, 17.9] | 33.4 → 35.5 | 46.2 → 53.4 | 5.7 → 8.0 | 3.3 → 7.3 | no |
| CONCHv1.5 | near | r₁ | risk-controlled | 0.05 | 1/10 | 8.0 [3.1, 14.6] | 0.0 [0.0, 0.0] | 1/1 [0.03, 1.00] | 8.0 [3.1, 14.6] | 1.2 → 2.2 | 97.6 → 97.4 | 0.0 → 0.0 | 0.0 → 8.0 | no |
| CONCHv1.5 | near | r₁ | risk-controlled | 0.1 | 7/10 | 5.9 [3.7, 8.7] | 5.6 [3.2, 8.0] | 1/7 [0.00, 0.58] | 6.8 [4.1, 10.2] | 11.8 → 17.2 | 78.4 → 78.5 | 0.7 → 0.3 | 2.9 → 5.2 | no |
| CONCHv1.5 | near | r₁ | risk-controlled | 0.2 | 10/10 | 14.6 [12.2, 17.7] | 12.7 [10.1, 15.2] | 2/10 [0.03, 0.56] | 21.2 [17.5, 25.1] | 26.1 → 33.7 | 54.5 → 58.5 | 4.3 → 6.2 | 5.9 → 10.8 | no |
| CONCHv1.5 | near | r₃ | risk-controlled | 0.2 | 8/10 | 7.3 [5.4, 9.2] | 10.0 [8.1, 12.0] | 0/8 [0.00, 0.37] | 12.8 [9.7, 15.7] | 27.2 → 34.4 | 54.0 → 57.4 | 5.0 → 5.5 | 1.8 → 3.8 | no |
| CONCHv1.5 | very_near | r₁ | risk-controlled | 0.1 | 3/10 | 3.6 [0.6, 7.8] | 8.1 [2.6, 14.5] | 0/3 [0.00, 0.71] | 4.9 [0.6, 10.8] | 3.7 → 3.4 | 94.1 → 95.4 | 0.7 → 0.2 | 0.0 → 1.3 | no |
| CONCHv1.5 | very_near | r₁ | risk-controlled | 0.2 | 9/10 | 8.7 [6.5, 11.2] | 10.4 [7.4, 13.8] | 1/9 [0.00, 0.48] | 13.3 [10.1, 17.0] | 16.4 → 16.7 | 74.3 → 79.5 | 3.3 → 4.8 | 2.0 → 3.8 | no |
| CONCHv1.5 | very_near | r₃ | risk-controlled | 0.2 | 1/10 | 10.3 [5.8, 15.8] | 14.0 [8.7, 19.1] | 0/1 [0.00, 0.97] | 15.7 [8.1, 24.0] | 3.6 → 4.4 | 94.1 → 94.6 | 1.0 → 0.5 | 0.0 → 7.8 | no |

**Reading the table (confound, reviewer S1):**
- **Raw unseen risk looks close to seen risk** (e.g. near r₁, α = 20%: 12.7% seen vs 14.6% unseen). That is partly because Group B queries contain about half as many no-match patients (25.7% vs about 43%).
- **Prevalence-free measures all move the wrong way:**
  - Risk reweighted to the seen-site no-match share is higher than the seen risk in 9 of the 10 certified CONCHv1.5 cells (near r₁, α = 20%: 21.2% [17.5, 25.1]).
  - The share of no-match queries answered (FPIR) rises (4.3% → 6.2%).
  - The wrong-vote rate among answered match queries roughly doubles (5.9% → 10.8%).
- **The frozen threshold also answers more at unseen sites** (coverage 26.1% → 33.7%): unseen queries look *more* confident while being wrong more often.
- **Conclusion:** the cross-site problem at the frozen threshold is mainly *confidently wrong votes on known diagnoses*, not accepted no-match queries.

### Per Group B hospital (`figures/out/stage2_hospitals.md`, CONCHv1.5 r₁ rows)

| Encoder | Score | Group B hospital | Splits in Group B | Query patients (pooled) | No-match share (%) | AUROC (pooled) | Answered at RC α=0.1 (%) | Risk among answered, α=0.1 (%) | Answered at RC α=0.2 (%) | Risk among answered, α=0.2 (%) |
|---|---|---|---|---|---|---|---|---|---|---|
| CONCHv1.5 | r₁ | Alberta Health Services | 9 | 180 | 33.3 | 0.810 | 2.2 | 0.0 (0/4) | 8.9 | 25.0 (4/16) |
| CONCHv1.5 | r₁ | Barretos Cancer Hospital | 6 | 492 | 15.0 | 0.537 | 2.4 | 91.7 (11/12) | 20.7 | 77.5 (79/102) |
| CONCHv1.5 | r₁ | Christiana Healthcare | 9 | 909 | 22.3 | 0.712 | 2.2 | 10.0 (2/20) | 18.6 | 21.9 (37/169) |
| CONCHv1.5 | r₁ | Duke | 9 | 684 | 10.5 | 0.850 | 3.1 | 0.0 (0/21) | 10.7 | 4.1 (3/73) |
| CONCHv1.5 | r₁ | Johns Hopkins | 6 | 324 | 12.3 | 0.697 | 9.0 | 0.0 (0/29) | 25.3 | 7.3 (6/82) |
| CONCHv1.5 | r₁ | MD Anderson | 12 | 240 | 16.7 | 0.752 | 5.0 | 0.0 (0/12) | 24.2 | 3.4 (2/58) |
| CONCHv1.5 | r₁ | MSKCC | 9 | 1431 | 34.7 | 0.620 | 15.2 | 6.9 (15/217) | 20.0 | 9.1 (26/286) |
| CONCHv1.5 | r₁ | Mayo Clinic - Rochester | 6 | 222 | 41.0 | 0.737 | 3.6 | 0.0 (0/8) | 31.1 | 37.7 (26/69) |
| CONCHv1.5 | r₁ | Moffitt Cancer Center | 18 | 756 | 33.1 | 0.851 | 2.9 | 13.6 (3/22) | 7.9 | 15.0 (9/60) |
| CONCHv1.5 | r₁ | Roswell Park | 9 | 972 | 28.2 | 0.860 | 12.2 | 2.5 (3/119) | 29.5 | 5.2 (15/287) |
| CONCHv1.5 | r₁ | UCSF | 9 | 495 | 32.3 | 0.783 | 8.3 | 4.9 (2/41) | 17.2 | 8.2 (7/85) |
| CONCHv1.5 | r₁ | UNC | 9 | 981 | 30.3 | 0.792 | 7.4 | 2.7 (2/73) | 14.8 | 7.6 (11/145) |
| CONCHv1.5 | r₁ | University Health Network | 9 | 180 | 16.7 | 0.994 | 10.6 | 0.0 (0/19) | 31.1 | 14.3 (8/56) |
| CONCHv1.5 | r₁ | University of Florida | 9 | 180 | 44.4 | 0.917 | 3.3 | 16.7 (1/6) | 22.8 | 29.3 (12/41) |
| CONCHv1.5 | r₁ | University of Miami | 6 | 120 | 8.3 | 0.683 | 4.2 | 0.0 (0/5) | 15.0 | 0.0 (0/18) |
| CONCHv1.5 | r₁ | University of Pittsburgh | 6 | 1842 | 22.5 | 0.739 | 11.7 | 3.7 (8/216) | 32.0 | 10.2 (60/590) |
| CONCHv1.5 | r₁ | Washington University | 6 | 120 | 8.3 | 0.842 | 18.3 | 0.0 (0/22) | 42.5 | 0.0 (0/51) |
| CONCHv1.5 | r₁ | all Group B | 30 | 10128 | 25.7 | 0.748 | 8.4 | 5.6 (47/846) | 21.6 | 13.9 (305/2188) |

- **Barretos Cancer Hospital** (Brazil) is in Group B in 6 splits. Its pooled AUROC is 0.537, and at α = 20% it contributes 79 of the 305 errors among answered queries, with 77.5% risk among its own answered queries.
- **What the reviewer found:** its queries are mostly CESC / ESCA / STAD / BLCA, and the wrong votes cluster there. When Barretos is in Group B, the archive holds fewer of those diagnoses, so this is likely **case mix as well as site shift**.
- **The other hospitals:** 12 of the other 16 Group B hospitals stay at or below 15% risk at α = 20%.
- **ResNet-50 (r₃):** answers almost nothing at the frozen thresholds anywhere.

### Closed-set check (`figures/out/stage2_main_closed_set.md`)


| Encoder | Level | Top-1 macro-F1, seen | Top-1 macro-F1, unseen | Top-5 macro-F1, seen | Top-5 macro-F1, unseen | Top-5 accuracy, seen | Top-5 accuracy, unseen |
|---|---|---|---|---|---|---|---|
| CONCHv1.5 | far | 0.706 [0.675, 0.727] | 0.639 [0.608, 0.665] | 0.730 [0.697, 0.752] | 0.695 [0.665, 0.719] | 0.818 [0.798, 0.839] | 0.728 [0.700, 0.758] |
| CONCHv1.5 | near | 0.775 [0.745, 0.790] | 0.741 [0.713, 0.760] | 0.783 [0.754, 0.801] | 0.758 [0.733, 0.776] | 0.850 [0.830, 0.869] | 0.787 [0.766, 0.810] |
| CONCHv1.5 | very_near | 0.759 [0.731, 0.778] | 0.728 [0.700, 0.746] | 0.779 [0.752, 0.799] | 0.772 [0.745, 0.790] | 0.836 [0.813, 0.856] | 0.787 [0.762, 0.811] |
| ResNet-50 | far | 0.460 [0.426, 0.479] | 0.352 [0.324, 0.370] | 0.501 [0.465, 0.522] | 0.382 [0.354, 0.399] | 0.568 [0.543, 0.595] | 0.392 [0.362, 0.421] |
| ResNet-50 | near | 0.548 [0.513, 0.565] | 0.401 [0.371, 0.420] | 0.562 [0.527, 0.578] | 0.437 [0.406, 0.455] | 0.625 [0.602, 0.649] | 0.458 [0.431, 0.485] |
| ResNet-50 | very_near | 0.486 [0.451, 0.504] | 0.361 [0.331, 0.381] | 0.515 [0.480, 0.533] | 0.380 [0.352, 0.396] | 0.576 [0.549, 0.600] | 0.388 [0.362, 0.415] |

- **CONCHv1.5:** top-5 accuracy drops 5–9 points (far 0.818 → 0.728) and top-5 macro-F1 drops 1–4 points.
- **ResNet-50:** both drop 12–19 points.
- **Stage 3 baseline:** this is the closed-set loss a Stage 3 repair would have to recover (RQ3: "≤ 2 points closed-set loss").

### H6: encoder robustness (`figures/out/stage2_h6.md`, ΔAUROC rows, v2.3 splits)

| Comparison | Level | Score | Quantity | CONCHv1.5 | ResNet-50 | CONCHv1.5 − ResNet-50 [95% CI] | Wilcoxon p | Note |
|---|---|---|---|---|---|---|---|---|
| v2.3 splits | far | r₁ | ΔAUROC | -0.018 | +0.141 | -0.159 [-0.196, -0.118] | 0.0195 |  |
| v2.3 splits | far | r₂ | ΔAUROC | +0.044 | +0.026 | 0.018 [-0.022, 0.059] | 1.0000 |  |
| v2.3 splits | far | r₃ | ΔAUROC | +0.036 | +0.065 | -0.029 [-0.063, 0.005] | 0.2324 |  |
| v2.3 splits | far | Mahalanobis gate | ΔAUROC | +0.039 | +0.132 | -0.093 [-0.123, -0.064] | 0.0020 |  |
| v2.3 splits | near | r₁ | ΔAUROC | +0.048 | +0.002 | 0.045 [0.010, 0.086] | 0.1055 |  |
| v2.3 splits | near | r₂ | ΔAUROC | +0.041 | +0.056 | -0.015 [-0.050, 0.021] | 0.4922 |  |
| v2.3 splits | near | r₃ | ΔAUROC | +0.044 | +0.078 | -0.034 [-0.065, -0.001] | 0.1934 |  |
| v2.3 splits | near | Mahalanobis gate | ΔAUROC | +0.067 | +0.028 | 0.039 [0.007, 0.076] | 0.0840 |  |
| v2.3 splits | very_near | r₁ | ΔAUROC | +0.059 | +0.067 | -0.008 [-0.048, 0.032] | 0.8457 |  |
| v2.3 splits | very_near | r₂ | ΔAUROC | +0.071 | +0.080 | -0.009 [-0.045, 0.026] | 0.9219 |  |
| v2.3 splits | very_near | r₃ | ΔAUROC | +0.009 | +0.042 | -0.033 [-0.067, 0.003] | 0.4922 |  |
| v2.3 splits | very_near | Mahalanobis gate | ΔAUROC | -0.028 | -0.012 | -0.016 [-0.040, 0.008] | 0.2754 |  |

**H6 is mixed:**
- **Where CONCHv1.5 is clearly more robust:** far r₁, CONCHv1.5 ΔAUROC −0.018 vs ResNet-50 +0.141; difference −0.159 [−0.196, −0.118], Wilcoxon p = 0.02. The Mahalanobis gate at far is the same.
- **Where CONCHv1.5 drops more:** near r₁, +0.048 vs +0.002, difference +0.045 [0.010, 0.086], but Wilcoxon p = 0.11.
- **Elsewhere:** the differences are small and not significant.
- **Level-2 change:** the frozen-threshold coverage drop cannot be compared, because ResNet-50 certifies (almost) no seed. Those rows are marked in `stage2_h6.md`.
- **Comparability caveat:** ResNet-50's seen AUROC is close to chance (r₁ 0.53–0.63), so its ΔAUROC is not on the same footing as CONCHv1.5's (reviewer S3; open question 5).

### Confound-free check: TCGA 4x4 design (`figures/out/stage2_tcga4x4_rq2_decision.md`, r₁ / r₃ rows)

| Encoder | Level | Score | ΔAUROC [95% CI] | Wilcoxon p | AUROC drop | Unseen risk, risk-controlled | Degradation declared (§13) |
|---|---|---|---|---|---|---|---|
| CONCHv1.5 | ho_BRCA | r₁ | 0.173 [-0.008, 0.359] | 0.0020 | no | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | no |
| CONCHv1.5 | ho_BRCA | r₃ | 0.014 [-0.056, 0.085] | 0.5566 | no | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not above α [0/8 seeds > α] | no |
| CONCHv1.5 | ho_COAD | r₁ | -0.010 [-0.052, 0.039] | 0.1309 | no | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not above α [0/3 seeds > α] | no |
| CONCHv1.5 | ho_COAD | r₃ | 0.069 [-0.055, 0.201] | 0.1309 | no | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not above α [0/1 seeds > α] (few seeds) | no |
| CONCHv1.5 | ho_LUAD | r₁ | 0.037 [-0.095, 0.185] | 0.0273 | no | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not above α [0/3 seeds > α] | no |
| CONCHv1.5 | ho_LUAD | r₃ | 0.140 [0.013, 0.265] | 0.0039 | yes | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | yes |
| CONCHv1.5 | ho_LUSC | r₁ | 0.130 [0.005, 0.264] | 0.0020 | yes | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not above α [0/4 seeds > α] | yes |
| CONCHv1.5 | ho_LUSC | r₃ | -0.104 [-0.204, 0.005] | 0.0059 | no | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | no |
| ResNet-50 | ho_BRCA | r₁ | 0.119 [-0.038, 0.288] | 0.0020 | no | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | no |
| ResNet-50 | ho_BRCA | r₃ | 0.145 [0.040, 0.251] | 0.0020 | yes | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | yes |
| ResNet-50 | ho_COAD | r₁ | 0.115 [0.003, 0.246] | 0.0020 | yes | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | yes |
| ResNet-50 | ho_COAD | r₃ | 0.026 [-0.083, 0.147] | 0.2754 | no | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | no |
| ResNet-50 | ho_LUAD | r₁ | -0.068 [-0.230, 0.101] | 0.0039 | no | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | no |
| ResNet-50 | ho_LUAD | r₃ | 0.010 [-0.098, 0.124] | 0.6250 | no | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | no |
| ResNet-50 | ho_LUSC | r₁ | 0.010 [-0.156, 0.171] | 0.5566 | no | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | no |
| ResNet-50 | ho_LUSC | r₃ | 0.038 [-0.074, 0.170] | 0.3750 | no | α=0.05: not certifiable; α=0.1: not certifiable; α=0.2: not certifiable | no |

**What the 4x4 design shows:**
- **Mapping to difficulty levels:** ho_LUAD and ho_LUSC ≈ very-near; ho_COAD ≈ near; ho_BRCA has no histological group.
- **Degradation declared:**
  - CONCHv1.5: ho_LUSC r₁ (+0.130 [0.005, 0.264]) and ho_LUAD r₃ (+0.140).
  - ResNet-50: ho_BRCA r₃ and ho_COAD r₁.
  - Many other cells have large point drops but wide CIs (e.g. CONCHv1.5 ho_BRCA r₁ +0.173 [−0.008, 0.359]).
- **Direction:** the drops point the same way as the main design. With only 80 Group B patients (20 no-match), the check is weak.
- **GPCC + JHU sensitivity check:** see `figures/out/stage2_tcga4x4_gpcc_jhu_rq2_decision.md`. It has 40 patients and 10 no-match per split; its point drops are similar and its CIs wider.
- **Wilcoxon p-values in the 4x4 design cannot be interpreted.** Group B is the same 80 patients in every seed, so the seeds are not independent repetitions.

### RQ1 rule part (§13 v2.4), patient track (rows of `figures/out/rq1_rule.md`, CONCHv1.5, α = 10% and 20%)

| Track | Encoder | Level | Score | α | RC: seeds answering | RC: risk > α | RC coverage (%) | HS: seeds answering | HS: risk > α | HS coverage (%) | Rule met |
|---|---|---|---|---|---|---|---|---|---|---|---|
| patient (v2.3 splits) | CONCHv1.5 | far | r₁ | 0.1 | 3 | 0 | 3.6 | 6 | 3 | 9.8 | yes |
| patient (v2.3 splits) | CONCHv1.5 | far | r₁ | 0.2 | 6 | 0 | 11.0 | 10 | 7 | 23.5 | yes |
| patient (v2.3 splits) | CONCHv1.5 | far | r₂ | 0.1 | 0 | 0 | 0.0 | 1 | 1 | 2.2 | not certifiable |
| patient (v2.3 splits) | CONCHv1.5 | far | r₂ | 0.2 | 1 | 0 | 2.4 | 3 | 2 | 7.2 | yes |
| patient (v2.3 splits) | CONCHv1.5 | far | r₃ | 0.1 | 2 | 0 | 6.6 | 10 | 2 | 28.7 | yes |
| patient (v2.3 splits) | CONCHv1.5 | far | r₃ | 0.2 | 10 | 0 | 33.4 | 10 | 0 | 42.1 | holds, no advantage over HS |
| patient (v2.3 splits) | CONCHv1.5 | near | r₁ | 0.1 | 7 | 0 | 11.8 | 10 | 5 | 21.9 | yes |
| patient (v2.3 splits) | CONCHv1.5 | near | r₁ | 0.2 | 10 | 1 | 26.1 | 10 | 4 | 31.1 | no |
| patient (v2.3 splits) | CONCHv1.5 | near | r₂ | 0.1 | 3 | 0 | 5.1 | 9 | 2 | 17.5 | yes |
| patient (v2.3 splits) | CONCHv1.5 | near | r₂ | 0.2 | 9 | 1 | 20.0 | 10 | 4 | 28.2 | no |
| patient (v2.3 splits) | CONCHv1.5 | near | r₃ | 0.1 | 0 | 0 | 0.0 | 4 | 1 | 13.5 | not certifiable |
| patient (v2.3 splits) | CONCHv1.5 | near | r₃ | 0.2 | 8 | 0 | 27.2 | 9 | 0 | 30.7 | holds, no advantage over HS |
| patient (v2.3 splits) | CONCHv1.5 | very_near | r₁ | 0.1 | 3 | 0 | 3.7 | 9 | 2 | 14.8 | yes |
| patient (v2.3 splits) | CONCHv1.5 | very_near | r₁ | 0.2 | 9 | 0 | 16.4 | 10 | 3 | 24.7 | yes |
| patient (v2.3 splits) | CONCHv1.5 | very_near | r₂ | 0.1 | 0 | 0 | 0.0 | 2 | 2 | 3.3 | not certifiable |
| patient (v2.3 splits) | CONCHv1.5 | very_near | r₂ | 0.2 | 2 | 0 | 3.7 | 4 | 2 | 12.2 | yes |
| patient (v2.3 splits) | CONCHv1.5 | very_near | r₃ | 0.1 | 0 | 0 | 0.0 | 1 | 1 | 3.6 | not certifiable |
| patient (v2.3 splits) | CONCHv1.5 | very_near | r₃ | 0.2 | 1 | 0 | 3.6 | 5 | 2 | 20.4 | yes |

**RQ1 rule part:**
- **Where it is met:** the risk-controlled rule keeps seen-site test risk ≤ α in every answering seed at most CONCHv1.5 settings, while the hand-set rule fails in 2–7 of 10 seeds (e.g. far r₁, α = 20%: risk-controlled 0/6, hand-set 7/10).
- **Not met with one failure:** near r₁ (risk-controlled 1/10 vs hand-set 4/10) and r₂ (1/9 vs 4/10) at α = 20%. §13 v2.4 requires ≤ δ failures, and with ≤ 10 seeds that means zero (open question 1).
- **Ties** are labelled "holds, no advantage over HS", e.g. far r₃ at α = 20%, 0/10 for both rules.
- **Full table:** includes ResNet-50 and the tile and same-split tracks.

## Plausibility
- **`plausibility.json`:** 0 flags in all four Stage 2 folders and in the rerun M2 / M2b summaries.
- **ResNet-50 r₁ far, unseen AUROC below chance** (0.394; seen 0.535). ResNet-50's r₁ is near chance already at seen sites.
- **Unseen-site hospital-only AUROC is a trivial 0.5:** archive share is 0 for every Group B query. The per-track Stage 2 tables (`stage1_unseen_baselines.md`) still list it; ignore it there.
- **Per-split FNIR@FPIR 1%** in the per-track Stage 2 tables rests on about 0.6–1.8 no-match patients per split. Use the pooled values (`stage2_*_pooled_fnir.md`) only. For the 4x4 design even the pooled 1% value rests on the same 20 no-match patients repeated in each seed.
- **Unseen sites answer more at the same frozen threshold.** This is unexpected, but explained by the lower no-match share and by higher-scoring wrong votes (see above).

## Checks
- **Tests:** 122 passed in `pathorefusal:0.3.0`. New tests:
  - Stage 2 queries use the frozen thresholds, are Group B only, and their scores ignore query labels;
  - stored counts;
  - 4x4 split assertions;
  - two-sided Clopper–Pearson;
  - standardised risk;
  - per-split Stage 2 values on a hand-computed example;
  - RQ2 decision cases (AUROC only, risk only, not certifiable, few seeds);
  - RQ1 rule verdict (tie, 1 failure in 10, hand-set answering in no seed);
  - macro-F1 with `labels="true"`.
- **Frozen thresholds:** asserted equal to the committed Stage 1 thresholds in every one of the 60 main Stage 2 splits.
- **Earlier results unchanged:** the M2 / M2b per-split values and summary means / CIs were checked to be identical after the counts were added.
- **Figures:** `make figures` gives byte-identical output on rerun.
- **Methodology reviewer:**
  - PASS: items 1–10, 12, 14, 15, 17, 18, 20–22.
  - FAIL: 11 (missing tests for the new decision code), 13 (closed-set macro-F1 artefact), 16 and 19 (REPRODUCE / report not yet written).
  - The reviewer independently re-ran Stage 2, the 4x4 splits, RQ2 and the figures (all identical), and checked Group B labelling over all 30 splits.
  - **Blocking items I fixed:**
    - **B1:** closed-set macro-F1, via the `labels="true"` option and top-5 accuracy;
    - **B2:** the tests listed above;
    - **B3:** this report and REPRODUCE.md.
  - **Suggestions I implemented:**
    - **S1:** FPIR, wrong-vote rate and standardised risk;
    - **S2:** seed counts and a "few seeds" flag in the RQ2 decision table;
    - **S3:** "not comparable" marks in the H6 table;
    - **S5:** NaN-mask comparison in the recompute check;
    - **S6:** 4x4 split table;
    - **S7:** stated in the table caption;
    - the tie label in the RQ1 rule part.
  - **Not done:** the diagnosis-standardised ΔAUROC (S1), suppressing the trivial hospital-only AUROC and per-split FNIR@1% in the per-track Stage 2 tables (S4, noted above), renaming the `stage1_*` prefix of Stage 2 track tables, and shrinking `paper_numbers.json` (6.2 MB).

## Deviations from the methodology (and why)
1. **The risk part of the RQ2 rule** is applied to the risk-controlled rule only, and a CI above α at any α counts. That is my reading of §13 (open question 4).
2. **TCGA 4x4 design vs §8:**
   - 20 Group B no-match patients per split instead of ≥ 60;
   - Group B is the same 80 patients in every seed;
   - per-cell rounding gives 58/25/17% role shares instead of 60/20/20;
   - a calibration set of 60 patients makes α = 5% practically impossible.
   These follow from using PathoROB's published design (≈ 12 patients per centre × diagnosis cell). The 4x4 Wilcoxon p-values are not interpretable.
3. **Closed-set macro-F1 in Stage 2 uses the true-label set** (and accuracy) instead of the M2 union set, which would exaggerate the unseen drop. The M2 / M2b values are unchanged and keep the old definition; both are stored.
4. **Mahalanobis gate:** kept as a baseline row in the Stage 2 tables (not a main score).

## Open questions for review
1. **RQ1 rule part, ties and small numbers of seeds:**
   - Should a tie with the hand-set rule count as met?
   - With ≤ 10 seeds, "≥ 1 − δ of certified seeds" means zero failures. A procedure that exactly meets its guarantee fails that in about 40% of 10-seed runs (1 − 0.95¹⁰). Replace it with a binomial criterion (e.g. the Clopper–Pearson lower bound of the failure share above δ), or pool across levels?
2. **RQ2 inference:**
   - The patient bootstrap holds the drawn Group B hospitals fixed, and several "degradation" cells have Wilcoxon p > 0.05.
   - Should the decision also require Wilcoxon p < 0.05 (as RQ1 does), or should a hospital-cluster bootstrap be added as a sensitivity check?
3. **Confound reporting:** is the prevalence-standardised risk (plus FPIR and wrong-vote rate) acceptable as the main way to report the no-match-share confound, with the §13 rule kept as the primary decision? Should a diagnosis-standardised ΔAUROC be added for the case-mix part (Barretos)?
4. **§13 risk part:** confirm it refers to the risk-controlled rule, and that "CI above α at any α" is enough.
5. **H6 with a near-chance encoder:** ResNet-50's ΔAUROC starts from AUROC ≈ 0.53–0.66. Compare drops in (AUROC − 0.5) instead, or treat H6 as answered only once UNI2-h and Virchow2 exist (M3)?
6. **4x4 deviations:** accept them (item 2 above) and treat the 4x4 check as supportive only?

## Files changed
- **New:**
  - `scripts/{run_stage2_patient,rq2_stage2,make_splits_4x4,recompute_split_metrics}.py`
  - `configs/{m4a_stage2,m4a_tcga4x4}.yaml`
  - `figures/{primary_score,table_heldout_units,tables_stage2,table_stage2_hospitals,fig_stage2}.py`
  - `tests/test_stage2_decisions.py`
  - `results/{m4a_stage2,m4a_tcga4x4,splits_4x4}/`
  - this report
- **Changed:**
  - `src/refusal/{stage1,metrics}.py`
  - `figures/{figlib,table_rq1,table_splits,table_tile_vs_patient,fig_threshold_calibration,paper_numbers,make_all}.py`
  - `tests/{test_retrieval_patient,test_metrics,test_figures}.py`
  - `Makefile` (`stage1-counts`, `splits-4x4`, `stage2-patient`)
  - `configs/m4_tcga4x4.yaml` (marked superseded)
  - `REPRODUCE.md`
  - `results/{m2_stage1,m2b_stage1,m2b_stage1_v22splits}/`: `split_metrics.csv` and `summary.csv` gained the stored counts, with values otherwise unchanged
- **Unchanged:** `data/MANIFEST.yaml` (no new external files).

## M4a addendum (v2.5 follow-ups; post hoc checks fixed before any Stage 3 result was seen)
Code `d9e5c4e`, run from a clean clone (`results/m4a_stage2/rq2_posthoc/run.json`: `git_dirty: false`). Every number below is copied from the generated tables named in each item.

**Decisions applied**
- **RQ2 risk part (`stage2_main_rq2_decision.md`):** counted only with ≥ 3 certified seeds.
  - The one cell that fired before (CONCHv1.5 far r₃, α = 10%, 2 seeds) is now marked "few seeds, not counted".
  - The declared cells stay at **7 of 9 per encoder**, because that cell's AUROC drop is declared anyway.
  - No cell is now declared through the risk part.
- **RQ1 rule part (`rq1_rule.md`):** ties now count as not met, shown as "no (tie with HS)".
  - Patient track, CONCHv1.5: 3 such cells (far r₁ α = 5%; far r₃ and near r₃ at α = 20%).
  - CONCHv1.5 rule met: 2 / 5 / 5 cells at α = 5% / 10% / 20%.
- **Table cleanup:**
  - Stage 2 per-track tables are renamed `stage2_<track>_*` (were `stage1_unseen_*` and `stage1_tcga4x4_*`).
  - The trivial hospital-only AUROC and the per-split FNIR@FPIR 1% are dropped from them.
  - `paper_numbers.json`: 3,264 quoted numbers (0.65 MB, was 6.2 MB). The full set of 32,272 is in `paper_numbers_full.json.gz`.

**RQ1 rule part, pooled (`rq1_rule_pooled.md`, post hoc).** Patient track (v2.3 splits), CONCHv1.5, share of runs with test risk > α:

| α | Risk-controlled | Hand-set | Fisher p |
|---|---|---|---|
| 10% | 0/18 [0.000, 0.185] | 19/52 [0.236, 0.510] | 0.0016 |
| 20% | 2/56 = 0.036 [0.004, 0.123] | 24/71 = 0.338 | < 0.0001 |

- **Consistent with the guarantee:** the risk-controlled failure share is consistent with ≤ δ = 5% in every pooled cell.
- **ResNet-50:** certifies too rarely for a comparison.

**RQ2 sensitivity checks (`stage2_main_rq2_sensitivity.md`, `stage2_main_loho.md`, post hoc).** Cells declared degraded, of the 9 r-score cells per encoder:

| Version | CONCHv1.5 | ResNet-50 |
|---|---|---|
| Primary (v2.4 rule, ≥ 3 seeds) | 7 | 7 |
| + Wilcoxon p < 0.05 for the AUROC part | 2 | 6 |
| Hospital-cluster bootstrap | **0** | 4 |
| Without Barretos Cancer Hospital | 6 | 7 |
| Diagnosis-standardised ΔAUROC, CI > 0 | 2 | 6 |

- **Hospital-cluster bootstrap:** resampling the Group B hospitals widens every CONCHv1.5 CI to include 0 (e.g. near r₁ +0.048 [−0.025, 0.107]).
  - The CONCHv1.5 drop is consistent in direction but not stable across which hospitals are unseen.
  - ResNet-50's far r₁ / r₃ and near r₃ drops survive it.
- **Barretos is not the driver:** removing it leaves the CONCHv1.5 drops in place (6 of 9 cells).
- **Leave-one-hospital-out:** the sign of ΔAUROC holds for every hospital in all r-score cells except CONCHv1.5 far r₁, CONCHv1.5 very_near r₃ and ResNet-50 near r₁. All three are already non-significant and can cross 0.
- **Diagnosis-standardised ΔAUROC:** at CONCHv1.5 very_near r₁ it shrinks from +0.059 to +0.024 [−0.003, 0.054]. Part of that drop is case mix.
  - Near r₁ is unaffected: +0.052 [0.028, 0.079].
  - Every unseen diagnosis also occurs on the seen side, so the weights cover all unseen queries (support share 1.0).
- **Prevalence-standardised risk–coverage (`stage2_risk_coverage.png`, now the main version; raw in `stage2_risk_coverage_raw.png`):**
  - With unseen queries reweighted to the seen no-match share, the unseen curves lie on or above the seen ones at every level.
  - The earlier "unseen below seen" picture came from the no-match share alone.

**What this changes for RQ2:**
- The pre-registered decision stands (7 of 9 per encoder).
- The CONCHv1.5 AUROC drop is small (0.04–0.07) and depends on which hospitals are unseen. With the hospital-cluster bootstrap it is not significant.
- ResNet-50's drop at far is robust to every check.
- The risk picture is unchanged: risk is higher at unseen sites once standardised, but no α-level cell crosses α with ≥ 3 certified seeds.

**New open question (addendum):**
- Should the hospital-cluster bootstrap become the primary CI for any future cross-site claim, given that hospitals, not patients, are the unit of the shift? Currently it is post hoc.
