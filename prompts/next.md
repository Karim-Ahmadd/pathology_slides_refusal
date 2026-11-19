# Next instructions: M7 — new refusal scores (exploratory, methodology §15b v2.10)

First commit, on their own: `docs/methodology.md` (v2.10), `docs/m7_literature_check.md` (untracked, written by me) and this file: "Docs: methodology v2.10, M7 literature check, M7 instructions".

Read `docs/methodology.md` **v2.10**: version history, §15b (candidates and protocol), and `docs/m7_literature_check.md`.

## Decisions on the M3 addendum 2 questions
- **B1:** wording accepted. Main text: the primary result ("no encoder pair differs in ΔAUROC; ResNet-50 tends to lose a larger share of its above-chance margin; not significant after Holm correction"). Supplement: the pooled variant (Holm p = 0.048 at far, resting on 3/1000 replicates) as borderline.
- **B2:** keep the pooled variant for all scores; mark the Mahalanobis-gate rows "not comparable across archives".

## M7 tasks, in this order (§15b protocol; do not reorder)
1. **Implement the three candidates exactly as defined in §15b v2.10** (tile consensus TC, r₄ site-diverse agreement, class-normalised closeness CN) in `src/refusal/`, for the patient-level track and all four encoders. Unit tests on hand-computed examples, including: TC with tiles split between two diagnoses; r₄ when the top patients share one hospital; CN at the percentile edges. The query's own label is never used (permutation test, as before).
2. **Development splits:** seeds 100–109, all three levels, from the same v2.3 generator with the same rules (Group B rule, ≥ 60 Group B no-match patients). Assert they differ from seeds 0–9.
3. **Development run** (seen and unseen sites, all encoders): only to check that each candidate works (distributions, runtime, no degenerate values). Do **not** change any definition. A candidate may be dropped only if it is broken; report why. Write `reports/M7_development.md` (supplement), with tables from `figures/`.
4. **Pre-registration commit:** `configs/m7_scores.yaml` with the surviving candidates, the evaluation seeds (200–209), α, rules, the decision rule (§15b step 5, including Holm over the candidates) and the comparison (each encoder's primary score). Commit it on its own: "M7 pre-registration" — **before** any evaluation split is drawn.
5. **Evaluation, once:** draw seeds 200–209 (all levels), run Stage 1 and Stage 2 for the candidates **and** each encoder's primary score on the same splits, apply the decision rule, and the RQ1 guarantee check (pooled, as in v2.8) for the candidates.
6. **Outputs:** `results/m7/`, `make m7-dev`, `make m7-eval`; tables and figures from `figures/` (candidates vs primary score: AUROC, AURC, certified seeds and coverage at α = 10% / 20%, seen and unseen; risk–coverage curves). `paper_numbers.json` updated.
7. **Report** `reports/M7_new_scores.md`: the pre-registration commit hash, the decision per encoder × level × site, the guarantee check, plausibility, deviations, open questions. Exploratory section, whatever the outcome.

Reviewer subagent at the end of step 3 and again at the end; REPRODUCE.md; commit, push, stop. Do not start M5.
