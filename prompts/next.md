# Next instructions: M3 addendum (H6 test, guarantee check) — small follow-up before M7

First commit the documentation changes I made (docs/methodology.md v2.8 and this file) on their own: "Docs: methodology v2.8, M3 addendum instructions".

Read `docs/methodology.md` **v2.8** (version history). Do not start M7 yet: its literature check is being done separately, and its instructions will follow.

## Decisions on the M3 open questions
1. **H6:** option (a) — paired between-encoder ΔAUROC differences under the hospital-cluster bootstrap (shared replicates), Holm-corrected over the 6 encoder pairs, per level and each encoder's primary score; also the same for the share of margin lost. Labelled post hoc. Keep the ρ summaries as descriptive only.
2. **RQ2 wording:** yes — "degradation not established under the hospital-cluster bootstrap (point estimates mostly positive)"; patient-bootstrap results described as evidence within this hospital pool.
3. **Virchow2 r₁:** supplement sensitivity only.
4. **UNI2-h and Reinhard:** yes, one sentence (largest feature shift, no retrieval/refusal change).
5. **Virchow2 very-near Z-norm:** supplement only; not highlighted.
6. **PathoROB robustness index:** I'll check the published version myself.

## Tasks
1. **H6 test** as in decision 1: table `m3_h6_pairs` (difference, cluster CI, raw and Holm-adjusted p) and an updated `m3_h6` figure if useful.
2. **Guarantee check at small answered sets (v2.8), all four encoders, both tracks where certified runs exist, α ∈ {5%, 10%, 20%}:**
   - pooled: Σ errors / Σ answered over all certified risk-controlled runs (and hand-set runs), Clopper–Pearson CI, compared with α;
   - per run: a failure only if the CP lower bound of that run's test risk exceeds α; share of such failures with CP CI;
   - report the median number of answered test patients per certified run, especially at α = 5%.
   Table `rq1_rule_pooled_errors` (+ captions), from committed per-query files (no rerun of Stages 1–3).
3. **Report:** a short "M3 addendum" at the end of `reports/M3_encoders.md` with the new tables, the reworded RQ2 summary and the H6 statement.
4. Every table from `figures/` scripts; `paper_numbers.json` updated; reviewer subagent; REPRODUCE.md; commit, push, stop.
