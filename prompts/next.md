# Next instructions: M2b — Stage 1 at patient level (methodology v2.3)

First commit the documentation changes I made (docs/methodology.md v2.3, this file, CLAUDE.md figures rule, reviewer item 22) as one commit: "Docs: methodology v2.3, M2b instructions, figures rule".

Read `docs/methodology.md` **v2.3** first (version history, §3a, §6 step 4, §7, §8). These changes were decided **before any Stage 2 result was seen**. Do not run or look at Stage 2 in this milestone.

## Decisions on the M2 open questions
1. **Certification failure (Q1):** option (e). The main unit becomes a **patient** (its 30 PathoROB tiles used as a mosaic, §3a). The scan start is lowered to **≥ 10% calibration coverage**; 30%, plain n_min and SGR are sensitivity checks. α stays {5%, 10%, 20%}. The M2 single-tile results stay as the secondary "single-patch" track (keep `results/m2_stage1/` unchanged; it's a finding: single-tile refusal could not be certified).
2. **near (Q2):** redefined by histological type as in Kahya (§7). Put the histotype groups in `configs/diagnoses_tcga.yaml` and list the far / near / very-near candidate sets in the report so I can check them. Mark ambiguous types (e.g. ESCA, possibly UCEC, BRCA) as "no group" rather than guessing, and say which you marked.
3. **Group B 15% and held-out window 20–32% (Q3):** accepted as pre-registered.
4. **Group B no-match minimum (Q4):** ≥ 60 Group B no-match patients per split (deterministic redraw, attempt recorded). FNIR@FPIR 1% only pooled across seeds.
5. **RQ1 / slide diversity (Q5):** at patient level the top-5 are distinct patients, so the slide-diverse r₂/r₃ come for free. No extra variant needed now.
6. **TCGA 4×4 (Q6):** keep PathoROB's published design (brokers stay, as a documented exception); a sensitivity check uses Greater Poland Cancer Center + Johns Hopkins only. Still M4.
7. **Deviations 2 (Mahalanobis 5-fold), 4 (Poisson bootstrap), 5–7:** accepted. For Level 2, keep reporting seed counts, sd over seeds and Wilcoxon, as you suggested.

## Tasks
1. **Splits v2.3** (`configs/m2b_splits.yaml`, `results/splits_v23/`): the same generator with the new difficulty definitions (far / near / very_near) and the ≥ 60 Group B no-match patients rule, 10 seeds per level. Keep every v2.2 assertion. Note the existing split files are not overwritten.
2. **Patient-level retrieval** (`src/refusal/retrieval_patient.py`), exact, for each encoder (ResNet-50, CONCHv1.5):
   - patient-to-patient similarity = median over query tiles of the best cosine to any tile of the archive patient (L2-normalised features; matrix products, no approximation);
   - top-5 archive patients, majority vote, r₁ / r₂ (different-diagnosis gap; plain variant) / r₃ (majority share; rank variant) on patient scores;
   - archive leave-one-patient-out scores for the threshold grid;
   - Mahalanobis gate on the mean tile embedding per patient;
   - unit tests: the §3b worked example (median of best matches 0.91 / 0.83 / 0.88 → 0.88), the concepts §17 r-score values, and a test that a patient never retrieves itself.
3. **Stage 1 at patient level:** the same rules, metrics, bootstrap and outputs as M2 (`results/m2b_stage1/`, `make stage1-patient`), with the v2.3 start (10%) as the main risk-controlled and hand-set rule, plus sensitivity rows for 30%, plain n_min and SGR. Report closed-set top-1 / top-5 macro-F1 per level and compare it, as a rough sanity check only, with Lei 2026 (mosaic + CONCH ≈ 0.656 on 60 diagnoses).
4. **Report** `reports/M2b_stage1_patient.md`:
   - a side-by-side table, tile vs patient level, for both encoders: AUROC per score, FNIR@FPIR 5%, AURC, no-refusal risk, top-5 macro-F1, and Level 2 (certified seeds, test risk, coverage) per α;
   - for each level, whether the RQ1 decision rule (§13) is met;
   - plausibility flags.
5. **Figures and tables from results only** (new hard rule in CLAUDE.md): create `figures/` with a shared matplotlib style, `make figures` and `make paper-numbers`. Every table and figure in the M2b report must come from these scripts with a sidecar `.json` (script, commit, input SHA-256). Start with: (a) the tile-vs-patient comparison table, (b) risk–coverage curves per score (CONCHv1.5, far and very_near, tile vs patient), (c) a calibration-coverage vs test-risk plot of the certified thresholds against α. Regenerate the M2 tile-level tables the same way.
6. Reviewer subagent (including new item 22), REPRODUCE.md section, commit, push, stop.

Do not start Stage 2 or M3.
