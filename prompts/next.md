# Next instructions: M4a follow-ups + M4b — Stage 3 (repairs) at patient level, ResNet-50 + CONCHv1.5

First commit the documentation changes I made (docs/methodology.md v2.5 and this file) on their own: "Docs: methodology v2.5, M4b instructions".

Read `docs/methodology.md` **v2.5** (version history, §9 Stage 3 protocol, §13 post hoc additions). Everything was fixed **before** Stage 3 was run. UNI2-h and Virchow2 (M3) come later and will then go through Stages 1–3 with the same scripts. Do not start M7.

## Decisions on the M4a open questions
1. **RQ1 rule part:** keep the v2.4 per-cell rule as pre-registered (ties = not met). Add the pooled binomial version (§13 post hoc) next to it.
2. **RQ2 inference:** keep the v2.4 rule as the primary decision. Add the sensitivity versions (Wilcoxon also required; hospital-cluster bootstrap; leave-one-Group-B-hospital-out).
3. **Confound:** standardised risk, FPIR and wrong-vote rate are the main way to show it. Add the diagnosis-standardised ΔAUROC. **The Stage 2 risk–coverage figure is misleading as it stands** (unseen curves sit below seen ones only because Group B has fewer no-match patients): make the main version prevalence-standardised and keep the raw one for the supplement.
4. **RQ2 risk part:** the risk-controlled rule, at any α, counted only with ≥ 3 certified seeds.
5. **H6:** decided after M3; keep the ResNet-50 comparison descriptive and add the (AUROC − 0.5) drop.
6. **4×4 deviations:** accepted; supportive only.
7. **Not-done suggestions:** drop the trivial hospital-only AUROC and the per-split FNIR@1% from the Stage 2 tables, rename the `stage1_*` prefix of Stage 2 tables to `stage2_*`, and shrink `paper_numbers.json` to the numbers actually quoted (keep a full export separately if useful).

## Part A — M4a follow-ups (separate commit)
Implement items 1, 2, 3 and 7 above, regenerate figures and tables, and add a short "M4a addendum" section at the end of `reports/M4a_stage2_patient.md` with the new numbers. Every table and figure from `figures/` scripts.

## Part B — M4b: Stage 3 (repairs), following §9 v2.5
1. **Repairs** (each switched on alone, on Group B queries only, statistics per Group B hospital from its unlabelled query tiles):
   - centring; ComBat with the archive as reference batch (empirical Bayes; record the package and version);
   - Z-norm on each encoder's primary score (CONCHv1.5 r₁, ResNet-50 r₃);
   - local recalibration (30 labelled patients per eligible hospital, ≥ 60 patients; sensitivity: 50 cases, and one pooled τ̂_B);
   - Reinhard, CONCHv1.5 only: normalise each Group B hospital's tiles to the split archive's lαβ statistics (tissue pixels only), re-encode on the laptop GPU. Estimate the time first: about 10 seeds × ~9,000 tiles at ~20 tiles/s ≈ 75 min, which I approve. Store the re-encoded features under `features/conch_v15_reinhard/` with the encoder fingerprint, and make it resumable.
2. **Metrics:** all Stage 2 metrics per repair vs no repair on the same queries, for r₁ / r₂ / r₃ (embedding and image repairs) and the primary score (Z-norm, recalibration); gap closed (§12) where Stage 2 declared degradation; closed-set top-5 accuracy and true-label macro-F1 vs no repair.
3. **RQ3 decision (§13):** a repair "works" if it closes ≥ 50% of the gap with ≤ 2 points closed-set loss (Z-norm and recalibration: gap closed in standardised risk and coverage terms). Per encoder × level × score, with CIs and Wilcoxon.
4. **Checks:** assert the archive embeddings and the Stage 1 thresholds are byte-identical before and after each repair; assert no Group B label enters any repair except the recalibration patients, which are excluded from that hospital's test queries; a test that centring is ComBat with the scale fixed to 1 and no shrinkage.
5. **Outputs:** `results/m4b_stage3/`, `make stage3-patient`; figures (gap closed per repair, prevalence-standardised risk–coverage with/without repair, closed-set change) and tables from `figures/` only; `paper_numbers.json` updated.
6. **Report** `reports/M4b_stage3_patient.md`: RQ3 per cell, which repair helps where, what recalibration costs (labelled cases, eligible hospitals), the per-hospital view (including Barretos), plausibility, deviations and open questions.

Reviewer subagent, REPRODUCE.md section, commit, push, stop.
