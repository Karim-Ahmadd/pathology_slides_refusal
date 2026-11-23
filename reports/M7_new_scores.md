# M7 — new refusal scores (exploratory)

**Date:** 2026-11-20 · **Pre-registration commit:** `6b1a0d2` ("M7 pre-registration") · **Evaluation run at:** `6b1a0d2`, clean tree (`git_dirty: false` in every `results/m7/eval/**/run.json`) · **Machine:** laptop, CPU only (Docker `pathorefusal:0.3.0`)

**Exploratory section** (methodology v2.10 §15b), reported whatever the outcome. The main results (r₁/r₂/r₃, Stages 1–3) are unchanged. Development is in `reports/M7_development.md` (supplement).

## What was done
1. **Candidates** TC (tile consensus), r₄ (site-diverse agreement) and CN (class-normalised closeness), exactly as defined in §15b v2.10 (`src/refusal/m7_scores.py`). They were checked on development seeds 100–109; all three worked, so none was dropped.
2. **Pre-registration** (`configs/m7_scores.yaml`, `configs/m7_eval_splits.yaml`) was committed on its own as `6b1a0d2`, before any evaluation split was drawn. It records:
   - the candidates and the evaluation seeds (200–209);
   - α ∈ {5, 10, 20%} and the §6 rules;
   - the decision rule, with the PI decisions C1 / C3 / C4 (taken before the commit);
   - the comparison with each encoder's primary score (CONCHv1.5 / UNI2-h r₁, ResNet-50 / Virchow2 r₃), the bootstrap and the guarantee check.
3. **Evaluation, once** (`make m7-eval`):
   - Splits for seeds 200–209 were drawn from the same v2.3 generator, all three levels. `run_m7.py` asserted that they differ from seeds 0–9 and 100–109 (600 split pairs compared).
   - Stage 1 (seen sites) and Stage 2 (unseen sites, frozen thresholds) were run for the candidates and r₁–r₃ on the same splits, for all four encoders.
   - Then `m7_decide.py` applied the decision rule, and `figures/table_m7.py` built the tables, figures and guarantee check.
   - `run_m7.py` and `m7_decide.py` refuse `phase: eval` on a dirty tree.
4. **Decision rule** (as pre-registered), per encoder × level × site, each candidate vs the primary score:
   - **AURC part:** mean per-seed ΔAURC < 0, with the Holm-adjusted Wilcoxon p < 0.05 and the Holm-adjusted two-sided bootstrap p < 0.05. Holm runs over the 3 candidates. The bootstrap is the patient bootstrap at seen sites and the hospital-cluster bootstrap at unseen sites.
   - **Certified part:** the candidate has strictly more counted seeds at α = 10% (risk-controlled). A seed counts at seen sites if its threshold is certified. At unseen sites it counts only if it is certified and its frozen threshold answers ≥ 1 Group B patient with risk ≤ α (C1).
   - **"Better"** = better at seen AND at unseen sites.

## Commands run
```
git commit "M7 pre-registration"        # 6b1a0d2, configs/m7_scores.yaml + configs/m7_eval_splits.yaml only
make m7-eval                            # splits -> results/m7/splits_eval/; run_m7.py x 4 encoders -> results/m7/eval/;
                                        # m7_decide.py -> results/m7/eval/decision/; figures/table_m7.py (~25 min CPU)
make paper-numbers                      # adds the m7.* keys (300); every other key unchanged
make test                               # 170 passed
```

## Key numbers (from `figures/out/m7_*`, `paper_numbers.json` keys `m7.*`)
**Decision (`m7_decisions`): 1 of 36 encoder × level × candidate cells is "better": TC vs r₃ for Virchow2 at the near level.**

| Virchow2, near (`m7_scores`, `m7_comparisons`) | Seen sites | Unseen sites |
|---|---|---|
| AURC r₃ (primary) → TC [CI] | 0.320 [0.298, 0.344] → 0.273 [0.252, 0.299] | 0.227 [0.164, 0.400] → 0.200 [0.143, 0.362] |
| ΔAURC TC − r₃ [CI]; seeds lower | −0.047 [−0.055, −0.038]; 10/10 | −0.027 [−0.054, −0.002]; 7/10 |
| Holm p: Wilcoxon / bootstrap | 0.006 / 0.006 | 0.027 / 0.030 |
| Counted certified seeds at α = 10%, TC / r₃ | 4 / 1 | 4 / 1 |
| Test coverage at α = 10%, TC / r₃ (mean over seeds) | 0.095 / 0.033 | 0.128 / 0.037 |

- **Context** (reviewer):
  - It is 1 of 36 cells, with no correction across cells (exploratory section).
  - The unseen-site part passes with moderate margins: Holm p 0.027–0.030, CI upper end −0.002. TC's Holm p equals its raw p there because the other two candidates were rejected in the worse direction (valid Holm over two-sided nulls).
  - The gain is in AURC, i.e. fewer wrong votes among confident answers (the §15b aim), not in AUROC: TC 0.782 vs r₃ 0.784 at seen sites, 0.717 vs 0.751 at unseen sites.
- **The certified part is not two independent confirmations.** Seen and unseen sites use the same Group A-certified thresholds, and the unseen check only filters them. The 4 TC seeds (203, 205, 207, 209) are certified and also hold at Group B (Group B risk 0.016–0.061); for r₃ the one seed is 208 (0.096). The sign test p is 0.375 (descriptive).
- Coverage at α = 10% stays low: 0.095 on average at seen sites, and the 6 uncertified seeds refuse everything.
- **Development already showed this signal** (AURC 0.266 vs 0.320, certified 6/10 vs 2/10; `m7_dev_signal`), before the pre-registration. The definitions were fixed in v2.10, so this is allowed, but the evaluation confirms a visible development signal rather than finding one blind.

**Across all 72 comparisons (encoder × level × site × candidate; `m7_comparisons`):**

| Candidate | AURC part passes (significantly lower) | Significantly higher AURC (both Holm p < 0.05) | Certified part passes | Mean ΔAURC by encoder (CONCHv1.5 / ResNet-50 / UNI2-h / Virchow2) |
|---|---|---|---|---|
| TC | 9 / 24 | 3 / 24 | 2 / 24 | +0.007 / −0.070 / +0.027 / −0.020 |
| r₄ | 0 / 24 | 16 / 24 | 4 / 24 | +0.036 / +0.023 / +0.063 / +0.036 |
| CN | 0 / 24 | 21 / 24 | 0 / 24 | +0.087 / +0.128 / +0.058 / +0.102 |

- **TC ranks better than the primary score for ResNet-50** at every level at seen sites, and at near and very-near at unseen sites. For example, near seen: AURC 0.410 vs r₃ 0.512, AUROC 0.694 vs 0.625. But neither score certifies any seed at α = 10% (0 vs 0), so the certified part fails and TC is "not better" by the pre-registered rule.
  - Descriptively, TC certifies at α = 20% in 10/10 seeds at near seen vs r₃'s 1/10, at coverage 0.156 vs 0.008 (`m7_scores`). That is outside the decision rule, which uses α = 10%.
  - TC also has lower AURC for Virchow2 at very-near (both sites), with 0 vs 0 counted seeds.
- **TC is not better for CONCHv1.5 or UNI2-h**, whose primary score r₁ is already strong. It is significantly worse in 3 cells, all at the far level: CONCHv1.5 seen, and UNI2-h seen and unseen.
- **r₄** certifies more seeds than r₃ for Virchow2 at near and very-near, but its AURC is significantly worse at near (both sites) and at very-near seen sites. At very-near unseen sites the AURC difference is not significant (Holm p 0.106 / 0.070). Overall it ranks worse than the primary score in 16 of 24 comparisons.
- **CN**, the known Trust-Score / LocalScore-style baseline, ranks worse in 21 of 24 comparisons and never passes either part. As in development, its most confident queries carry many errors: the high left end of its curves in `m7_risk_coverage_{seen,unseen}`.

**RQ1 guarantee check for the candidates** (`m7_guarantee`; v2.8 pooled check, decided by the patient-cluster CI; per candidate and pooled, as decided in C4; seen sites):
- **Risk-controlled rule:** in every encoder × α × candidate group with certified runs, the pooled risk is below α, and 0 runs have a CP lower bound above α. Examples:
  - Virchow2 TC α = 10%: 11/414 answered are errors;
  - CONCHv1.5 TC α = 10%: 43/660;
  - ResNet-50 TC α = 20%: 111/919.
- Many groups have no certified runs, mainly at α = 5%, and every CN group except UNI2-h at α = 20%.
- **Hand-set rule:** one group lies above α, ResNet-50 TC at α = 5%. That is the expected contrast: the hand-set rule has no guarantee.

## Plausibility
- AUROC is never close to 1 (highest: UNI2-h far seen r₁, 0.926). Development and evaluation agree in direction for the one "better" cell and for ResNet-50 TC.
- Thresholds are frozen from the Group A calibration set. At unseen sites, coverage and risk come from the same thresholds (`m7_scores`).
- **Cluster bootstrap at unseen sites:** seed 209 has a single Group B hospital (University of Pittsburgh), and seed 200 has two. In 360 of 1000 replicates at least one seed drops out (`replicates_with_seed_left_out`). This is the committed v2.6 convention, and it widens the unseen-site CIs, e.g. Virchow2 near AURC [0.164, 0.400].

## Checks
- Tests: 170 passed (`make test`).
- **Pre-registration first:** `6b1a0d2` contains only the two config files. The evaluation splits were drawn afterwards, and every evaluation `run.json` records `6b1a0d2` with `git_dirty: false`.
- **Leakage:** `check_split` assertions in the generator; `run_m7.py` checks that the splits are new; the leakage assertions in `run_split_patient` ran; the candidates use no query label (permutation tests).
- `m7_decide.py` checks its AURC against `split_metrics.csv` for every split and score.
- `paper_numbers.json`: only the 300 new `m7.*` keys were added; all 9,719 earlier keys are identical.
- Reviewer subagent: see below.

## Deviations from the methodology (and why)
- **The decision rule was made operational in the pre-registration**, after asking the PI (C1, C3, C4; `reports/M7_development.md`).
  - The Holm-adjusted bootstrap p decides; the percentile CI is shown for reading only.
  - The certified part is a strict count of counted seeds, with "certified and holds" at unseen sites.
- **§15b step 4 also names the M5 slide track as independent confirmation.** That is not part of M7 and waits for M5.

## Open questions for review
- **D1. Wording for the paper.** Suggested: "Among three training-free candidates, tile consensus met the pre-registered criterion in 1 of 36 encoder × level cells (Virchow2, near: lower AURC at seen and unseen sites; certified at α = 10% in 4 vs 1 seeds, with the same thresholds holding at unseen sites). The gain was in AURC, not AUROC, and coverage at α = 10% stayed below 0.13. Tile consensus also ranked queries better than r₃ for ResNet-50, but no score certified α = 10% for ResNet-50. Site-diverse agreement and class-normalised closeness ranked worse than the primary scores." Is this acceptable?
- **D2.** The ResNet-50 TC result fails only because neither score certifies at α = 10%. Should the α = 20% contrast (10/10 vs 1/10 seeds at near seen) be mentioned in the main text as descriptive, or only in the supplement? The pre-registered decision stays "not better".
- **D3.** Should TC be carried into the M5 slide track as the confirmation §15b step 4 foresees (for Virchow2 near, the only "better" cell), or should all three candidates go to M5 unchanged?

## Reviewer subagent (methodology-reviewer) on the evaluation
- **No blocking issues.**
- **Checks it ran:**
  - Pre-registration first (`6b1a0d2` holds only the two configs; the evaluation started about 2 min later; every `run.json` records `6b1a0d2` with a clean tree; the saved configs equal the committed ones).
  - Reran `m7_decide.py` in a clean clone at `6b1a0d2`: byte-identical decision files.
  - Recomputed Virchow2 near TC vs r₃ independently (ΔAURC, Wilcoxon, bootstrap, Holm, counted seeds): all match.
  - Leakage checks on all 30 evaluation splits.
  - Recomputed guarantee cells: all match.
  - Table / figure regeneration byte-identical in a clean clone; `paper_numbers` adds only `m7.*` keys; 170 tests pass.
- **Should-fix, applied:**
  - The r₄ "significantly worse" claim is restricted to the cells where it holds.
  - The certified evidence is stated as the same 4 seeds checked at both sites.
  - The positive cell has context: 1 of 36 cells, the gain is in AURC not AUROC, low coverage, and the development signal was already visible. D1 is reworded.
  - REPRODUCE uses `docker run` forms and a scratch `--out-dir` for rebuilding the decision.
  - Sidecars are regenerated after committing the figure code.
- **Notes:**
  - §15b's "CI excluding 0" vs the decisive Holm bootstrap p changes no verdict.
  - Few Group B hospitals per seed (1–9) make the cluster bootstrap coarse (disclosed).
  - "Certified runs answering" is also the header of the hand-set rows (the existing v2.8 convention).

## Files changed
- `results/m7/splits_eval/`, `results/m7/eval/{seen,unseen}/<encoder>/`, `results/m7/eval/runtime/`, `results/m7/eval/decision/`
- `figures/out/m7_{scores,comparisons,decisions,guarantee}.*`, `figures/out/m7_risk_coverage_{seen,unseen}.*`, `figures/out/paper_numbers*`
- `figures/paper_numbers.py` (`m7.*` keys), `figures/table_m7.py` (`guarantee()` also returns the raw frame), `figures/make_all.py` (M7 tables)
- `REPRODUCE.md` (M7 evaluation), this report

## Decisions (after this report)
The open questions D1–D3 are answered in the v2.11 entry of `docs/methodology.md` (version history):
- **D1:** the paper states the M7 outcome as 1 of 36 cells, with no correction across cells.
- **D2:** the ResNet-50 α = 20% contrast goes to the supplement only.
- **D3:** M5 tests tile consensus vs each encoder's primary score as its pre-specified confirmatory M7 hypothesis; r₄ and CN are reported descriptively.

No M7 result changes.
