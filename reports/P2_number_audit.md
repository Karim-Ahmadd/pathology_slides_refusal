# P2 — number audit of the manuscript; Zenodo DOI in the docs

**Date:** 2026-12-10 · **Machine:** laptop, CPU only (Docker `pathorefusal:0.3.1`) · No result changed.

**Inputs.** The manuscript is `paper/word/Ahmad_Watfa_Manuscript_Elsevier.docx` (author's file, git-ignored, not edited). Its text was read with the standard library: `word/document.xml`, with `w:t` collected per paragraph and per table cell. The supplement docx holds copies of `paper/supplement/` and was not audited claim by claim.

**Outputs.**
- `paper/audit_manuscript.py`: the audit script.
- `paper/audit_claims.csv`: one row per claim.
- `paper/audit_tables.md`: the tables below.
- `paper/audit_reviewer_sample_pass1.csv`: the reviewer's sample, using first-pass ids.

## 1. Zenodo DOI
- **Where the DOI now appears:** "https://doi.org/10.5281/zenodo.25027591 (reserved; published on acceptance)" in `README.md`, `REPRODUCE.md` (quick start and the release paragraph), `docs/paper_statements.md` (data availability, review and release) and `data/MANIFEST.yaml` (the four release entries).
- **Left unchanged:** `docs/release/` and `release/`.
- **Anonymiser:** it replaces the DOI URL, the bare DOI and `zenodo.25027591` with `[DOI]`, and the leftover search covers all three forms. The bare record number is not a key: as a substring it could match a data decimal, and a test checks that.
- **`.gitignore`:** now includes `paper/word/`. The .docx files carry the authors' names inside a zip, which the anonymiser cannot rewrite, so they stay out of git (question 2).

## 2. Audit summary
**263 claims checked:**
- 155 in the text, figure captions and Tables 1, 3 and 6;
- 108 numeric cells of Tables 2, 4, 5, 7 and 8, compared automatically with `paper/tables/`. `paper/check_assets.py` ties those tables to the committed outputs.

| Class | Count |
|---|---|
| MATCH | 213 |
| RANGE CHECK (min / max recomputed over the cells described) | 14 |
| DERIVED (calculation shown) | 3 |
| **MISMATCH** | **3** |
| **WORDING** | **16** |
| **NOT FOUND** | **14**: 13 literature values with no source in the repository (to check against the cited papers), plus Lei et al.'s "ten pipelines / 9,387 slides" (0.689 is in the repo) |

**Every table cell matches.** All 108 numeric cells of Tables 2, 4, 5, 7 and 8 in the manuscript equal `paper/tables/` exactly.

**The three mismatches** (numbers that are wrong):
1. **§5.7, "updated from v2.0 to v2.20":** it should be v1 → v2.21.
2. **§5.8, "653 of 653":** the current level-1 count is 687 of 687. 653 was the M6b count; 503 outputs are byte-identical and 184 provenance files differ only in the commit.
3. **§6.7, TITAN "layer consensus ... up to 28%" at unseen hospitals:** the 28% (27.6%) is TITAN r₁ + r₃ *without* layers. Layer consensus gives 23.7% (mean over levels; 40.2% at near), and "up to" does not fit a mean.

**The wording issues that change meaning:**
- **Abstract, §7.2 (C005, C138):** "a third to a half" understates the hand-set failure rate, which is 34–60%.
- **§6.6 (C113):** "1–6% → 14–25% using the combined scores" holds only for r₁ + r₃ + layers; r₁ + r₃ gives 9–20%.
- **§6.4 (C101):** 37 of 48 is the leave-*any*-one-hospital-out check, not "excluding the largest hospital".
- **§6.4 (C095):** the patient bootstrap flagged more cells than CONCHv1.5, and is pre-registered only for CONCHv1.5 and ResNet-50.
- **§5.3 (C054):** 60/20/20 is the split of seen-site *match* patients, not of all patients.
- **§6.3 (C090):** UNI2-h at α = 10% (2/20 = 10%) is *consistent with* δ = 5% (the CI includes it), not "within" it.
- **§6.7 (C120):** "(Figs. 12–13)" should point to Supplementary S25.

**Qualitative claims:**
- **Hypotheses:** the H1–H5 verdicts match the decision tables.
- **"No repair worked":** confirmed: 0 "works" under both bootstraps; 86 / 16 "does not work". C150 suggests also naming the 54 non-computable cells.
- **"Guarantee held":** confirmed (no risk-controlled pooled row "above α" on M5 or PathoROB at α = 10% and 20%). The abstract and §8.1 should say "at α = 10% and 20%" (C149).
- **"Confirmed at far and near only", "never for ResNet-50" and every "N of M cells" statement:** confirmed (C121 adds that not every far / near cell passes).

**Internal consistency:**
- The abstract (50–55%, 1–6% → 14–25%, a third to a half) agrees with the body except for the hand-set range: "a third to a half" vs 34–60%.
- Table 6 agrees with Section 6.
- The conclusions agree with the results.
- Numbers quoted twice are identical (1,243 / 94; 17.5 / 23.4 / 38.4; 0.072; 7 / 9 of 12).

## 3. Reviewer (independent re-check)
The methodology-reviewer re-checked all 15 MISMATCH / WORDING items of the first pass and a random 20% of MATCH items (57, `random_state` 2027). It recomputed the sources with the standard library.
- It agreed with 69 of 72.
- **Three corrections, applied:**
  - **C021:** "117 subtypes" *is* in the repository (`configs/m5_run.yaml` line 92). Only the metric caveat remains.
  - **C054:** reclassified from MISMATCH to WORDING. The manuscript's 60/20/20 is the configured split of match patients (`match_shares`); the suggested wording now describes the design.
  - **C095:** the fix now separates the pre-registered bootstrap (patient bootstrap for CONCHv1.5 and ResNet-50; cluster bootstrap for UNI2-h and Virchow2).
- **Claims the first pass missed, now added:**
  - C065, the 704 files are all level-2 files, not only per-query files;
  - C146, Camelyon was planned, not optional;
  - C149, the guarantee qualifier;
  - C150, the non-computable repair cells;
  - the numbers in the captions of Figs. 8, 10 and 13;
  - the §5.7 deviation counts.
- **Label cells:** encoder and level names such as "CONCHv1.5" are no longer counted as numeric claims (the first pass counted 330).
- **Remaining inconsistency (noted, not changed):** C055 "roughly half" for 41–47% is MATCH, while C130 "more than half" for 49.7–54.7% is WORDING. "More than" is a strict claim, and one cell (UNI2-h very near, 49.7%) is below it.

## 4. Checks
- `make test`: 239 passed (one new test: the DOI is replaced and a data decimal is not).
- `make anonymous-copy` at `3aee539`:
  - `PASS: 34 identifying strings ... 0 left` (now including the three DOI forms)
  - `PASS: commit hashes (... 187 commits ...): 0 left`
  - An independent search of the copy finds 0 files with the bare Zenodo record number and 0 files with the authors' names.
  - The first build showed that the new DOI test spelled out the record number; the test now assembles it at run time.
- `make figures` was not rerun: P2 changes no figure, table or result, and touches no file under `results/` or `figures/out/`.

## 5. Questions for the authors
1. Apply the 3 MISMATCH and 16 WORDING corrections in the manuscript (suggested texts in the table below).
2. `paper/word/` is git-ignored. Should the final .docx be committed, given that it is not anonymisable?
3. Check the 13 literature values against the cited papers. The repository has no source for them.

## Items to fix first (MISMATCH, WORDING, NOT FOUND)

| id | class | section | quote | manuscript_value | correct_value | source | suggestion |
|---|---|---|---|---|---|---|---|
| C060 | MISMATCH | 5.7 | The method has been updated from v2.0 to v2.20 | v2.0 → v2.20 | v1 (Oct 2026) → v2.21 (Dec 2026; the M6e late-additions entry) | docs/methodology.md, Version history | "The methodology was updated from v1 to v2.21" |
| C064 | MISMATCH | 5.8 | able to reproduce 653 of 653 result files byte-identical | 653 of 653 | 687 of 687 (current; 653 was the M6b count) | REPRODUCE.md level 1 row; reports/P1_paper_assets.md | "687 of 687 committed files (503 outputs byte-identical; 184 provenance files identical except the commit that ran them)" |
| C123 | MISMATCH | 6.7 | the layer consensus extension even reached up to 28% of answered queries on unseen hospitals | 28% | TITAN r₁+r₃+layers: 23.7% (mean over levels, unseen; 40.2% at near); 27.6% is TITAN r₁+r₃ without layers | results/m5/eval/main/track_tl/decision/scores.csv, coverage_0.1 | "TITAN with r₁ + r₃ reached about 28% (with layer consensus 24%) of queries answered under the guarantee at unseen hospitals" |
| C004 | WORDING | Abstract | Without refusal, 50–55% of the answers were incorrect | 50–55% | 49.7–54.7% for the three pathology encoders; ResNet-50 66.3–67.4% | figures/out/stage1_patient_baselines.csv, No-refusal risk (%), all rows | "Without refusal, 50–55% of the answers of the pathology encoders (66–67% for ResNet-50) were incorrect" |
| C005 | WORDING | Abstract | a hand-set threshold exceeded it in a third to a half of the runs | a third to a half | 33.8–60.0% of certified runs (pathology encoders, α = 10% and 20%) | figures/out/rq1_rule_pooled.csv, patient (v2.3 splits), HS column | "in a third to 60% of the runs" (as Section 6.3: 34–60%) |
| C021 | WORDING | 2.2 | about 44% top-1 macro-F1 on 117 TCGA subtypes (Alfasly et al., 2025) | 44%; 117 | 44% and '117 subtypes, 23 organs' are in the repository (mosaic + UNI); its metric is not confirmed to be macro-F1 | configs/m5_run.yaml line 92; figures/out/m5_closed_set.md; docs/concepts.md line 67; docs/deviations.md A10 (reviewer correction) | "about 44% (top-1; the metric is reported as accuracy / F1 depending on the source)" after checking the cited paper |
| C054 | WORDING | 5.3 | archive, calibration and test set with roughly 60, 20 and 20% respectively | 60 / 20 / 20% | 60/20/20 is the split of seen-site MATCH patients (realised 60.0–60.4 / 20.3–20.8 / 19.2–19.4%); no-match patients are split 50/50 into calibration / test, and Group B hospitals are test-only. Of all patients: archive 34–41%, calibration 21–26%, seen-site test 20–24%, Group B 15–20% | results/splits_v23/config_splits.yaml (match_shares, nomatch_shares); results/splits_v23/*_seed*.csv role counts (reviewer correction) | "Match patients at seen hospitals were split 60/20/20 into archive, calibration and test; no-match patients 50/50 into calibration and test; Group B hospitals provide test queries only" |
| C065 | WORDING | 5.8 | 704 of 704 per query result files with zero difference for ResNet-50 | 704 of 704 | PASS 704/704, max \|diff\| 0, but the 704 files are all level-2 outputs (per-query tables, thresholds, split metrics), not only per-query files | reports/M6_replication.md line 138 | "704 of 704 result files (per-query tables, thresholds and split metrics)" (found by the reviewer) |
| C090 | WORDING | 6.3 | stayed within the allowed δ = 5% in all cases with sufficient runs (e.g. ... 2 of 20 for UNI2-h) | ≤ 5% | UNI2-h α 10%: 2/20 = 10% [CP 1.2, 31.7]: consistent with δ (CI includes 5%), not below it; UNI2-h α 5% (2/5) is not consistent | figures/out/rq1_rule_pooled.csv, 'RC consistent with ≤ δ' | "was consistent with δ = 5% (Clopper–Pearson CI including 5%) in every cell with at least 9 runs" |
| C095 | WORDING | 6.4 | Using the pre-registered patient bootstrap, a drop was declared for CONCHv1.5 at near ... and very-near | 2 cells | the patient bootstrap also declared drops for UNI2-h near and Virchow2 far, near and very near (and ResNet-50 at all levels) | figures/out/stage2_main_rq2_decision.csv, 'Degradation declared (§13)' | "With the patient bootstrap (the pre-registered CI for CONCHv1.5 and ResNet-50), a drop was declared for CONCHv1.5 at near (...) and very near (...); for UNI2-h and Virchow2, whose pre-registered CI is the hospital-cluster bootstrap (v2.6), the patient bootstrap (secondary) also flagged UNI2-h near and Virchow2 at all three levels" (reviewer correction) |
| C101 | WORDING | 6.4 | Excluding the largest unseen hospital, the sign ... was preserved for 37 of 48 | 37 of 48 | 37/48 = sign kept when ANY one Group B hospital is left out (each in turn), not only the largest | figures/out/stage2_main_loho.csv, last column | "Leaving out any one unseen hospital in turn, the sign ... was preserved for 37 of 48 combinations" |
| C113 | WORDING | 6.6 | from about 1–6% using the best single score to about 14–25% using the combined scores | 1–6% → 14–25% | 14–25% is r₁+r₃+layers only; r₁+r₃ gives 9–20% (pathology encoders) | results/vault/eval/decision/scores.csv, coverage_0.1 | "... to about 9–20% with c₁₃ and 14–25% with c₁₃ₗ" |
| C120 | WORDING | 6.7 | The hand-set rule was above α for TITAN for all α values (Figs. 12–13) | 3 cells | correct (HS 'above α' at 5, 10, 20%), but Figs. 12–13 do not show it: the guarantee check is Supplementary item S25 | figures/out/m5_guarantee.csv; paper/supplement/CONTENTS.md (S25) | replace "(Figs. 12–13)" by "(Supplementary Table S25)" |
| C121 | WORDING | 6.7 | c₁₃ and c₁₃ₗ each outperformed the primary score in 5 of 12 encoder-level cells, for the three pathology encoders on the far and near levels | 5/12 each | counts correct; not every pathology-encoder far / near cell: c₁₃ misses Virchow2 near, c₁₃ₗ misses CONCHv1.5 far | figures/out/m5_decisions.csv (confirmatory) | "... in 5 of 12 cells each, all at the far and near levels of the pathology encoders" |
| C130 | WORDING | 7.1 | More than half of the responses were incorrect when no query was refused | > 50% | 49.7–54.7% (pathology encoders; UNI2-h very near 49.7%), 66–67% (ResNet-50) | figures/out/stage1_patient_baselines.csv | "About half of the responses ..." |
| C138 | WORDING | 7.2 | The hand-set rule overshot its target in a third to a half of its runs | a third to a half | 33.8–60.0% | figures/out/rq1_rule_pooled.csv | "in a third to 60% of its runs" |
| C146 | WORDING | 5.7 | Three optional tests were not performed: a closed-set cross-site test on Camelyon ... | 3 | counts match (deviations A4–A6, A12), but Camelyon was a planned data role (methodology v2.2 §2), not an optional test; CHIME and CONCHv1.5 at 224 px were optional | docs/methodology.md §2; docs/deviations.md A4–A6 | "A planned closed-set cross-site check on Camelyon (features extracted, not used for any result) and two optional tests (CHIME, not accessible; CONCHv1.5 at 224 pixels) were not performed" |
| C149 | WORDING | Abstract / 8.1 | kept the error rate below its target on new test patients | qualitative | holds at α = 10% and 20% (Fig. 8); at α = 5% UNI2-h (2/5 runs) is not consistent with δ, and α = 5% is rarely certifiable | figures/out/rq1_rule_pooled.csv | add "at α = 10% and 20%" |
| C150 | WORDING | 6.5 | all 86 repair-cell combinations were tested | 86 | 86 'does not work' is right; 54 further combinations were not computable (< 3 seeds) and 57 had no declared degradation | figures/out/stage3_rq3_decision.csv | "all 86 testable combinations (54 more were not computable)" |
| C010 | NOT FOUND | 1 | top-1 accuracy in oral pathology from 46.5% to 58.5% ... 28 pathologists | 46.5%; 58.5%; 28 | literature value (Herdiantoputri et al., 2025); not in the repository | — | check against the cited paper |
| C012 | NOT FOUND | 1 | excludes all diagnoses with fewer than four patients (Lei et al., 2026) | four | literature value; not in the repository | — | check against the cited paper |
| C013 | NOT FOUND | 1 | identified ... with 88–98% accuracy (Kömen et al., 2026) | 88–98% | literature value; not in the repository | — | check against the cited paper |
| C016 | NOT FOUND | 2.1 | identify the hospital with 99.95% accuracy (Zech et al., 2018) | 99.95% | literature value; not in the repository | — | check against the cited paper |
| C017 | NOT FOUND | 2.1 | internal AUC of 0.99 to 0.70–0.76 (DeGrave et al., 2021) | 0.99; 0.70–0.76 | literature value; not in the repository | — | check against the cited paper |
| C018 | NOT FOUND | 2.1 | overestimate generalisation by about 20% (Ong Ly et al., 2024) | 20% | literature value; not in the repository | — | check against the cited paper |
| C019 | NOT FOUND | 2.2 | four retrieval systems on seven datasets with 2,476 patients (Lahr et al., 2025) | 4; 7; 2,476 | literature value; not in the repository | — | check against the cited paper |
| C020 | NOT FOUND | 2.2 | Fleiss’ κ = 0.131 (Shang et al., 2023) | 0.131 | literature value; not in the repository (0.131 elsewhere in the repo is unrelated) | — | check against the cited paper |
| C022 | NOT FOUND | 2.2 | among ten pipelines on 9,387 TCGA slides, TITAN achieved 0.689 | 10; 9,387; 0.689 | 0.689 matches configs/m5.yaml; 'ten pipelines' and 9,387 slides are not in the repository | configs/m5.yaml line 129 | check 10 / 9,387 against Lei et al. (2026) |
| C023 | NOT FOUND | 2.3 | only one of ten models (De Jong et al., 2025) | 1 of 10 | literature value | — | check against the cited paper |
| C024 | NOT FOUND | 2.3 | weaker models dropped by 6–8% (Kömen et al., 2026) | 6–8% | literature value | — | check against the cited paper |
| C025 | NOT FOUND | 2.3 | five scanners from 81.8% down to 25.8% (Thiringer et al., 2026) | 5; 81.8%; 25.8% | literature value (81.8 / 25.8 elsewhere in the repo are unrelated) | — | check against the cited paper |
| C027 | NOT FOUND | 2.4 | from 85.3% to 97.5% (Dolezal et al., 2022) | 85.3%; 97.5% | literature value | — | check against the cited paper |
| C143 | NOT FOUND | 8.2 | Fleiss' κ = 0.131; Shang et al., 2023 | 0.131 | literature value | — | check against the cited paper |

## All checked claims

| id | kind | class | section | quote | manuscript_value | correct_value | source |
|---|---|---|---|---|---|---|---|
| C001 | text | MATCH | Abstract | Using 2,022 TCGA patients from the PathoROB benchmark | 2,022 | 2,022 | figures/out/table_demographics.csv, row 'PathoROB-TCGA cohort', Patients |
| C002 | text | MATCH | Abstract | at three levels of difficulty | 3 | far / near / very near | docs/methodology.md §7 |
| C003 | text | MATCH | Abstract | four frozen encoders | 4 | CONCHv1.5, UNI2-h, Virchow2, ResNet-50 | docs/methodology.md §3 |
| C004 | text | WORDING | Abstract | Without refusal, 50–55% of the answers were incorrect | 50–55% | 49.7–54.7% for the three pathology encoders; ResNet-50 66.3–67.4% | figures/out/stage1_patient_baselines.csv, No-refusal risk (%), all rows |
| C005 | text | WORDING | Abstract | a hand-set threshold exceeded it in a third to a half of the runs | a third to a half | 33.8–60.0% of certified runs (pathology encoders, α = 10% and 20%) | figures/out/rq1_rule_pooled.csv, patient (v2.3 splits), HS column |
| C006 | text | RANGE CHECK | Abstract | from 1–6% to approximately 14–25% | 1–6% → 14–25% | primary score 1–6% (pathology encoders; seen 3/4/1, unseen 6/6/1); r₁+r₃+layers 14–25% (seen 19/23/14, unseen 22/25/17); ResNet-50 0 excluded | results/vault/eval/decision/scores.csv, coverage_0.1, mean over levels (= figures/out/pres_vault) |
| C007 | text | MATCH | Abstract | On 1,243 independent patients from 94 hospitals | 1,243; 94 | 1,243; 94 | figures/out/table_demographics.csv, row 'M5 analysis set' |
| C008 | text | MATCH | Abstract | the guarantee held | qualitative | risk-controlled pooled risk ≤ α or CI including α in every M5 cell; never 'above α' | figures/out/m5_guarantee.csv, Rule RC, 'Pooled vs α (patient-cluster CI)' |
| C009 | text | MATCH | Abstract | the gain was confirmed at the far and near levels | qualitative | Track M: ctrl_r1r3 5/12 and c_r1r3_lcs 5/12 cells better, all at far / near; none at very near | figures/out/m5_decisions.csv (family confirmatory) |
| C010 | text | NOT FOUND | 1 | top-1 accuracy in oral pathology from 46.5% to 58.5% ... 28 pathologists | 46.5%; 58.5%; 28 | literature value (Herdiantoputri et al., 2025); not in the repository | — |
| C011 | text | MATCH | 1 | top-1 macro-F1 of 0.689 on 60 diagnoses (Lei et al., 2026) | 0.689; 60 | 0.689; 60 | configs/m5.yaml line 129 (closed_set_sanity.lei_2026) |
| C012 | text | NOT FOUND | 1 | excludes all diagnoses with fewer than four patients (Lei et al., 2026) | four | literature value; not in the repository | — |
| C013 | text | NOT FOUND | 1 | identified ... with 88–98% accuracy (Kömen et al., 2026) | 88–98% | literature value; not in the repository | — |
| C014 | text | MATCH | 1 | five training-free repair methods | 5 | Reinhard, centring, ComBat, Z-norm, local recalibration | docs/methodology.md §9 |
| C015 | text | MATCH | 1 | 1,243 independent patients from 94 hospitals | 1,243; 94 | 1,243; 94 | figures/out/table_demographics.csv |
| C016 | text | NOT FOUND | 2.1 | identify the hospital with 99.95% accuracy (Zech et al., 2018) | 99.95% | literature value; not in the repository | — |
| C017 | text | NOT FOUND | 2.1 | internal AUC of 0.99 to 0.70–0.76 (DeGrave et al., 2021) | 0.99; 0.70–0.76 | literature value; not in the repository | — |
| C018 | text | NOT FOUND | 2.1 | overestimate generalisation by about 20% (Ong Ly et al., 2024) | 20% | literature value; not in the repository | — |
| C019 | text | NOT FOUND | 2.2 | four retrieval systems on seven datasets with 2,476 patients (Lahr et al., 2025) | 4; 7; 2,476 | literature value; not in the repository | — |
| C020 | text | NOT FOUND | 2.2 | Fleiss’ κ = 0.131 (Shang et al., 2023) | 0.131 | literature value; not in the repository (0.131 elsewhere in the repo is unrelated) | — |
| C021 | text | WORDING | 2.2 | about 44% top-1 macro-F1 on 117 TCGA subtypes (Alfasly et al., 2025) | 44%; 117 | 44% and '117 subtypes, 23 organs' are in the repository (mosaic + UNI); its metric is not confirmed to be macro-F1 | configs/m5_run.yaml line 92; figures/out/m5_closed_set.md; docs/concepts.md line 67; docs/deviations.md A10 (reviewer correction) |
| C022 | text | NOT FOUND | 2.2 | among ten pipelines on 9,387 TCGA slides, TITAN achieved 0.689 | 10; 9,387; 0.689 | 0.689 matches configs/m5.yaml; 'ten pipelines' and 9,387 slides are not in the repository | configs/m5.yaml line 129 |
| C023 | text | NOT FOUND | 2.3 | only one of ten models (De Jong et al., 2025) | 1 of 10 | literature value | — |
| C024 | text | NOT FOUND | 2.3 | weaker models dropped by 6–8% (Kömen et al., 2026) | 6–8% | literature value | — |
| C025 | text | NOT FOUND | 2.3 | five scanners from 81.8% down to 25.8% (Thiringer et al., 2026) | 5; 81.8%; 25.8% | literature value (81.8 / 25.8 elsewhere in the repo are unrelated) | — |
| C026 | text | MATCH | 2.4 | from 71.4% to 97.7% (Bhatta et al., 2025) | 71.4%; 97.7% | 71.4% → 97.7% | docs/concepts.md line 203 |
| C027 | text | NOT FOUND | 2.4 | from 85.3% to 97.5% (Dolezal et al., 2022) | 85.3%; 97.5% | literature value | — |
| C028 | text | MATCH | 2.5 | by about 28%, against about 19% for stain normalisation (Kömen et al., 2026) | 28%; 19% | ComBat +28%, Reinhard +19% | docs/methodology.md §9 table |
| C029 | text | MATCH | Table 3 | Wilcoxon p < 0.05; 1 − δ; at least 50%; at most 2 points | 0.05; 50%; 2 | as stated | docs/methodology.md §13 decision rules |
| C030 | text | MATCH | 4.1 | 30 PathoROB tiles ... up to 50 tiles in a Yottixel style mosaic | 30; 50 | 30; max_tiles 50 | docs/methodology.md §3a; configs/m5.yaml line 57 |
| C031 | text | MATCH | 4.4 | 100 quantiles of leave-one-patient-out scores ... and −∞ | 100 | 100 quantiles + −∞ | docs/methodology.md §6 step 2 |
| C032 | text | MATCH | 4.4 | the first one answering at least 10% of calibration queries | 10% | 10% (v2.3) | docs/methodology.md §6 step 4 |
| C033 | text | MATCH | 4.4 | δ = 0.05 and α ∈ {5, 10, 20}% | 0.05; 5/10/20% | as stated | docs/methodology.md §6 step 1 |
| C034 | text | MATCH | 4.4 | a simulation of 300 synthetic calibration and test samples for each configuration | 300 | runs: 300 | results/m2_threshold_simulation/config_simulation.yaml |
| C035 | text | MATCH | 4.4 | proportion of experiments with test risk higher than α was smaller than δ | < 0.05 | risk-controlled rules: at most 0.040 (hand-set up to 0.48) | results/m2_threshold_simulation/simulation.csv |
| C036 | text | MATCH | 4.4 | The 10% start finally used lies in between these starts | 10% | simulated: 30% start and n_min start | docs/deviations.md A8 |
| C037 | text | MATCH | 4.5 | 30 labelled patients ... at least 60 patients in a split | 30; 60 | as stated | docs/methodology.md §9 |
| C038 | text | MATCH | 4.5 | by at least half without decreasing closed set accuracy by more than two points | 50%; 2 | as stated | docs/methodology.md §13 (RQ3) |
| C039 | text | MATCH | 5.1 | 60,690 tiles of size 256 x 256 pixels (30 tiles per slide) from 2,023 diagnostic slides of 2,022 patients | 60,690; 256; 30; 2,023; 2,022 | as stated | docs/methodology.md §2 table |
| C040 | text | MATCH | 5.1 | 21 cancer types ... 26 source centres | 21; 26 | as stated | docs/methodology.md §2 table |
| C041 | text | MATCH | 5.1 | 19 hospitals and 4 commercial tissue brokers | 19; 4 | 23 canonical sites, 4 brokers | results/splits_v23/*.csv (hospital, broker); configs/hospitals_tcga.yaml |
| C042 | text | MATCH | 5.1 | ranging from 23 to 270 patients | 23–270 | READ 23 … BRCA 270 | results/m6e_late_metrics/rarity_terciles.csv (dataset study) |
| C043 | text | MATCH | 5.1 | four hospitals provided the same four diagnoses | 4 × 4 | TCGA 4×4 design | docs/methodology.md §8; configs/m4a_tcga4x4.yaml |
| C044 | text | MATCH | 5.1 | 1,260 additional TCGA patients ... (up to 60 per diagnosis) | 1,260; 60 | 1,260 selected, 60 per diagnosis | reports/M5_tcga_slides.md (cohort table); docs/paper_statements.md |
| C045 | text | MATCH | 5.1 | tiled at 20x | 20x | read at ≤ 0.5 µm/px (20x equivalent) | configs/m5.yaml lines 50–51 |
| C046 | text | MATCH | 5.1 | 1,243 patients could be analysed ... 94 hospitals | 1,243; 94 | as stated | figures/out/table_demographics.csv |
| C047 | text | MATCH | 5.1 | we extracted them ourselves ... for the other 62 slides | 62 | 62 slides (60 of them in the main set) | reports/M5_tcga_slides.md (Phase 3; 'own' row) |
| C048 | text | MATCH | 5.1 | cosine similarity ≥ 0.9999993 | 0.9999993 | ≥ 0.9999993 | reports/M5_tcga_slides.md (Track T code check) |
| C049 | text | MATCH | 5.1 | network intermediary (11 hospitals, 141 patients) | 11; 141 | 11 / 141 | figures/out/m5_group_b.md; docs/deviations.md B16 |
| C050 | text | MATCH | 5.1 | 22 of 60 were from metastases | 22 of 60 | 22 (37%) | figures/out/m5_cohort.md (SKCM) |
| C051 | text | MATCH | 5.1 | Seventeen patients were removed | 17 | 17 | figures/out/m5_exclusions.md |
| C052 | text | MATCH | 5.2 | average pooled to 1,024 dimensions ... default resolution of 448 pixels | 1,024; 448 | as stated | configs/encoders/resnet50.yaml; configs/encoders/conch_v15.yaml |
| C053 | text | MATCH | 5.3 | For each level there were 10 random splits | 10 | seeds 0–9 | results/splits_v23/ |
| C054 | text | WORDING | 5.3 | archive, calibration and test set with roughly 60, 20 and 20% respectively | 60 / 20 / 20% | 60/20/20 is the split of seen-site MATCH patients (realised 60.0–60.4 / 20.3–20.8 / 19.2–19.4%); no-match patients are split 50/50 into calibration / test, and Group B hospitals are test-only. Of all patients: archive 34–41%, calibration 21–26%, seen-site test 20–24%, Group B 15–20% | results/splits_v23/config_splits.yaml (match_shares, nomatch_shares); results/splits_v23/*_seed*.csv role counts (reviewer correction) |
| C055 | text | MATCH | 5.3 | Roughly half of the test queries are no-match | about 50% | 41.4–46.6% | figures/out/stage1_patient_baselines.csv, No-match share (%) |
| C056 | text | MATCH | 5.3 | at least 10 patients at the seen hospitals ... at least 60 no-match patients in Group B | 10; 60 | as stated | docs/methodology.md §8 |
| C057 | text | MATCH | 5.3 | For seed 0 Group B contained 314 patients from 6 hospitals | 314; 6 | 314; 6 | figures/out/table_demographics.csv, row 'far, seed 0: unseen-site test (Group B)' |
| C058 | text | MATCH | 5.5 | seeds 400–409 ... seeds 500–509 ... seeds 200–209 ... seeds 300–309 | seed ranges | as stated | results/vault/splits, results/m5/splits, results/m7/splits_eval, explore/ (sandbox) |
| C059 | text | MATCH | 5.5 | after 45 attempts covering 50 candidate scores | 45; 50 | 45 attempts / 50 scores | explore/X2_summary.md line 5; docs/methodology.md v2.14 |
| C060 | text | MISMATCH | 5.7 | The method has been updated from v2.0 to v2.20 | v2.0 → v2.20 | v1 (Oct 2026) → v2.21 (Dec 2026; the M6e late-additions entry) | docs/methodology.md, Version history |
| C061 | text | MATCH | 5.7 | the proportion of Group B was set to 15% (the first possible value in the ordered list 15, 20, 25, 30%) | 15% | 0.15 (tried: 0.15) | figures/out/m5_splits.md; reports/M5_tcga_slides.md |
| C062 | text | MATCH | 5.8 | laptop GPU (NVIDIA RTX 3050 Ti, 4 GB) ... about 1.3 TB of whole slide images | 4 GB; 1.3 TB | as stated | CLAUDE.md (Hardware); docs/release/README.md |
| C063 | text | MATCH | 5.8 | Level 1 ... in about 8 minutes | 8 min | ~8 min | REPRODUCE.md (level 1 row) |
| C064 | text | MISMATCH | 5.8 | able to reproduce 653 of 653 result files byte-identical | 653 of 653 | 687 of 687 (current; 653 was the M6b count) | REPRODUCE.md level 1 row; reports/P1_paper_assets.md |
| C065 | text | WORDING | 5.8 | 704 of 704 per query result files with zero difference for ResNet-50 | 704 of 704 | PASS 704/704, max \|diff\| 0, but the 704 files are all level-2 outputs (per-query tables, thresholds, split metrics), not only per-query files | reports/M6_replication.md line 138 |
| C066 | text | MATCH | 5.8 | minimum cosine similarity 0.9999998 | 0.9999998 | 0.99999988 (ResNet-50), 0.99999976 (CONCHv1.5) | results/m6_check_resnet50_n300/check.json; results/m6_check_conch_v15_n300/check.json |
| C067 | text | RANGE CHECK | 6.1 | top-5 macro-F1 ... between 0.71–0.83 ... compared to 0.50–0.56 for ResNet-50 | 0.71–0.83; 0.50–0.56 | pathology encoders 0.710–0.834 (9 cells); ResNet-50 0.501–0.562 (3 cells) | figures/out/stage1_patient_baselines.csv, Top-5 macro-F1 |
| C068 | text | MATCH | 6.1 | 53.0% [50.8, 55.3] for CONCHv1.5 at far level | 53.0 [50.8, 55.3] | 53.0 [50.8, 55.3] | figures/out/stage1_patient_baselines.csv, CONCHv1.5 far |
| C069 | text | RANGE CHECK | 6.1 | 50–55% for all pathology encoders and 66–67% for ResNet-50 | 50–55%; 66–67% | 49.7–54.7% (9 cells); 66.3–67.4% (3 cells) | figures/out/stage1_patient_baselines.csv, No-refusal risk (%) |
| C070 | text | DERIVED | 6.1 | The majority of these incorrect responses corresponded to no-match queries | > 50% | no-match share / no-refusal risk = 61–85% of errors (e.g. CONCHv1.5 far 42.6 / 53.0 = 80%; ResNet-50 very near 41.4 / 66.3 = 62%) | figures/out/stage1_patient_baselines.csv |
| C071 | text | RANGE CHECK | 6.1 | which constitute 41–47% of the test sets | 41–47% | 41.4–46.6% | figures/out/stage1_patient_baselines.csv, No-match share (%) |
| C072 | text | MATCH | 6.1 | from 17.5% ... to 23.4% and 38.4% ... and from 21.3% to 33.0% and 58.0% | 6 values | as Table 8 | paper/tables/table8_rarity.csv (from results/m6e_late_metrics/breakdown_rarity.csv) |
| C073 | text | MATCH | 6.1 | CONCHv1.5 at the far level was 41% (seen) and 67% (unseen), compared to 14% and 17% | 41; 67; 14; 17 | 0.410; 0.672; 0.141; 0.173 | results/m6e_late_metrics/breakdown_rarity.csv (study, primary, conch_v15, far, match) |
| C074 | text | MATCH | 6.2 | Both r₂ and r₃ outperform closeness for ResNet-50 at all levels | 6 of 6 | signal met in all 6 ResNet-50 rows | figures/out/rq1_decision.csv (patient v2.3) |
| C075 | text | MATCH | 6.2 | Only CONCHv1.5 r₃ at far level and Virchow2 at near level satisfy the condition | 3 rows | CONCHv1.5 far r₃; Virchow2 near r₂ and r₃ | figures/out/rq1_decision.csv |
| C076 | text | MATCH | 6.2 | UNI2-h’s r₁ performs better than both at all levels | 6 of 6 | r₂ and r₃ 'worse' on AUROC in all 6 UNI2-h rows | figures/out/rq1_decision.csv |
| C077 | text | MATCH | 6.2 | primary scores ... r₁ for CONCHv1.5 and UNI2-h and r₃ for Virchow2 and ResNet-50 | — | as stated | figures/out/primary_score.json |
| C078 | text | RANGE CHECK | 6.2 | CONCHv1.5 with r₁ achieves a test risk of 4.3–8.1% | 4.3–8.1% | 4.32 (far), 5.56 (near), 8.08% (very near) | results/m2b_stage1/summary.csv (conch_v15, r1, risk_controlled, α 0.1, metric risk) |
| C079 | text | RANGE CHECK | 6.2 | covers only 3.6–11.8% of the queries | 3.6–11.8% | 3.62, 11.79, 3.66% | results/m2b_stage1/summary.csv (metric coverage, α 0.1) |
| C080 | text | RANGE CHECK | 6.2 | can be certified in 3 to 7 out of 10 splits for each level | 3–7 | 3 (far), 7 (near), 3 (very near) | results/m2b_stage1/summary.csv (10 − n_not_certifiable) |
| C081 | text | RANGE CHECK | 6.2 | Coverage increases to 11.0–26.1% for α = 20% | 11.0–26.1% | 10.97, 26.13, 16.36% | results/m2b_stage1/summary.csv (coverage, α 0.2) |
| C082 | text | MATCH | 6.2 | No certification ... ResNet-50 at α = 10% ... Virchow2 at α = 10% and UNI2-h at the very-near level | 0 seeds | n_certified_seeds 0 in those cells (UNI2-h very near: at α = 10%) | results/m6e_late_metrics/operating_point.csv (study, primary, seen) |
| C083 | text | MATCH | 6.2 | Mahalanobis ... CONCHv1.5 0.913 vs 0.840, UNI2-h 0.954 vs 0.907, Virchow2 0.940 vs 0.857, ResNet-50 0.744 vs 0.664 | 8 values | as stated (far, seen; best of r₁–r₃) | results/m2b_stage1/summary.csv (metric auroc); docs/deviations.md B5 |
| C084 | text | MATCH | 6.2 | it was worse than r₁ at the near level for the pathology encoders | 3 cells | 0.691 < 0.809; 0.760 < 0.888; 0.733 < 0.747 | results/m2b_stage1/summary.csv (near, auroc) |
| C085 | text | MATCH | 6.2 | FPIR remained at or below 0.7% for α = 10% and 7.5% for α = 20% | 0.7%; 7.5% | max 0.7% (α 10%), 7.5% (α 20%, Virchow2 very near unseen) | results/m6e_late_metrics/operating_point.csv (study, primary) |
| C086 | text | RANGE CHECK | 6.2 | FNIR was 79–100% for α = 10% and 44–100% for α = 20% | 79–100%; 44–100% | α 10%: 79.0–100%; α 20%: 43.6–100% (both sites) | results/m6e_late_metrics/operating_point.csv |
| C087 | text | RANGE CHECK | 6.2 | (by 0.001–0.044; confidence interval excluding zero in 17 of 24 cells) | 0.001–0.044; 17/24 | diff 0.001–0.044; diff_lo > 0 in 17 of 24 | results/m6e_late_metrics/selective_f1.csv (study, primary) |
| C088 | text | MATCH | 6.2 | e.g. from 0.710 to 0.739 for Virchow2 at the far level | 0.710 → 0.739 | 0.710 → 0.739 (seen sites) | figures/out/late_selective_f1.csv |
| C089 | text | MATCH | 6.3 | 0 of 18 runs for CONCHv1.5 and 2 of 20 for UNI2-h at α = 10%, and 2 of 56 and 3 of 64 at α = 20% | 4 counts | 0/18; 2/20; 2/56; 3/64 | figures/out/rq1_rule_pooled.csv (patient v2.3, RC) |
| C090 | text | WORDING | 6.3 | stayed within the allowed δ = 5% in all cases with sufficient runs (e.g. ... 2 of 20 for UNI2-h) | ≤ 5% | UNI2-h α 10%: 2/20 = 10% [CP 1.2, 31.7]: consistent with δ (CI includes 5%), not below it; UNI2-h α 5% (2/5) is not consistent | figures/out/rq1_rule_pooled.csv, 'RC consistent with ≤ δ' |
| C091 | text | RANGE CHECK | 6.3 | the proportion of runs where the risk was above α was 34–60% | 34–60% | 33.8–60.0% (pathology encoders, α 10% and 20%); ResNet-50: 4/4 = 100% at α 10%, 47.8% at α 20%; the sentence does not name the encoders | figures/out/rq1_rule_pooled.csv, HS column |
| C092 | text | MATCH | 6.3 | Fisher exact test ... p ≤ 0.003 at α = 10% for CONCHv1.5, UNI2-h and Virchow2 | ≤ 0.003 | 0.0016, 0.0030, 0.0016 | figures/out/rq1_rule_pooled.csv |
| C093 | text | DERIVED | 6.3 | above α in 3 of 79, 2 of 236 and 0 of 110 ... 155 of 463 | 4 counts | sums over 'Seeds with risk > α': 30% start 3/79, n_min start 2/236, SGR 0/110, hand-set without early stop 155/463 | figures/out/stage1_patient_level2_sensitivity.csv |
| C094 | text | RANGE CHECK | 6.4 | point estimates between −0.02 and +0.06 | −0.02 to +0.06 | −0.018 to +0.059 (9 pathology-encoder primary cells) | figures/out/stage2_main_rq2_decision.csv |
| C095 | text | WORDING | 6.4 | Using the pre-registered patient bootstrap, a drop was declared for CONCHv1.5 at near ... and very-near | 2 cells | the patient bootstrap also declared drops for UNI2-h near and Virchow2 far, near and very near (and ResNet-50 at all levels) | figures/out/stage2_main_rq2_decision.csv, 'Degradation declared (§13)' |
| C096 | text | MATCH | 6.4 | near (0.048 [0.025, 0.073]) and very-near (0.059 [0.032, 0.085]) | 2 CIs | as stated | figures/out/stage2_main_rq2_decision.csv (CONCHv1.5 r₁) |
| C097 | text | MATCH | 6.4 | these confidence intervals contained zero ([−0.025, 0.107] and [−0.046, 0.118]) | 2 CIs | as stated | figures/out/stage2_main_rq2_decision.csv, 'ΔAUROC cluster CI' |
| C098 | text | MATCH | 6.4 | Virchow2 at very-near level (0.054 [0.001, 0.197]) ... ResNet-50 at far (0.065 [0.024, 0.126]) and near (0.078 [0.032, 0.160]) | 3 values + CIs | as stated (cluster CIs) | figures/out/stage2_main_rq2_decision.csv |
| C099 | text | MATCH | 6.4 | The frozen risk controlled thresholds did not go above α ... in any cell with sufficient certified splits | 0 cells | no counted 'above α' (only 'few seeds, not counted') | figures/out/stage2_main_rq2_decision.csv, 'Unseen risk' |
| C100 | text | MATCH | 6.4 | a drop was concluded in 32 ... 12 ... 24 ... 7 | 32; 12; 24; 7 of 48 | as stated | figures/out/stage2_main_rq2_sensitivity.csv |
| C101 | text | WORDING | 6.4 | Excluding the largest unseen hospital, the sign ... was preserved for 37 of 48 | 37 of 48 | 37/48 = sign kept when ANY one Group B hospital is left out (each in turn), not only the largest | figures/out/stage2_main_loho.csv, last column |
| C102 | text | MATCH | 6.4 | For the balanced 4 × 4 subset ... a drop was concluded in 9 of 64 | 9 of 64 | 9 / 64 | figures/out/stage2_tcga4x4_rq2_decision.csv |
| C103 | text | MATCH | 6.4 | smallest adjusted p = 0.072, ResNet-50 vs UNI2-h, proportion of margin lost at the far level | 0.072 | 0.072 | figures/out/m3_h6_pairs.csv |
| C104 | text | MATCH | 6.5 | all 86 repair-cell combinations were tested and found to be “does not work” | 86 | 86 'does not work' of 204 rows (57 no degradation, 54 not computable, 7 no gap) | figures/out/stage3_rq3_decision.csv |
| C105 | text | MATCH | 6.5 | For the cluster bootstrap, all 16 testable combinations were not successful | 16 | 16 'does not work' | figures/out/stage3_rq3_decision.csv, 'RQ3 verdict, cluster' |
| C106 | text | MATCH | 6.5 | on average only 1.9 (range 1–3) ... and 1.4 (1–2) for 50 | 1.9; 1–3; 1.4; 1–2 | as stated | figures/out/stage3_recalibration.csv |
| C107 | text | RANGE CHECK | 6.5 | at most 10 of 57 hospital-splits with 30 cases and 18 of 42 with 50 cases ... never for ResNet-50 | 10/57; 18/42 | 30 cases 0–10 of 57; 50 cases 0–18 of 42; ResNet-50 0 everywhere | figures/out/stage3_recalibration.csv |
| C108 | text | MATCH | 6.5 | For α = 10% it was almost never certifiable | qualitative | 0/57 (30), 0–3/42 (50), 0/30 (pooled) | figures/out/stage3_recalibration.csv |
| C109 | text | MATCH | 6.6 | Just 1 of 36 encoder/level/score combinations satisfied the decision rule | 1 of 36 | 1/36 | figures/out/m7_decisions.csv; reports/M7_new_scores.md |
| C110 | text | MATCH | 6.6 | c₁₃ ... in 7 of 12 ... c₁₃ₗ in 9 of 12 | 7/12; 9/12 | as stated | figures/out/vault_decisions.md |
| C111 | text | MATCH | 6.6 | outperformed in all cells for CONCHv1.5 and Virchow2 on all three levels | 12 cells | both candidates better in every CONCHv1.5 and Virchow2 cell | figures/out/vault_primary.csv, 'Better at site' |
| C112 | text | RANGE CHECK | 6.6 | with AURC improvements of 0.026–0.112 | 0.026–0.112 | ΔAURC −0.026 to −0.112 over CONCHv1.5 and Virchow2, both candidates, both sites (24 rows) | figures/out/vault_primary.csv |
| C113 | text | WORDING | 6.6 | from about 1–6% using the best single score to about 14–25% using the combined scores | 1–6% → 14–25% | 14–25% is r₁+r₃+layers only; r₁+r₃ gives 9–20% (pathology encoders) | results/vault/eval/decision/scores.csv, coverage_0.1 |
| C114 | text | MATCH | 6.6 | For CONCHv1.5 on unseen hospitals it went from 6% to 22% | 6% → 22% | 6 → 22 (c₁₃ₗ) | figures/out/pres_vault (results/vault/eval/decision/scores.csv) |
| C115 | text | MATCH | 6.6 | ResNet-50 could still not be certified at α = 10% | 0 | coverage 0 for every ResNet-50 score | results/vault/eval/decision/scores.csv |
| C116 | text | MATCH | 6.6 | improved the AURC for seen hospitals in 8 of 12 cells but never for unseen ... failed ... in all cells | 8/12; 0/12 | as stated | figures/out/vault_secondary.csv; reports/V1_vault.md |
| C117 | text | MATCH | 6.6 | superior to the primary score in all 12 cells, but to c₁₃ₗ in only 3 cases (all for ResNet-50) | 12/12; 3/12 | as stated | figures/out/vault_secondary.csv |
| C118 | text | MATCH | 6.6 | at four times the extraction cost | 4× | about 4× extraction | reports/V1_vault.md |
| C119 | text | MATCH | 6.7 | 7.7% for CONCHv1.5, 2.4% for UNI2-h, 3.4% for Virchow2 and 5.8% for TITAN | 4 values | 0.077, 0.024, 0.034, 0.058 | figures/out/m5_guarantee.csv (RC, α 0.10, pooled risk) |
| C120 | text | WORDING | 6.7 | The hand-set rule was above α for TITAN for all α values (Figs. 12–13) | 3 cells | correct (HS 'above α' at 5, 10, 20%), but Figs. 12–13 do not show it: the guarantee check is Supplementary item S25 | figures/out/m5_guarantee.csv; paper/supplement/CONTENTS.md (S25) |
| C121 | text | WORDING | 6.7 | c₁₃ and c₁₃ₗ each outperformed the primary score in 5 of 12 encoder-level cells, for the three pathology encoders on the far and near levels | 5/12 each | counts correct; not every pathology-encoder far / near cell: c₁₃ misses Virchow2 near, c₁₃ₗ misses CONCHv1.5 far | figures/out/m5_decisions.csv (confirmatory) |
| C122 | text | MATCH | 6.7 | TITAN performed best in distinguishing match and no-match queries among all encoders | qualitative | TITAN r₁ AUROC 0.986 / 0.956 / 0.749 (seen) vs best Track M score 0.925 / 0.927 / 0.642 | results/m5/eval/main/track_{t,m}/seen/summary.csv |
| C123 | text | MISMATCH | 6.7 | the layer consensus extension even reached up to 28% of answered queries on unseen hospitals | 28% | TITAN r₁+r₃+layers: 23.7% (mean over levels, unseen; 40.2% at near); 27.6% is TITAN r₁+r₃ without layers | results/m5/eval/main/track_tl/decision/scores.csv, coverage_0.1 |
| C124 | text | MATCH | 6.7 | the combined scores did not pass the test for TITAN | 0/3 | ctrl_r1r3 0/3; layer extension 0/3 | figures/out/m5_decisions.csv; figures/out/m5_titan_lcs.md |
| C125 | text | MATCH | 6.7 | tile consensus ... failed to reproduce (0 of 12 cells) | 0/12 | 0/12 | figures/out/m5_decisions.csv |
| C126 | text | MATCH | 6.7 | multi-model consensus again outperformed the primary score in 8 of 12 cells, and c₁₃ₗ only for ResNet-50 (2 of 12) | 8/12; 2/12 | as stated | figures/out/m5_secondary.md |
| C127 | text | MATCH | 6.7 | r₁ AUROC at seen hospitals 0.986, 0.956 and 0.749 versus 0.892, 0.871 and 0.642 | 6 values | as stated | results/m5/eval/main/track_{t,m}/seen/summary.csv (r1, auroc); docs/deviations.md B19 |
| C128 | text | MATCH | 6.7 | Top-1 closed-set macro-F1 ... between 0.59 and 0.90 | 0.59–0.90 | 0.59–0.90 | figures/out/m5_closed_set.md |
| C129 | text | MATCH | 6.7 | changed four degradation flags and one confirmatory decision | 4; 1 | as stated | figures/out/m5_sensitivity.md; docs/deviations.md B13 |
| C130 | text | WORDING | 7.1 | More than half of the responses were incorrect when no query was refused | > 50% | 49.7–54.7% (pathology encoders; UNI2-h very near 49.7%), 66–67% (ResNet-50) | figures/out/stage1_patient_baselines.csv |
| C131 | text | MATCH | Table 6 | H1 ... 50–55% wrong answers without refusal (pathology encoders) | 50–55% | 49.7–54.7% | figures/out/stage1_patient_baselines.csv |
| C132 | text | MATCH | Table 6 | H2 ... combined scores better in 7–9 of 12 vault cells | 7–9 of 12 | 7/12, 9/12 | figures/out/vault_decisions.md |
| C133 | text | MATCH | Table 6 | H3 ... except Virchow2 very near | — | only pathology-encoder cluster drop: Virchow2 very near | figures/out/stage2_main_rq2_decision.csv, cluster |
| C134 | text | MATCH | Table 6 | H4 ... ResNet-50 drop established at far and near; paired encoder test not significant after Holm | — | as stated | figures/out/stage2_main_rq2_decision.csv; figures/out/m3_h6_pairs.csv |
| C135 | text | MATCH | Table 6 | H5 ... no repair met the rule in any cell | 0 | 0 'works' (patient and cluster) | figures/out/stage3_rq3_decision.csv |
| C136 | text | MATCH | 7.2 | an entirely separate group of 1,243 patients | 1,243 | 1,243 | figures/out/table_demographics.csv |
| C137 | text | MATCH | 7.2 | the combined scores increased this to about one in five queries | ≈ 20% | 14–25% (c₁₃ₗ) | results/vault/eval/decision/scores.csv |
| C138 | text | WORDING | 7.2 | The hand-set rule overshot its target in a third to a half of its runs | a third to a half | 33.8–60.0% | figures/out/rq1_rule_pooled.csv |
| C139 | text | DERIVED | 7.2 | vote errors were two to three times higher than for common diagnoses | 2–3× | rare / common: 38.4 / 17.5 = 2.2 (seen), 58.0 / 21.3 = 2.7 (unseen) | paper/tables/table8_rarity.csv |
| C140 | text | MATCH | 7.3 | This repair lost as much as plain centring, but it moved the hospital mean only slightly | qualitative | as stated | reports/M4b_stage3_patient.md lines 15, 195 (oracle addendum) |
| C141 | text | MATCH | 8.1 | an independent cohort of 1,243 patients from 94 hospitals | 1,243; 94 | as stated | figures/out/table_demographics.csv |
| C142 | text | MATCH | 8.1 | from a few percent to roughly a fifth of all queries at α = 10% | few % → ≈ 20% | 1–6% → 14–25% | results/vault/eval/decision/scores.csv |
| C143 | text | NOT FOUND | 8.2 | Fleiss' κ = 0.131; Shang et al., 2023 | 0.131 | literature value | — |
| C144 | text | MATCH | 8.2 | about a fifth of the queries with the guarantee at α = 10% | ≈ 20% | 14–25% | results/vault/eval/decision/scores.csv |
| C145 | text | MATCH | 8.2 | after 45 attempts on separate exploration splits | 45 | 45 | explore/X2_summary.md |
| C146 | text | WORDING | 5.7 | Three optional tests were not performed: a closed-set cross-site test on Camelyon ... | 3 | counts match (deviations A4–A6, A12), but Camelyon was a planned data role (methodology v2.2 §2), not an optional test; CHIME and CONCHv1.5 at 224 px were optional | docs/methodology.md §2; docs/deviations.md A4–A6 |
| C147 | text | MATCH | 5.7 | Two descriptive scores from the pre-registered set (r₄ and class-normalised closeness) were not calculated | 2 | r₄ and CN | docs/deviations.md A12 |
| C148 | text | MATCH | 5.7 | Three planned metrics were calculated only after all other results were known | 3 | selective macro-F1, breakdown, frozen-threshold FNIR | docs/deviations.md A1–A3 |
| C149 | text | WORDING | Abstract / 8.1 | kept the error rate below its target on new test patients | qualitative | holds at α = 10% and 20% (Fig. 8); at α = 5% UNI2-h (2/5 runs) is not consistent with δ, and α = 5% is rarely certifiable | figures/out/rq1_rule_pooled.csv |
| C150 | text | WORDING | 6.5 | all 86 repair-cell combinations were tested | 86 | 86 'does not work' is right; 54 further combinations were not computable (< 3 seeds) and 57 had no declared degradation | figures/out/stage3_rq3_decision.csv |
| C151 | text | MATCH | Fig. 8 | at alpha = 10% and 20% ... patient-cluster bootstrap 95% CI | 10/20% | as plotted | figures/fig_presentation.py (pres_rq1_guarantee) |
| C152 | text | MATCH | Fig. 10 | (alpha = 20%; Z-norm and local recalibration) ... patient-bootstrap 95% CI | 20% | α = 0.2 | figures/fig_stage3.py line 46 |
| C153 | text | MATCH | Fig. 13 | alpha = 10% (top) and 20% (bottom) ... patient-bootstrap 95% CI | 10/20% | as plotted | figures/fig_m5.py (m5_fig_coverage) |
| C154 | text | MATCH | Fig. 7 | the CIs of the operating points are given in Supplementary Table S04 | S04 | S04 = Level-2 metrics, main rules, seen sites | paper/supplement/CONTENTS.md |
| C155 | text | MATCH | Fig. 11 | seeds 400-409 ... The certified-seed counts are in Supplementary item S22 | S22 | S22 = vault certified seeds | paper/supplement/CONTENTS.md |
| C156 | table cell | MATCH | Table 2 | row 1 (PathoROB-TCGA cohort (all study patients), 2,022), column 'Patients (range over seeds)' | 2,022 | 2,022 | paper/tables/table2_demographics.csv row 1, column 'Patients (range over seeds)' (checked against the committed output by paper/check_assets.py) |
| C157 | table cell | MATCH | Table 2 | row 1 (PathoROB-TCGA cohort (all study patients), 2,022), column 'Age, median [IQR]' | 61 [51–70] | 61 [51–70] | paper/tables/table2_demographics.csv row 1, column 'Age, median [IQR]' (checked against the committed output by paper/check_assets.py) |
| C158 | table cell | MATCH | Table 2 | row 1 (PathoROB-TCGA cohort (all study patients), 2,022), column 'Female, %' | 49.4 | 49.4 | paper/tables/table2_demographics.csv row 1, column 'Female, %' (checked against the committed output by paper/check_assets.py) |
| C159 | table cell | MATCH | Table 2 | row 1 (PathoROB-TCGA cohort (all study patients), 2,022), column 'Missing age / sex' | 0 / 0 | 0 / 0 | paper/tables/table2_demographics.csv row 1, column 'Missing age / sex' (checked against the committed output by paper/check_assets.py) |
| C160 | table cell | MATCH | Table 2 | row 1 (PathoROB-TCGA cohort (all study patients), 2,022), column 'Hospitals' | 23 | 23 | paper/tables/table2_demographics.csv row 1, column 'Hospitals' (checked against the committed output by paper/check_assets.py) |
| C161 | table cell | MATCH | Table 2 | row 1 (PathoROB-TCGA cohort (all study patients), 2,022), column 'Diagnoses' | 21 | 21 | paper/tables/table2_demographics.csv row 1, column 'Diagnoses' (checked against the committed output by paper/check_assets.py) |
| C162 | table cell | MATCH | Table 2 | row 2 (far, seed 0: unseen-site test (Group B), 314 (309–406)), column 'Patients (range over seeds)' | 314 (309–406) | 314 (309–406) | paper/tables/table2_demographics.csv row 2, column 'Patients (range over seeds)' (checked against the committed output by paper/check_assets.py) |
| C163 | table cell | MATCH | Table 2 | row 2 (far, seed 0: unseen-site test (Group B), 314 (309–406)), column 'Age, median [IQR]' | 61 [50–69] | 61 [50–69] | paper/tables/table2_demographics.csv row 2, column 'Age, median [IQR]' (checked against the committed output by paper/check_assets.py) |
| C164 | table cell | MATCH | Table 2 | row 2 (far, seed 0: unseen-site test (Group B), 314 (309–406)), column 'Female, %' | 54.1 | 54.1 | paper/tables/table2_demographics.csv row 2, column 'Female, %' (checked against the committed output by paper/check_assets.py) |
| C165 | table cell | MATCH | Table 2 | row 2 (far, seed 0: unseen-site test (Group B), 314 (309–406)), column 'Missing age / sex' | 0 / 0 | 0 / 0 | paper/tables/table2_demographics.csv row 2, column 'Missing age / sex' (checked against the committed output by paper/check_assets.py) |
| C166 | table cell | MATCH | Table 2 | row 2 (far, seed 0: unseen-site test (Group B), 314 (309–406)), column 'Hospitals' | 6 | 6 | paper/tables/table2_demographics.csv row 2, column 'Hospitals' (checked against the committed output by paper/check_assets.py) |
| C167 | table cell | MATCH | Table 2 | row 2 (far, seed 0: unseen-site test (Group B), 314 (309–406)), column 'Diagnoses' | 15 | 15 | paper/tables/table2_demographics.csv row 2, column 'Diagnoses' (checked against the committed output by paper/check_assets.py) |
| C168 | table cell | MATCH | Table 2 | row 3 (M5 analysis set (GDC whole slides), 1,243), column 'Patients (range over seeds)' | 1,243 | 1,243 | paper/tables/table2_demographics.csv row 3, column 'Patients (range over seeds)' (checked against the committed output by paper/check_assets.py) |
| C169 | table cell | MATCH | Table 2 | row 3 (M5 analysis set (GDC whole slides), 1,243), column 'Age, median [IQR]' | 60 [50–70] | 60 [50–70] | paper/tables/table2_demographics.csv row 3, column 'Age, median [IQR]' (checked against the committed output by paper/check_assets.py) |
| C170 | table cell | MATCH | Table 2 | row 3 (M5 analysis set (GDC whole slides), 1,243), column 'Female, %' | 45.2 | 45.2 | paper/tables/table2_demographics.csv row 3, column 'Female, %' (checked against the committed output by paper/check_assets.py) |
| C171 | table cell | MATCH | Table 2 | row 3 (M5 analysis set (GDC whole slides), 1,243), column 'Missing age / sex' | 12 / 1 | 12 / 1 | paper/tables/table2_demographics.csv row 3, column 'Missing age / sex' (checked against the committed output by paper/check_assets.py) |
| C172 | table cell | MATCH | Table 2 | row 3 (M5 analysis set (GDC whole slides), 1,243), column 'Hospitals' | 94 | 94 | paper/tables/table2_demographics.csv row 3, column 'Hospitals' (checked against the committed output by paper/check_assets.py) |
| C173 | table cell | MATCH | Table 2 | row 3 (M5 analysis set (GDC whole slides), 1,243), column 'Diagnoses' | 21 | 21 | paper/tables/table2_demographics.csv row 3, column 'Diagnoses' (checked against the committed output by paper/check_assets.py) |
| C174 | table cell | MATCH | Table 4 | row 1 (CONCHv1.5, far), column 'No-refusal risk (%)' | 53.0 [50.8, 55.3] | 53.0 [50.8, 55.3] | paper/tables/table4_closed_set.csv row 1, column 'No-refusal risk (%)' (checked against the committed output by paper/check_assets.py) |
| C175 | table cell | MATCH | Table 4 | row 1 (CONCHv1.5, far), column 'Top-5 macro-F1' | 0.730 [0.696, 0.750] | 0.730 [0.696, 0.750] | paper/tables/table4_closed_set.csv row 1, column 'Top-5 macro-F1' (checked against the committed output by paper/check_assets.py) |
| C176 | table cell | MATCH | Table 4 | row 1 (CONCHv1.5, far), column 'No-match share (%)' | 42.6 [40.2, 45.0] | 42.6 [40.2, 45.0] | paper/tables/table4_closed_set.csv row 1, column 'No-match share (%)' (checked against the committed output by paper/check_assets.py) |
| C177 | table cell | MATCH | Table 4 | row 2 (CONCHv1.5, near), column 'No-refusal risk (%)' | 54.7 [52.7, 56.8] | 54.7 [52.7, 56.8] | paper/tables/table4_closed_set.csv row 2, column 'No-refusal risk (%)' (checked against the committed output by paper/check_assets.py) |
| C178 | table cell | MATCH | Table 4 | row 2 (CONCHv1.5, near), column 'Top-5 macro-F1' | 0.783 [0.753, 0.800] | 0.783 [0.753, 0.800] | paper/tables/table4_closed_set.csv row 2, column 'Top-5 macro-F1' (checked against the committed output by paper/check_assets.py) |
| C179 | table cell | MATCH | Table 4 | row 2 (CONCHv1.5, near), column 'No-match share (%)' | 46.6 [44.7, 48.6] | 46.6 [44.7, 48.6] | paper/tables/table4_closed_set.csv row 2, column 'No-match share (%)' (checked against the committed output by paper/check_assets.py) |
| C180 | table cell | MATCH | Table 4 | row 3 (CONCHv1.5, very_near), column 'No-refusal risk (%)' | 51.0 [49.0, 53.2] | 51.0 [49.0, 53.2] | paper/tables/table4_closed_set.csv row 3, column 'No-refusal risk (%)' (checked against the committed output by paper/check_assets.py) |
| C181 | table cell | MATCH | Table 4 | row 3 (CONCHv1.5, very_near), column 'Top-5 macro-F1' | 0.779 [0.752, 0.799] | 0.779 [0.752, 0.799] | paper/tables/table4_closed_set.csv row 3, column 'Top-5 macro-F1' (checked against the committed output by paper/check_assets.py) |
| C182 | table cell | MATCH | Table 4 | row 3 (CONCHv1.5, very_near), column 'No-match share (%)' | 41.4 [39.4, 43.5] | 41.4 [39.4, 43.5] | paper/tables/table4_closed_set.csv row 3, column 'No-match share (%)' (checked against the committed output by paper/check_assets.py) |
| C183 | table cell | MATCH | Table 4 | row 4 (ResNet-50, far), column 'No-refusal risk (%)' | 67.4 [65.3, 69.6] | 67.4 [65.3, 69.6] | paper/tables/table4_closed_set.csv row 4, column 'No-refusal risk (%)' (checked against the committed output by paper/check_assets.py) |
| C184 | table cell | MATCH | Table 4 | row 4 (ResNet-50, far), column 'Top-5 macro-F1' | 0.501 [0.463, 0.520] | 0.501 [0.463, 0.520] | paper/tables/table4_closed_set.csv row 4, column 'Top-5 macro-F1' (checked against the committed output by paper/check_assets.py) |
| C185 | table cell | MATCH | Table 4 | row 4 (ResNet-50, far), column 'No-match share (%)' | 42.6 [40.2, 45.0] | 42.6 [40.2, 45.0] | paper/tables/table4_closed_set.csv row 4, column 'No-match share (%)' (checked against the committed output by paper/check_assets.py) |
| C186 | table cell | MATCH | Table 4 | row 5 (ResNet-50, near), column 'No-refusal risk (%)' | 66.7 [65.0, 68.6] | 66.7 [65.0, 68.6] | paper/tables/table4_closed_set.csv row 5, column 'No-refusal risk (%)' (checked against the committed output by paper/check_assets.py) |
| C187 | table cell | MATCH | Table 4 | row 5 (ResNet-50, near), column 'Top-5 macro-F1' | 0.562 [0.527, 0.577] | 0.562 [0.527, 0.577] | paper/tables/table4_closed_set.csv row 5, column 'Top-5 macro-F1' (checked against the committed output by paper/check_assets.py) |
| C188 | table cell | MATCH | Table 4 | row 5 (ResNet-50, near), column 'No-match share (%)' | 46.6 [44.7, 48.6] | 46.6 [44.7, 48.6] | paper/tables/table4_closed_set.csv row 5, column 'No-match share (%)' (checked against the committed output by paper/check_assets.py) |
| C189 | table cell | MATCH | Table 4 | row 6 (ResNet-50, very_near), column 'No-refusal risk (%)' | 66.3 [64.5, 68.2] | 66.3 [64.5, 68.2] | paper/tables/table4_closed_set.csv row 6, column 'No-refusal risk (%)' (checked against the committed output by paper/check_assets.py) |
| C190 | table cell | MATCH | Table 4 | row 6 (ResNet-50, very_near), column 'Top-5 macro-F1' | 0.515 [0.479, 0.532] | 0.515 [0.479, 0.532] | paper/tables/table4_closed_set.csv row 6, column 'Top-5 macro-F1' (checked against the committed output by paper/check_assets.py) |
| C191 | table cell | MATCH | Table 4 | row 6 (ResNet-50, very_near), column 'No-match share (%)' | 41.4 [39.4, 43.5] | 41.4 [39.4, 43.5] | paper/tables/table4_closed_set.csv row 6, column 'No-match share (%)' (checked against the committed output by paper/check_assets.py) |
| C192 | table cell | MATCH | Table 4 | row 7 (UNI2-h, far), column 'No-refusal risk (%)' | 52.2 [50.0, 54.6] | 52.2 [50.0, 54.6] | paper/tables/table4_closed_set.csv row 7, column 'No-refusal risk (%)' (checked against the committed output by paper/check_assets.py) |
| C193 | table cell | MATCH | Table 4 | row 7 (UNI2-h, far), column 'Top-5 macro-F1' | 0.741 [0.713, 0.759] | 0.741 [0.713, 0.759] | paper/tables/table4_closed_set.csv row 7, column 'Top-5 macro-F1' (checked against the committed output by paper/check_assets.py) |
| C194 | table cell | MATCH | Table 4 | row 7 (UNI2-h, far), column 'No-match share (%)' | 42.6 [40.2, 45.0] | 42.6 [40.2, 45.0] | paper/tables/table4_closed_set.csv row 7, column 'No-match share (%)' (checked against the committed output by paper/check_assets.py) |
| C195 | table cell | MATCH | Table 4 | row 8 (UNI2-h, near), column 'No-refusal risk (%)' | 52.9 [51.0, 54.8] | 52.9 [51.0, 54.8] | paper/tables/table4_closed_set.csv row 8, column 'No-refusal risk (%)' (checked against the committed output by paper/check_assets.py) |
| C196 | table cell | MATCH | Table 4 | row 8 (UNI2-h, near), column 'Top-5 macro-F1' | 0.834 [0.805, 0.850] | 0.834 [0.805, 0.850] | paper/tables/table4_closed_set.csv row 8, column 'Top-5 macro-F1' (checked against the committed output by paper/check_assets.py) |
| C197 | table cell | MATCH | Table 4 | row 8 (UNI2-h, near), column 'No-match share (%)' | 46.6 [44.7, 48.6] | 46.6 [44.7, 48.6] | paper/tables/table4_closed_set.csv row 8, column 'No-match share (%)' (checked against the committed output by paper/check_assets.py) |
| C198 | table cell | MATCH | Table 4 | row 9 (UNI2-h, very_near), column 'No-refusal risk (%)' | 49.7 [47.6, 51.8] | 49.7 [47.6, 51.8] | paper/tables/table4_closed_set.csv row 9, column 'No-refusal risk (%)' (checked against the committed output by paper/check_assets.py) |
| C199 | table cell | MATCH | Table 4 | row 9 (UNI2-h, very_near), column 'Top-5 macro-F1' | 0.813 [0.785, 0.828] | 0.813 [0.785, 0.828] | paper/tables/table4_closed_set.csv row 9, column 'Top-5 macro-F1' (checked against the committed output by paper/check_assets.py) |
| C200 | table cell | MATCH | Table 4 | row 9 (UNI2-h, very_near), column 'No-match share (%)' | 41.4 [39.4, 43.5] | 41.4 [39.4, 43.5] | paper/tables/table4_closed_set.csv row 9, column 'No-match share (%)' (checked against the committed output by paper/check_assets.py) |
| C201 | table cell | MATCH | Table 4 | row 10 (Virchow2, far), column 'No-refusal risk (%)' | 54.3 [52.0, 56.5] | 54.3 [52.0, 56.5] | paper/tables/table4_closed_set.csv row 10, column 'No-refusal risk (%)' (checked against the committed output by paper/check_assets.py) |
| C202 | table cell | MATCH | Table 4 | row 10 (Virchow2, far), column 'Top-5 macro-F1' | 0.710 [0.677, 0.729] | 0.710 [0.677, 0.729] | paper/tables/table4_closed_set.csv row 10, column 'Top-5 macro-F1' (checked against the committed output by paper/check_assets.py) |
| C203 | table cell | MATCH | Table 4 | row 10 (Virchow2, far), column 'No-match share (%)' | 42.6 [40.2, 45.0] | 42.6 [40.2, 45.0] | paper/tables/table4_closed_set.csv row 10, column 'No-match share (%)' (checked against the committed output by paper/check_assets.py) |
| C204 | table cell | MATCH | Table 4 | row 11 (Virchow2, near), column 'No-refusal risk (%)' | 54.6 [52.6, 56.6] | 54.6 [52.6, 56.6] | paper/tables/table4_closed_set.csv row 11, column 'No-refusal risk (%)' (checked against the committed output by paper/check_assets.py) |
| C205 | table cell | MATCH | Table 4 | row 11 (Virchow2, near), column 'Top-5 macro-F1' | 0.802 [0.774, 0.819] | 0.802 [0.774, 0.819] | paper/tables/table4_closed_set.csv row 11, column 'Top-5 macro-F1' (checked against the committed output by paper/check_assets.py) |
| C206 | table cell | MATCH | Table 4 | row 11 (Virchow2, near), column 'No-match share (%)' | 46.6 [44.7, 48.6] | 46.6 [44.7, 48.6] | paper/tables/table4_closed_set.csv row 11, column 'No-match share (%)' (checked against the committed output by paper/check_assets.py) |
| C207 | table cell | MATCH | Table 4 | row 12 (Virchow2, very_near), column 'No-refusal risk (%)' | 51.6 [49.5, 53.8] | 51.6 [49.5, 53.8] | paper/tables/table4_closed_set.csv row 12, column 'No-refusal risk (%)' (checked against the committed output by paper/check_assets.py) |
| C208 | table cell | MATCH | Table 4 | row 12 (Virchow2, very_near), column 'Top-5 macro-F1' | 0.785 [0.752, 0.801] | 0.785 [0.752, 0.801] | paper/tables/table4_closed_set.csv row 12, column 'Top-5 macro-F1' (checked against the committed output by paper/check_assets.py) |
| C209 | table cell | MATCH | Table 4 | row 12 (Virchow2, very_near), column 'No-match share (%)' | 41.4 [39.4, 43.5] | 41.4 [39.4, 43.5] | paper/tables/table4_closed_set.csv row 12, column 'No-match share (%)' (checked against the committed output by paper/check_assets.py) |
| C210 | table cell | MATCH | Table 7 | row 1 (CONCHv1.5, r₁), column 'Macro-F1, seen: no refusal → 80% coverage' | 0.730–0.783 → 0.741–0.792 | 0.730–0.783 → 0.741–0.792 | paper/tables/table7_late_metrics.csv row 1, column 'Macro-F1, seen: no refusal → 80% coverage' (checked against the committed output by paper/check_assets.py) |
| C211 | table cell | MATCH | Table 7 | row 1 (CONCHv1.5, r₁), column 'Macro-F1, unseen: no refusal → 80% coverage' | 0.695–0.772 → 0.711–0.792 | 0.695–0.772 → 0.711–0.792 | paper/tables/table7_late_metrics.csv row 1, column 'Macro-F1, unseen: no refusal → 80% coverage' (checked against the committed output by paper/check_assets.py) |
| C212 | table cell | MATCH | Table 7 | row 1 (CONCHv1.5, r₁), column 'FPIR (%), seen, α = 20%' | 2.2–4.3 | 2.2–4.3 | paper/tables/table7_late_metrics.csv row 1, column 'FPIR (%), seen, α = 20%' (checked against the committed output by paper/check_assets.py) |
| C213 | table cell | MATCH | Table 7 | row 1 (CONCHv1.5, r₁), column 'FNIR (%), seen, α = 20%' | 57.1–83.8 | 57.1–83.8 | paper/tables/table7_late_metrics.csv row 1, column 'FNIR (%), seen, α = 20%' (checked against the committed output by paper/check_assets.py) |
| C214 | table cell | MATCH | Table 7 | row 1 (CONCHv1.5, r₁), column 'FPIR (%), unseen, α = 20%' | 3.4–6.2 | 3.4–6.2 | paper/tables/table7_late_metrics.csv row 1, column 'FPIR (%), unseen, α = 20%' (checked against the committed output by paper/check_assets.py) |
| C215 | table cell | MATCH | Table 7 | row 1 (CONCHv1.5, r₁), column 'FNIR (%), unseen, α = 20%' | 62.8–84.0 | 62.8–84.0 | paper/tables/table7_late_metrics.csv row 1, column 'FNIR (%), unseen, α = 20%' (checked against the committed output by paper/check_assets.py) |
| C216 | table cell | MATCH | Table 7 | row 2 (ResNet-50, r₃), column 'Macro-F1, seen: no refusal → 80% coverage' | 0.501–0.562 → 0.526–0.596 | 0.501–0.562 → 0.526–0.596 | paper/tables/table7_late_metrics.csv row 2, column 'Macro-F1, seen: no refusal → 80% coverage' (checked against the committed output by paper/check_assets.py) |
| C217 | table cell | MATCH | Table 7 | row 2 (ResNet-50, r₃), column 'Macro-F1, unseen: no refusal → 80% coverage' | 0.380–0.437 → 0.399–0.463 | 0.380–0.437 → 0.399–0.463 | paper/tables/table7_late_metrics.csv row 2, column 'Macro-F1, unseen: no refusal → 80% coverage' (checked against the committed output by paper/check_assets.py) |
| C218 | table cell | MATCH | Table 7 | row 2 (ResNet-50, r₃), column 'FPIR (%), seen, α = 20%' | 0.0–0.7 | 0.0–0.7 | paper/tables/table7_late_metrics.csv row 2, column 'FPIR (%), seen, α = 20%' (checked against the committed output by paper/check_assets.py) |
| C219 | table cell | MATCH | Table 7 | row 2 (ResNet-50, r₃), column 'FNIR (%), seen, α = 20%' | 94.8–100.0 | 94.8–100.0 | paper/tables/table7_late_metrics.csv row 2, column 'FNIR (%), seen, α = 20%' (checked against the committed output by paper/check_assets.py) |
| C220 | table cell | MATCH | Table 7 | row 2 (ResNet-50, r₃), column 'FPIR (%), unseen, α = 20%' | 0.0–0.2 | 0.0–0.2 | paper/tables/table7_late_metrics.csv row 2, column 'FPIR (%), unseen, α = 20%' (checked against the committed output by paper/check_assets.py) |
| C221 | table cell | MATCH | Table 7 | row 2 (ResNet-50, r₃), column 'FNIR (%), unseen, α = 20%' | 98.8–100.0 | 98.8–100.0 | paper/tables/table7_late_metrics.csv row 2, column 'FNIR (%), unseen, α = 20%' (checked against the committed output by paper/check_assets.py) |
| C222 | table cell | MATCH | Table 7 | row 3 (UNI2-h, r₁), column 'Macro-F1, seen: no refusal → 80% coverage' | 0.741–0.834 → 0.742–0.840 | 0.741–0.834 → 0.742–0.840 | paper/tables/table7_late_metrics.csv row 3, column 'Macro-F1, seen: no refusal → 80% coverage' (checked against the committed output by paper/check_assets.py) |
| C223 | table cell | MATCH | Table 7 | row 3 (UNI2-h, r₁), column 'Macro-F1, unseen: no refusal → 80% coverage' | 0.704–0.791 → 0.717–0.800 | 0.704–0.791 → 0.717–0.800 | paper/tables/table7_late_metrics.csv row 3, column 'Macro-F1, unseen: no refusal → 80% coverage' (checked against the committed output by paper/check_assets.py) |
| C224 | table cell | MATCH | Table 7 | row 3 (UNI2-h, r₁), column 'FPIR (%), seen, α = 20%' | 3.1–6.9 | 3.1–6.9 | paper/tables/table7_late_metrics.csv row 3, column 'FPIR (%), seen, α = 20%' (checked against the committed output by paper/check_assets.py) |
| C225 | table cell | MATCH | Table 7 | row 3 (UNI2-h, r₁), column 'FNIR (%), seen, α = 20%' | 43.6–75.2 | 43.6–75.2 | paper/tables/table7_late_metrics.csv row 3, column 'FNIR (%), seen, α = 20%' (checked against the committed output by paper/check_assets.py) |
| C226 | table cell | MATCH | Table 7 | row 3 (UNI2-h, r₁), column 'FPIR (%), unseen, α = 20%' | 0.7–4.7 | 0.7–4.7 | paper/tables/table7_late_metrics.csv row 3, column 'FPIR (%), unseen, α = 20%' (checked against the committed output by paper/check_assets.py) |
| C227 | table cell | MATCH | Table 7 | row 3 (UNI2-h, r₁), column 'FNIR (%), unseen, α = 20%' | 54.9–81.3 | 54.9–81.3 | paper/tables/table7_late_metrics.csv row 3, column 'FNIR (%), unseen, α = 20%' (checked against the committed output by paper/check_assets.py) |
| C228 | table cell | MATCH | Table 7 | row 4 (Virchow2, r₃), column 'Macro-F1, seen: no refusal → 80% coverage' | 0.710–0.802 → 0.739–0.829 | 0.710–0.802 → 0.739–0.829 | paper/tables/table7_late_metrics.csv row 4, column 'Macro-F1, seen: no refusal → 80% coverage' (checked against the committed output by paper/check_assets.py) |
| C229 | table cell | MATCH | Table 7 | row 4 (Virchow2, r₃), column 'Macro-F1, unseen: no refusal → 80% coverage' | 0.695–0.754 → 0.738–0.799 | 0.695–0.754 → 0.738–0.799 | paper/tables/table7_late_metrics.csv row 4, column 'Macro-F1, unseen: no refusal → 80% coverage' (checked against the committed output by paper/check_assets.py) |
| C230 | table cell | MATCH | Table 7 | row 4 (Virchow2, r₃), column 'FPIR (%), seen, α = 20%' | 3.9–5.5 | 3.9–5.5 | paper/tables/table7_late_metrics.csv row 4, column 'FPIR (%), seen, α = 20%' (checked against the committed output by paper/check_assets.py) |
| C231 | table cell | MATCH | Table 7 | row 4 (Virchow2, r₃), column 'FNIR (%), seen, α = 20%' | 49.1–82.4 | 49.1–82.4 | paper/tables/table7_late_metrics.csv row 4, column 'FNIR (%), seen, α = 20%' (checked against the committed output by paper/check_assets.py) |
| C232 | table cell | MATCH | Table 7 | row 4 (Virchow2, r₃), column 'FPIR (%), unseen, α = 20%' | 6.0–7.5 | 6.0–7.5 | paper/tables/table7_late_metrics.csv row 4, column 'FPIR (%), unseen, α = 20%' (checked against the committed output by paper/check_assets.py) |
| C233 | table cell | MATCH | Table 7 | row 4 (Virchow2, r₃), column 'FNIR (%), unseen, α = 20%' | 53.2–86.1 | 53.2–86.1 | paper/tables/table7_late_metrics.csv row 4, column 'FNIR (%), unseen, α = 20%' (checked against the committed output by paper/check_assets.py) |
| C234 | table cell | MATCH | Table 8 | row 1 (All encoders (mean of 12 encoder × level cells), 17.5), column 'Seen: common' | 17.5 | 17.5 | paper/tables/table8_rarity.csv row 1, column 'Seen: common' (checked against the committed output by paper/check_assets.py) |
| C235 | table cell | MATCH | Table 8 | row 1 (All encoders (mean of 12 encoder × level cells), 17.5), column 'Seen: middle' | 23.4 | 23.4 | paper/tables/table8_rarity.csv row 1, column 'Seen: middle' (checked against the committed output by paper/check_assets.py) |
| C236 | table cell | MATCH | Table 8 | row 1 (All encoders (mean of 12 encoder × level cells), 17.5), column 'Seen: rare' | 38.4 | 38.4 | paper/tables/table8_rarity.csv row 1, column 'Seen: rare' (checked against the committed output by paper/check_assets.py) |
| C237 | table cell | MATCH | Table 8 | row 1 (All encoders (mean of 12 encoder × level cells), 17.5), column 'Unseen: common' | 21.3 | 21.3 | paper/tables/table8_rarity.csv row 1, column 'Unseen: common' (checked against the committed output by paper/check_assets.py) |
| C238 | table cell | MATCH | Table 8 | row 1 (All encoders (mean of 12 encoder × level cells), 17.5), column 'Unseen: middle' | 33.0 | 33.0 | paper/tables/table8_rarity.csv row 1, column 'Unseen: middle' (checked against the committed output by paper/check_assets.py) |
| C239 | table cell | MATCH | Table 8 | row 1 (All encoders (mean of 12 encoder × level cells), 17.5), column 'Unseen: rare' | 58.0 | 58.0 | paper/tables/table8_rarity.csv row 1, column 'Unseen: rare' (checked against the committed output by paper/check_assets.py) |
| C240 | table cell | MATCH | Table 8 | row 2 (CONCHv1.5 (r₁; mean of 3 levels), 12.4), column 'Seen: common' | 12.4 | 12.4 | paper/tables/table8_rarity.csv row 2, column 'Seen: common' (checked against the committed output by paper/check_assets.py) |
| C241 | table cell | MATCH | Table 8 | row 2 (CONCHv1.5 (r₁; mean of 3 levels), 12.4), column 'Seen: middle' | 15.8 | 15.8 | paper/tables/table8_rarity.csv row 2, column 'Seen: middle' (checked against the committed output by paper/check_assets.py) |
| C242 | table cell | MATCH | Table 8 | row 2 (CONCHv1.5 (r₁; mean of 3 levels), 12.4), column 'Seen: rare' | 34.5 | 34.5 | paper/tables/table8_rarity.csv row 2, column 'Seen: rare' (checked against the committed output by paper/check_assets.py) |
| C243 | table cell | MATCH | Table 8 | row 2 (CONCHv1.5 (r₁; mean of 3 levels), 12.4), column 'Unseen: common' | 13.7 | 13.7 | paper/tables/table8_rarity.csv row 2, column 'Unseen: common' (checked against the committed output by paper/check_assets.py) |
| C244 | table cell | MATCH | Table 8 | row 2 (CONCHv1.5 (r₁; mean of 3 levels), 12.4), column 'Unseen: middle' | 21.0 | 21.0 | paper/tables/table8_rarity.csv row 2, column 'Unseen: middle' (checked against the committed output by paper/check_assets.py) |
| C245 | table cell | MATCH | Table 8 | row 2 (CONCHv1.5 (r₁; mean of 3 levels), 12.4), column 'Unseen: rare' | 54.8 | 54.8 | paper/tables/table8_rarity.csv row 2, column 'Unseen: rare' (checked against the committed output by paper/check_assets.py) |
| C246 | table cell | MATCH | Table 8 | row 3 (ResNet-50 (r₃; mean of 3 levels), 32.8), column 'Seen: common' | 32.8 | 32.8 | paper/tables/table8_rarity.csv row 3, column 'Seen: common' (checked against the committed output by paper/check_assets.py) |
| C247 | table cell | MATCH | Table 8 | row 3 (ResNet-50 (r₃; mean of 3 levels), 32.8), column 'Seen: middle' | 49.2 | 49.2 | paper/tables/table8_rarity.csv row 3, column 'Seen: middle' (checked against the committed output by paper/check_assets.py) |
| C248 | table cell | MATCH | Table 8 | row 3 (ResNet-50 (r₃; mean of 3 levels), 32.8), column 'Seen: rare' | 54.1 | 54.1 | paper/tables/table8_rarity.csv row 3, column 'Seen: rare' (checked against the committed output by paper/check_assets.py) |
| C249 | table cell | MATCH | Table 8 | row 3 (ResNet-50 (r₃; mean of 3 levels), 32.8), column 'Unseen: common' | 42.6 | 42.6 | paper/tables/table8_rarity.csv row 3, column 'Unseen: common' (checked against the committed output by paper/check_assets.py) |
| C250 | table cell | MATCH | Table 8 | row 3 (ResNet-50 (r₃; mean of 3 levels), 32.8), column 'Unseen: middle' | 71.3 | 71.3 | paper/tables/table8_rarity.csv row 3, column 'Unseen: middle' (checked against the committed output by paper/check_assets.py) |
| C251 | table cell | MATCH | Table 8 | row 3 (ResNet-50 (r₃; mean of 3 levels), 32.8), column 'Unseen: rare' | 75.5 | 75.5 | paper/tables/table8_rarity.csv row 3, column 'Unseen: rare' (checked against the committed output by paper/check_assets.py) |
| C252 | table cell | MATCH | Table 8 | row 4 (UNI2-h (r₁; mean of 3 levels), 11.0), column 'Seen: common' | 11.0 | 11.0 | paper/tables/table8_rarity.csv row 4, column 'Seen: common' (checked against the committed output by paper/check_assets.py) |
| C253 | table cell | MATCH | Table 8 | row 4 (UNI2-h (r₁; mean of 3 levels), 11.0), column 'Seen: middle' | 11.8 | 11.8 | paper/tables/table8_rarity.csv row 4, column 'Seen: middle' (checked against the committed output by paper/check_assets.py) |
| C254 | table cell | MATCH | Table 8 | row 4 (UNI2-h (r₁; mean of 3 levels), 11.0), column 'Seen: rare' | 31.6 | 31.6 | paper/tables/table8_rarity.csv row 4, column 'Seen: rare' (checked against the committed output by paper/check_assets.py) |
| C255 | table cell | MATCH | Table 8 | row 4 (UNI2-h (r₁; mean of 3 levels), 11.0), column 'Unseen: common' | 14.6 | 14.6 | paper/tables/table8_rarity.csv row 4, column 'Unseen: common' (checked against the committed output by paper/check_assets.py) |
| C256 | table cell | MATCH | Table 8 | row 4 (UNI2-h (r₁; mean of 3 levels), 11.0), column 'Unseen: middle' | 16.6 | 16.6 | paper/tables/table8_rarity.csv row 4, column 'Unseen: middle' (checked against the committed output by paper/check_assets.py) |
| C257 | table cell | MATCH | Table 8 | row 4 (UNI2-h (r₁; mean of 3 levels), 11.0), column 'Unseen: rare' | 52.1 | 52.1 | paper/tables/table8_rarity.csv row 4, column 'Unseen: rare' (checked against the committed output by paper/check_assets.py) |
| C258 | table cell | MATCH | Table 8 | row 5 (Virchow2 (r₃; mean of 3 levels), 13.8), column 'Seen: common' | 13.8 | 13.8 | paper/tables/table8_rarity.csv row 5, column 'Seen: common' (checked against the committed output by paper/check_assets.py) |
| C259 | table cell | MATCH | Table 8 | row 5 (Virchow2 (r₃; mean of 3 levels), 13.8), column 'Seen: middle' | 17.0 | 17.0 | paper/tables/table8_rarity.csv row 5, column 'Seen: middle' (checked against the committed output by paper/check_assets.py) |
| C260 | table cell | MATCH | Table 8 | row 5 (Virchow2 (r₃; mean of 3 levels), 13.8), column 'Seen: rare' | 33.4 | 33.4 | paper/tables/table8_rarity.csv row 5, column 'Seen: rare' (checked against the committed output by paper/check_assets.py) |
| C261 | table cell | MATCH | Table 8 | row 5 (Virchow2 (r₃; mean of 3 levels), 13.8), column 'Unseen: common' | 14.4 | 14.4 | paper/tables/table8_rarity.csv row 5, column 'Unseen: common' (checked against the committed output by paper/check_assets.py) |
| C262 | table cell | MATCH | Table 8 | row 5 (Virchow2 (r₃; mean of 3 levels), 13.8), column 'Unseen: middle' | 23.1 | 23.1 | paper/tables/table8_rarity.csv row 5, column 'Unseen: middle' (checked against the committed output by paper/check_assets.py) |
| C263 | table cell | MATCH | Table 8 | row 5 (Virchow2 (r₃; mean of 3 levels), 13.8), column 'Unseen: rare' | 49.5 | 49.5 | paper/tables/table8_rarity.csv row 5, column 'Unseen: rare' (checked against the committed output by paper/check_assets.py) |
