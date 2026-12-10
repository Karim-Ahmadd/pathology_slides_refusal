# Next instructions: P1 — paper assets (figures, tables, captions, supplement contents). No result changes.

M6f is accepted. The manuscript text is finished (written by the author in a separate document). This step only **collects and formats** existing outputs for the Word manuscript (Dr. Watfa's Elsevier template, APA style) and its supplement. No new analysis. Every committed file under `results/` and `figures/out/` must stay byte-identical; new files go only under `paper/` (commit them; add large binaries only if under 5 MB each).

## 1. Main-text figures, in paper order → `paper/figures/`
Export each as PNG at 600 dpi (RGB, white background) and as the existing PDF/EPS where available. Use the same source scripts and styles; do **not** redraw anything. The paper numbering is:

| Paper fig. | Source (existing output) |
|---|---|
| 1 | concept schematic (journal fig1_concept) |
| 2 | schematic_pipeline |
| 3 | schematic_scores |
| 4 | schematic_combined |
| 5 | schematic_threshold |
| 6 | study design (journal fig2_study_design) |
| 7 | risk–coverage, Stage 1, CONCHv1.5 patient track (journal Fig. 3 source) |
| 8 | pooled guarantee (journal Fig. 4 source) |
| 9 | ΔAUROC at unseen hospitals, hospital-cluster CIs (journal Fig. 5 source) |
| 10 | repairs / gap closed (journal Fig. 6 source) |
| 11 | vault certified coverage (journal Fig. 7 source) |
| 12 | M5 cross-track (journal Fig. 8 source) |
| 13 | M5 coverage (journal Fig. 9 source) |

Name the files `fig01_concept.png` … `fig13_m5_coverage.png`. If a schematic has no journal version, export it at a 174 mm width with the journal style. Write `paper/figure_captions.md`: one caption per figure (2–4 sentences, no result numbers that are not in the figure). Say whether risk–coverage panels are prevalence-standardised and which CI each figure uses. Base the captions on `figures/journal_figures.yaml`.

## 2. Main-text tables → `paper/tables/` (CSV **and** Markdown; values exactly as in the committed tables, same rounding)
- **Table 2:** demographics, 3 rows (whole PathoROB-TCGA cohort; unseen-site test Group B, seed 0; M5 analysis set), from `figures/out/table_demographics`.
- **Table 4:** closed-set check and the cost of always answering, from `stage1_patient_baselines`. Columns: encoder, level, no-refusal risk, top-5 macro-F1, no-match share.
- **Table 5:** RQ1 signal test (patient track, v2.3 splits only), from `rq1_decision`. Columns: encoder, level, score vs r₁, AUROC, FNIR@FPIR 5%, AURC, signal met.
- **Table 7 (new, short):** late metrics summary. Per encoder (primary score): selective macro-F1 at 80% coverage vs no refusal (seen / unseen, range over levels), and FPIR / FNIR at the frozen threshold, α = 20%.
- **Table 8 (new, short):** rarity terciles, mean vote error (common / middle / rare) at seen and unseen hospitals, plus the per-encoder rows.
Each table gets a one-line caption in `paper/table_captions.md`. Tables 1, 3 and 6 are in the manuscript text already.

## 3. Supplement contents → `paper/supplement/`
A numbered list `paper/supplement/CONTENTS.md` mapping **S-tables and S-figures** to existing files. At least:
- the full demographics (15 rows);
- the Level-1 metrics for all scores;
- the Level-2 tables (all rules and α), including the sensitivity rules;
- the tile track;
- the RQ2 decision with both CIs, leave-one-hospital-out and the diagnosis-standardised results;
- the 4×4 subset;
- the H6 pairs;
- the RQ3 decision and recalibration costs;
- the oracle centring;
- the M7 decisions;
- the vault primary and secondary results;
- the M5 tables (decisions, guarantee, sensitivity, left-out, TITAN agreement);
- the late-metric tables (full);
- the raw (non-standardised) risk–coverage figures;
- the deviations register (`docs/deviations.md`, converted to a table).
Copy or export each item into `paper/supplement/` as CSV/MD (tables) and PNG (figures), named `S01_…`. Do not build a Word file; the author's assistant assembles the .docx.

## 4. Checks
- A script `paper/check_assets.py` asserts that every table value in `paper/tables/` equals its source file, and that every figure in `paper/figures/` comes from a committed output (record the SHA-256).
- `make test`; `make figures` (all committed outputs byte-identical); `make anonymous-copy` (PASS; `paper/` must contain no identifying string except in files that the anonymiser handles).

## Finish
Write `reports/P1_paper_assets.md`: the list of files, the figure and table mapping, the checks, and questions. Commit with the message "P1: paper assets (figures, tables, captions, supplement contents)". Push, then stop.
