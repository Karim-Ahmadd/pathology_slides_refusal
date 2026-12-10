# P1 — paper assets (figures, tables, captions, supplement contents)

**Date:** 2026-12-10 · **Commits:** `dbda14b` (assets), final commit "P1: paper assets (figures, tables, captions,
supplement contents)" · **Machine:** laptop, CPU only (Docker `pathorefusal:0.3.1`)

This step only collects and formats existing outputs: there is no new analysis. Every committed file under `results/`
and `figures/out/` is byte-identical (level 1: PASS 687/687). New files are only under `paper/`, and none is larger
than 1 MB.

## What was done
- **`paper/figures.yaml`** lists the 13 main-text figures in paper order, each with its source and a caption. The captions are based on `figures/journal_figures.yaml`. Each states its CI, and for risk–coverage panels whether they are prevalence-standardised.
- **`paper/make_assets.py`** (`make paper-assets`):
  - **Figures:** each source figure's own script is run again through the journal machinery (`figures/make_journal.py`): journal style, 174 mm wide, 600 dpi, inputs asserted equal to `figures/out/<source>.json`. The four schematics without a journal version (Figs. 2–5) are exported the same way. Outputs per figure: `figNN_<name>.png` (RGB, white, 600 dpi) and `.eps`; the committed `figures/out/<source>.pdf` is copied as `figNN_<name>.pdf`; plus a provenance sidecar `.json` and a caption `.txt`.
  - **Tables:** Tables 2, 4 and 5 take their rows and columns from committed tables, with the values copied as strings. Tables 7 and 8 are short summaries of `results/m6e_late_metrics/` at the same rounding as the committed late-metric tables.
  - **Captions:** `paper/figure_captions.md` and `paper/table_captions.md`.
  - **Supplement:** `paper/supplement/` holds S01–S31, byte-for-byte copies of committed outputs plus the deviations register as a table, with a numbered `CONTENTS.md`.
  - **`paper/ASSETS.json`:** the SHA-256 of every asset and of its source.
- **`paper/check_assets.py`** (`make check-paper`; also run by `tests/test_paper_assets.py`) checks:
  - every asset's SHA-256, and that copies are byte-identical;
  - for every figure: the same inputs as the committed figure, 600 dpi RGB, and an identical PDF;
  - every cell of Tables 2, 4 and 5 against the source table;
  - every cell of Tables 7 and 8, recomputed independently from the result CSVs.

## Figure mapping (`paper/figures/`)
| Paper | File | Source (committed) | CI / standardisation |
|---|---|---|---|
| 1 | `fig01_concept` | `schematic_concept` (journal fig1) | schematic |
| 2 | `fig02_pipeline` | `schematic_pipeline` | schematic |
| 3 | `fig03_scores` | `schematic_scores` | schematic |
| 4 | `fig04_combined` | `schematic_combined` | schematic |
| 5 | `fig05_threshold` | `schematic_threshold` | schematic |
| 6 | `fig06_study_design` | `schematic_design` (journal fig2) | schematic |
| 7 | `fig07_risk_coverage_stage1` | `risk_coverage_patient_v23_conch_v15` (journal fig3) | raw (seen sites need no standardisation); mean over 10 splits, no band |
| 8 | `fig08_pooled_guarantee` | `pres_rq1_guarantee` (journal fig4) | patient-cluster bootstrap 95% CI |
| 9 | `fig09_rq2_delta_auroc` | `m3_h6` (journal fig5) | hospital-cluster bootstrap 95% CI |
| 10 | `fig10_rq3_gap_closed` | `stage3_gap_closed` (journal fig6) | patient bootstrap 95% CI; risk panels prevalence-standardised |
| 11 | `fig11_vault_certified` | `vault_certified` (journal fig7) | counts, no CI |
| 12 | `fig12_m5_cross_track` | `m5_fig_cross_track` (journal fig8) | means, no CI |
| 13 | `fig13_m5_coverage` | `m5_fig_coverage` (journal fig9) | patient bootstrap 95% CI |

## Table mapping (`paper/tables/`, CSV + MD)
| Paper | File | Source |
|---|---|---|
| 2 | `table2_demographics` | `figures/out/table_demographics`: cohort; far seed 0 unseen-site test (Group B, the same patients at all three levels of a seed); M5 analysis set |
| 4 | `table4_closed_set` | `figures/out/stage1_patient_baselines` (encoder, level, no-refusal risk, top-5 macro-F1, no-match share) |
| 5 | `table5_rq1_signal` | `figures/out/rq1_decision`, patient track, v2.3 rows only (24) |
| 7 | `table7_late_metrics` | `results/m6e_late_metrics/selective_f1.csv`, `operating_point.csv`: per encoder (primary score), the range over levels |
| 8 | `table8_rarity` | `results/m6e_late_metrics/breakdown_rarity.csv`: mean vote error per tercile, all encoders + per encoder |

**Headline values (Table 8):** mean vote error, common / middle / rare tercile:
- seen hospitals: 17.5 / 23.4 / 38.4%;
- unseen hospitals: 21.3 / 33.0 / 58.0%.

## Supplement (`paper/supplement/CONTENTS.md`)
| S | Content |
|---|---|
| S01 | demographics, all 15 rows |
| S02–S03 | Level-1 metrics, all scores, seen and unseen sites |
| S04–S07 | Level-2 metrics, all rules and α: main and sensitivity rules, seen and unseen sites |
| S08 | RQ1 rule part, per seed and pooled |
| S09 | tile track |
| S10–S12 | RQ2 decision with both CIs; sensitivities including the diagnosis-standardised ΔAUROC; leave-one-hospital-out |
| S13 | TCGA 4×4 |
| S14 | H6 pairs |
| S15–S16 | RQ3 decision; recalibration costs |
| S17 | oracle centring |
| S18 | M7 decisions |
| S19–S20 | vault primary and secondary |
| S21–S25 | M5 decisions, guarantee, sensitivity, left-out, TITAN agreement |
| S26–S28 | late-metric tables (full), including the per-diagnosis CSVs |
| S29–S30 | raw risk–coverage figures (Stage 2, M5) |
| S31 | deviations register as a table |

## Checks
- `paper/check_assets.py`: `PASS: 129 asset files match ASSETS.json and their committed sources; 13 figures from committed outputs (same inputs, 600 dpi RGB, PDF identical); 204 table values equal their source`.
- A second `make paper-assets` gives a byte-identical `paper/ASSETS.json`, i.e. every asset has the same SHA-256.
- `make test`: 238 passed (2 new: the assets match, and the checker catches a changed cell).
- `make figures` + `make figures-journal` + `verify_figures`: `PASS: 687/687 committed files reproduced (503 outputs byte-identical, 184 sidecars with identical inputs)`. Nothing under `results/` or `figures/out/` changed.
- `make anonymous-copy` at `dbda14b`:
  - `PASS: 31 identifying strings ... 0 left`
  - `PASS: commit hashes (... 183 commits ...): 0 left`
  - A search of `release/anonymous/paper/` for the authors' names, institution and city finds nothing. The only commit hashes under `paper/` are in the figure sidecars, and the anonymiser replaces them.
- Reviewer subagent: not called. P1 changes no data, split, score, threshold or metric (CLAUDE.md asks for the reviewer on those), and the checker covers every value.

## Deviations from the instructions
- **Fig. 11** is the journal Fig. 7 source as instructed (`vault_certified`). It shows the **number of certified seeds** at α = 10%, not certified *coverage*. The caption says so (question 1).
- **Table 2:** the unseen-site row is the far-level row of seed 0. Group B is the same set of patients at all three levels of a seed, so the near and very-near rows are identical.
- The figure `.txt` caption files and `.json` sidecars sit next to each figure; they are provenance, not deliverables.

## Questions for the PI
1. **Fig. 11:** the instructions call it "vault certified coverage", but the journal Fig. 7 source shows certified-seed counts. Keep it, or use the presentation figure `pres_vault`, which shows certified coverage at α = 10% (mean over levels)?
2. **Fig. 7** (Stage 1 risk–coverage) has no confidence band; the committed figure averages the curves over the 10 splits. Is that acceptable for the main text?
3. Should the supplement also include the M7 and vault risk–coverage figures (`m7_risk_coverage_*`, `vault_risk_coverage_*`)? They exist but were not on the list.

## Files
- **New:**
  - `paper/figures.yaml`, `paper/make_assets.py`, `paper/check_assets.py`, `paper/ASSETS.json`;
  - `paper/figure_captions.md`, `paper/table_captions.md`;
  - `paper/figures/` (13 × PNG / EPS / PDF / JSON / TXT), `paper/tables/` (5 × CSV / MD), `paper/supplement/` (S01–S31 + `CONTENTS.md`);
  - `tests/test_paper_assets.py`, this report.
- **Modified:** `Makefile` (`paper-assets`, `check-paper`), `REPRODUCE.md` (P1 section), `prompts/next.md`.

## P1b — PI answers to P1 (2026-12-10)

No result changed.

**Changes.**
- **Fig. 11** is now `fig11_vault_coverage`, from `pres_vault`, exported through the same journal machinery.
  - It shows the test coverage at the frozen risk-controlled threshold (α = 10%), mean over 10 splits and the three levels, at seen and unseen hospitals.
  - Bars: the primary score (grey, labelled "best single score" in the figure), r₁ + r₃, and r₁ + r₃ + layers.
  - The caption says so, adds "bar labels in %" (the journal style drops the source's title line, which carried it) and points to S22 for the seed counts.
- **Fig. 7:** the caption now says "mean over 10 splits" and that the CIs of the operating points are in Supplementary Table S04. `make_assets.py` asserts that S04 is that table.
- **Supplement, renumbered S01–S34:**
  - S19: M7 risk–coverage, seen and unseen;
  - S22: vault certified-seed counts, the former Fig. 11 (asserted, since Fig. 11 cites it);
  - S23: vault risk–coverage, seen and unseen;
  - every later item moved down accordingly; the deviations register is now S34.
- `CONTENTS.md`, `ASSETS.json`, `figure_captions.md` and the figure sidecars were regenerated.

**Checks.**
- `make paper-assets` / `make check-paper`: `PASS: 134 asset files match ASSETS.json and their committed sources; 13 figures from committed outputs (same inputs, 600 dpi RGB, PDF identical); 204 table values equal their source`.
- `make test`: 238 passed.
- `make figures` + journal + `verify_figures`: `PASS: 687/687 committed files reproduced (503 outputs byte-identical, 184 sidecars with identical inputs)`. Nothing under `results/` or `figures/out/` changed.
