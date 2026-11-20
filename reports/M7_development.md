# M7 development — new refusal scores (supplement)

**Date:** 2026-11-20 · **Commit:** see `git log` ("M7 development") · **Machine:** laptop, CPU only (Docker `pathorefusal:0.3.0`)

Development step of methodology v2.10 §15b (step 2). It **only checks that each candidate works**: distributions, runtime, no degenerate values. No definition was changed and no decision is made on these data. The evaluation (seeds 200–209) is pre-registered in `configs/m7_scores.yaml` and run once, after this report.

## What was done
- **Three candidates implemented exactly as defined in §15b v2.10** (`src/refusal/m7_scores.py`), on the patient track, for all four encoders:
  - **TC (tile consensus):** the share of the query patient's tiles whose single nearest archive tile carries the voted diagnosis d̂. The nearest archive tile of a tile is read from the tile × patient best-match matrix that also gives the patient similarity (§3b).
  - **r₄ (site-diverse agreement):** archive patients are ranked by patient similarity, and only the best-ranked patient of each archive hospital is kept. r₄ is the share of the top 5 such patients (5 distinct hospitals) with d̂. d̂ is unchanged.
  - **CN (class-normalised closeness):** the percentile of the query's S₁ among the archive leave-one-patient-out S₁ values of archive patients with diagnosis d̂.
- **Wired into the existing Stage 1/2 code** through an optional hook in `refusal.stage1.run_split_patient` (`m7=`). With the hook off, everything is byte-identical to before (all earlier tests pass). Each candidate gets its own label-free grid (archive LOPO quantiles + −∞) and the §6 rules, exactly like r₁–r₃.
- **Implementation choices, all forced by the definitions or by CLAUDE.md rule 5. None is a tunable parameter.**
  - **Leave-one-patient-out for archive scores** (the threshold grid): the archive patient itself is excluded everywhere. That covers its tiles' nearest tiles (TC), the hospital ranking (r₄) and the CN reference set. Without this, an archive patient's own diagnosis would enter its own score.
  - **CN percentile** = weak empirical CDF #{v ≤ S₁}/#{v}: 0 below every reference value, 1 at or above the largest.
  - **Ties** go to the lowest archive column, the same convention as `search_patients`.
- **Unit tests** (`tests/test_m7_scores.py`, hand-computed):
  - TC with tiles split between two diagnoses (3/5 vs 2/5), with leave-one-out exclusion and ties;
  - r₄ when the top patients share one hospital (ordinary r₃ = 3/5, r₄ = 2/5), independent of column order, and it fails with fewer than 5 hospitals;
  - CN at the percentile edges (0, 0.25, 0.5, 1, 1), its leave-one-out version, and the empty-reference error;
  - the tile × patient matrix against brute force and against `patient_similarity`;
  - permutation test: permuting the labels of the seen- and unseen-site test patients changes no candidate score and no threshold;
  - the decision rule (parts, Holm, sign test) and the new-split check.
- **Development splits:** seeds 100–109, all three levels, from the same v2.3 generator and parameters (`configs/m7_dev_splits.yaml` differs from `configs/m2b_splits.yaml` only in seeds and output folder).
  - `scripts/run_m7.py` asserts that the seeds are not used in `results/splits_v23/`, and that no development split has the same patient roles as any seed 0–9 split of its level (300 pairs compared).
  - Group B was redrawn for seeds 100, 101 and 109 (the v2.3 §8 rule).
  - Seed 108 has a single Group B hospital (University of Pittsburgh, 307 patients). The generator allows this, since Group B only has to hold ≥ 15% of patients. In the hospital-cluster bootstrap this seed drops out of every replicate in which that hospital draws 0.
- **Development run** (`make m7-dev`): seen-site (Group A test) and unseen-site (Group B) queries, the three candidates plus r₁/r₂/r₃, four encoders × 30 splits.

## Commands run
```
make m7-dev     # splits (seeds 100-109) -> results/m7/splits_dev/; scripts/run_m7.py per encoder -> results/m7/dev/;
                # figures/table_m7_dev.py -> figures/out/m7_dev_*
make test       # 169 passed
```

## Key numbers (from `figures/out/m7_dev_*`)
| Check (`m7_dev_checks`) | TC | r₄ | CN |
|---|---|---|---|
| Non-finite values / outside [0, 1] | 0 / 0 | 0 / 0 | 0 / 0 |
| Splits where the score is constant over all queries (of 240 encoder × site × split) | 0 | 0 | 0 |
| Smallest label-free grid (points incl. −∞) | 27 | 6 | 96 |
| **Verdict** | **works** | **works** | **works** |

- **Distributions** (`m7_dev_distributions`):
  - TC takes about 31 distinct values per split (k/30 tiles), r₄ 6 (k/5), and CN about 160–225.
  - The share of queries at exactly 1 is highest for TC with UNI2-h (0.26 seen) and Virchow2 (0.20 seen); r₄ is at about 0.16 for the three foundation models. No candidate piles up at a single value.
  - r₄ has the coarsest grid (6–8 points), the same granularity as r₃. That is inherent to a share of 5 patients, not a defect.
- **Runtime** (`m7_dev_runtime`), per split on the CPU (about 1,256 queries plus about 766 archive leave-one-out queries):
  - TC 0.10 s, r₄ 0.14–0.15 s, CN 0.01 s.
  - The tile × patient matrix is computed once per encoder: 25–46 s, about as long as the patient similarity. Its per-patient median reproduces the patient similarity on the checked patients (every 97th, 21 of 2022 per encoder; max |difference| = 0).
- **Descriptive signal** (`m7_dev_signal`, point means over 10 development seeds; not a comparison):
  - TC is close to or better than the primary score at the near level for CONCHv1.5 and Virchow2 (CONCHv1.5 near seen: AURC 0.262 vs r₁ 0.289; certified at α = 10% in 8/10 vs 5/10 seeds).
  - TC has lower AURC than r₃ for ResNet-50 at every level and site, is worse at far for CONCHv1.5 and UNI2-h, and about equal to r₃ for Virchow2 at far.
  - CN is never certified at α = 10% in any development split.
- **Observation on CN (not a defect)** (`m7_dev_top_decile`, error rate among each split's 10% most confident queries vs the rest):
  - CN's most confident queries still carry many errors. CONCHv1.5 seen: CN 0.329 vs 0.566 for the rest, against r₁ 0.040 vs 0.598.
  - For the foundation models CN ranks in the right direction. For ResNet-50 at unseen sites it is inverted (0.724 vs 0.683).
  - By construction CN discards absolute closeness: a query far from everything can still be at the top of its voted diagnosis's distribution. This is the known Trust-Score-style behaviour, and CN stays in as the established baseline (§15b).
  - TC and r₄ have low top-decile error rates (0.08–0.16) for the foundation models, but not below the primary score's, except for Virchow2 at seen sites (TC 0.131, r₄ 0.126 vs r₃ 0.164).
- Figure: `m7_dev_histograms` (candidate scores by query outcome: correct match / wrong vote / no-match, seen sites).

## Checks
- Tests: 169 passed (`make test`), including 10 new M7 tests and 1 new metric test (weighted AURC).
- Leakage: splits from the unchanged v2.3 generator, with `check_split` assertions; the new-split check is in `run_m7.py`; candidates use only archive data and d̂ (permutation test).
- Existing outputs unchanged: with the hook off, all Stage 1–3 code paths are identical. `rq1_rule_pooled_errors` and the other cluster-variant tables changed only in their sidecars. `cluster_variants_rq2` gained the v2.10 B2 column ("not comparable across archives" on the 12 Mahalanobis-gate rows).
- Reviewer subagent: see the section below.

## Deviations from the methodology (and why)
- None in the candidate definitions. The leave-one-out exclusion, the CN percentile convention and the tie rule are stated above as implementation details. Each is the only choice consistent with §6 step 2 (archive leave-one-patient-out grid) and CLAUDE.md rule 5.
- **The decision rule had to be made operational** in `configs/m7_scores.yaml` (pre-registration, before any evaluation split is drawn). §15b step 5 attaches "Wilcoxon p < 0.05 and bootstrap CI excluding 0" to both AURC and "more certified seeds".
  - **AURC part:** per-seed ΔAURC; Wilcoxon over 10 seeds and a two-sided bootstrap p, both Holm-adjusted over the candidates. It passes if ΔAURC < 0 and both adjusted p < 0.05.
  - **Certified part:** a strict count comparison (candidate certified at α = 10% in more seeds than the primary score), without a test. Certification is decided on the Group A calibration set, so it is identical at seen and unseen sites. With 10 seeds a test on certified counts could pass only with ≥ 6 discordant seeds, all in one direction. An exact sign test is reported as descriptive.
  - Listed as open question C1.

## Open questions (C1, C3, C4 decided by the PI before the pre-registration commit)
Following CLAUDE.md ("if the methodology is unclear, stop and ask"), I stopped before the pre-registration commit because C1, C3 and C4 change the pre-registered analysis. **Decisions (2026-11-20, before any evaluation split was drawn):**
- **C1 → (c) "certified and holds" at unseen sites.** Seen sites: seeds certified on the Group A calibration set. Unseen sites: certified seeds whose frozen threshold answers ≥ 1 Group B patient with test risk ≤ α.
  - My addition, stated in the pre-registration: a threshold that refuses every Group B patient does not count, because it gives no evidence that the guarantee holds.
- **C3 → (a)** each tissue broker counts as one archive site in r₄ (as implemented; no rerun).
- **C4 → both:** per candidate, plus pooled over the three candidates.

The original questions:
- **C1. "More certified seeds" part of the decision rule.** Draft: a strict count from Group A certification (risk-controlled, α = 10%), with an exact sign test reported as descriptive.
  - Certification depends only on the calibration set, so this part is identical at seen and unseen sites. At unseen sites it says nothing about whether the certified threshold still holds at Group B.
  - Where the primary score certifies 0/10 (ResNet-50 in development, for every score), every candidate is "not better" unless it certifies at least once.
  - Alternatives: (a) keep the draft; (b) require a sign test p < 0.05 (needs ≥ 6 discordant seeds, all in one direction); (c) at unseen sites, count only certified seeds whose Group B test risk is ≤ α.
- **C2.** Seed 108 has a single Group B hospital, a legitimate output of the generator. In the hospital-cluster bootstrap it drops out whenever that hospital draws 0 (about 37% of replicates; the committed v2.6 convention, reported as `replicates_with_seed_left_out`). Evaluation seeds may contain such a seed too. No change is proposed.
- **C3. r₄ and tissue brokers.** §15b says "archive hospital"; §2 says brokers (Asterand, ILSBio, Cureline, IGC) "are not hospitals" but may be in Group A. Every development archive contains all 4.
  - Implemented: each canonical archive site, brokers included, counts as one "hospital", as in the split files' `hospital` column.
  - Alternatives: (a) keep this; (b1) every broker patient counts as its own site; (b2) broker patients are left out of r₄'s ranking.
  - (b1) or (b2) changes r₄, and the development run for r₄ would be repeated.
- **C4. Guarantee check for the candidates:** per candidate (draft), or pooled over the three candidates (the v2.8 analogue, which pooled r₁/r₂/r₃)?
- **C5 (recorded, no decision needed).** For the AURC part, the decisive bootstrap quantity is the Holm-adjusted two-sided bootstrap p (`bootstrap_p_two_sided`); the percentile CI is shown for reading only. The two can differ at the boundary (reviewer, development example: CI [−0.056, −0.0008], p = 0.053).

## Reviewer subagent (methodology-reviewer) on the development step
- **Passed:**
  - candidate definitions and rule 5, including the leave-one-out grid scores;
  - thresholds (own label-free grid, Group A calibration, frozen for Group B);
  - development splits (same generator, asserted new, leakage checks in place);
  - hook off leaves outputs unchanged;
  - `m7_decide.py` matches the draft rule; an end-to-end dry run of it on the development outputs (scratch copy) worked.
- **Blocking for the pre-registration (not for development):**
  - P1: the "CI excludes 0" and "bootstrap p < level" wording was not equivalent. Fixed: the config and table now name the Holm-adjusted bootstrap p as decisive (C5).
  - P2: broker handling in r₄ is undecided (C3).
  - P3: the certified-part reading must be signed off (C1).
- **Should-fix, applied:**
  - S1: the CN top-decile numbers now come from a generated table, `m7_dev_top_decile`.
  - S2: the distribution wording is corrected.
  - S3: the patient-similarity check is described as covering every 97th patient, and the B2 column is mentioned.
  - S4: `run_m7.py` and `m7_decide.py` refuse `phase: eval` on a dirty tree. The development results are regenerated from the committed code (see the commit message).
  - S5: the config spells out the Wilcoxon settings, raw AURC, and no correction across cells.
  - S6: `m7_decide.py` asserts the primary scores against `configs/m4b_stage3.yaml`.
  - S7: the guarantee check follows the config (sites, rules, pooling), and the table note derives the primary scores from the config.
  - S8: `configs/m7_eval_splits.yaml` goes into the pre-registration commit with `m7_scores.yaml`.

## Files changed
- `src/refusal/m7_scores.py` (new), `src/refusal/stage1.py` (optional `m7` hook), `src/refusal/metrics.py` (`aurc_weighted_many`)
- `scripts/run_m7.py`, `scripts/m7_decide.py` (new); `configs/m7_dev_splits.yaml`, `configs/m7_dev.yaml` (new); `configs/m7_scores.yaml`, `configs/m7_eval_splits.yaml` drafted, not committed
- `figures/table_m7_dev.py` (new); `figures/table_m7.py` (new; evaluation tables, used after the evaluation run); `figures/table_rq1_guarantee.py` (`run_counts` takes the scores and levels)
- `figures/table_cluster_variants.py`: v2.10 B2, Mahalanobis-gate rows of the pooled variant marked "not comparable across archives"
- `tests/test_m7_scores.py` (new), `tests/test_metrics.py`, `tests/test_figures.py`; `Makefile` (`m7-dev`, `m7-eval`)
- `results/m7/splits_dev/`, `results/m7/dev/`, `figures/out/m7_dev_*`, `figures/out/cluster_variants_rq2.*`
