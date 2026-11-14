# Next instructions: M4a — Stage 2 (cross-site) at patient level, ResNet-50 + CONCHv1.5

First commit the documentation changes I made (docs/methodology.md v2.4 including the §15b M7 protocol, docs/milestones.md, and this file) on their own: "Docs: methodology v2.4, M7 protocol, M4a instructions". Do not start M7 work; it comes after M4b.

Read `docs/methodology.md` **v2.4** first (version history, §5, §8, §13). All v2.4 decisions were fixed **before** Stage 2 was run. M3 (UNI2-h, Virchow2 on a rented GPU) comes later; this milestone uses the cached ResNet-50 and CONCHv1.5 features only, on CPU.

## Decisions on the M2b open questions
1. **r₂-plain (Q1):** §3a corrected (density effect). r₂-plain and r₃-rank move to the supplement.
2. **Group B redraw (Q2):** accepted — whole-seed redraw, now written into §8.
3. **Difficulty definitions (Q3):** histotypes and the "no group" list (BRCA, UCEC, ESCA; CESC as squamous) accepted. No cap on far overlap; instead add a **per-held-out-unit breakdown** (results by held-out organ / diagnosis) so it is visible whether far is driven by kidney.
4. **RQ1 (Q4):** two parts, §13 v2.4 — *signal* (Level 1, r₂/r₃ vs r₁) and *rule* (Level 2, share of seeds with test risk > α, risk-controlled vs hand-set). Add the rule part to the M2b tables (`figures/`), including tile and patient tracks.
5. **Score for Stage 3 (Q5):** fixed by the §5 v2.4 criterion (lowest mean patient-level AURC over the three levels among r₁/r₂/r₃). Compute it **with a script** from the M2b results (`figures/out/primary_score.json`) and check it gives CONCHv1.5 → r₁, ResNet-50 → r₃. If it doesn't, stop and report.
6. **α = 5% (Q6):** stays, reported as "not certifiable" where nothing passes.
7. **Suggestion accepted:** store the number of answered test queries (and errors) in `split_metrics.csv` for every rule, α and query group; rerun the M2b summaries so the tables include it.

## Tasks (Stage 2, patient level, v2.3 splits, both encoders)
1. **Cross-site queries:** every Group B patient of each split is a query (match if its diagnosis is in that split's archive, no-match otherwise). Same archive, same frozen thresholds from the Group A calibration set — nothing is refitted.
2. **Metrics per encoder × level × score × rule × α:** the Stage 1 set (AUROC, FPR@95%TPR, FNIR@FPIR 5% per split and 1% pooled across seeds, AURC, test risk vs α, coverage, false-refusal rate, closed-set top-1/top-5 macro-F1, answered counts), for the **unseen-site** queries, next to the seen-site numbers.
3. **RQ2 (§13):** per encoder, level and score: ΔAUROC = seen − unseen (bootstrap CI over patients, Wilcoxon over seeds), and the share of certified seeds whose unseen-site test risk > α, with CIs. State per cell whether degradation is declared.
4. **H6 (encoder robustness):** compare the ΔAUROC and the Level-2 change between CONCHv1.5 and ResNet-50.
5. **Hospital view:** results per Group B hospital (number of patients, AUROC, risk at the frozen threshold), to see whether a few hospitals drive the drop.
6. **Confound-free check:** run the prepared TCGA 4×4 design (`configs/m4_tcga4x4.yaml`) at patient level, as published (brokers stay in its unseen group), plus the Greater Poland Cancer Center + Johns Hopkins sensitivity check.
7. **Outputs:** per-query files for the unseen-site queries (same columns as Stage 1, plus the Group B hospital), `results/m4a_stage2/`, `make stage2-patient`.
8. **Figures and tables from scripts only:** seen vs unseen risk–coverage curves per score (CONCHv1.5 and ResNet-50), a test-risk-vs-α plot for frozen thresholds (seen vs unseen), the ΔAUROC table with CIs, the per-hospital table, and `paper_numbers.json` updated.
9. **Report** `reports/M4a_stage2_patient.md` with the RQ2 decision per cell, the H6 comparison, plausibility flags, deviations and open questions. Do not start Stage 3 (repairs).

Reviewer subagent, REPRODUCE.md section, commit, push, stop.
