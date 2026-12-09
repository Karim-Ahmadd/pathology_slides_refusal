# Next instructions: M6e — protocol completeness (three late metrics and a deviations register)

M6d is accepted. The PI's answers:
1. Camelyon: one sentence in the deviations register is enough. The features were extracted at M1, but the planned closed-set check was never run, and no reported result uses Camelyon.
2. Zenodo: the author reserves the DOI and keeps the record as a **draft until the paper is accepted**, not only until the PI approves. Update the release README, `zenodo_metadata.md`, the quick start and `docs/paper_statements.md` to say "published on acceptance".
3. Supervisor's role: still [to confirm].
4. Add `Claude outputs/` to `.gitignore`. It is a delivery folder of the chat app, not project data. Do not delete it.

M6e changes **no existing result**. Every committed file under `results/` and `figures/out/` must stay byte-identical; only new files may be added. Everything new is labelled **"late addition (M6e), planned in methodology §12/§13 but not computed before; computed after all other results were known"**.

## Step 1: three planned metrics that were never computed (new files only)
Use the committed per-query files; no new retrieval, no new splits, CPU only. Cover all four encoders, all three levels and both sites (seen/unseen), for the PathoROB study (v2.3 splits, Stage 1/2), the vault and M5 where the per-query files allow. Use each encoder's primary score, plus ctrl_r1r3 and c_r1r3_lcs where they exist.
1. **Selective macro-F1 at 80% coverage** (§12): refuse the 20% lowest-scoring queries, then compute macro-F1 of the top-5 vote over the **answered match queries** (true-label macro-F1, as in the closed-set check). Report it next to the no-refusal macro-F1 on the same match queries. Note in the caption that no-match queries have no correct class, which is why risk stays the primary metric. Give mean [95% patient-bootstrap CI] over seeds.
2. **Breakdown by diagnosis and rarity** (§13; Oakden-Rayner 2020):
   - per held-out diagnosis (no-match queries): the refusal rate at the frozen risk-controlled threshold (α = 10% and 20%) and the mean score rank;
   - per archive diagnosis (match queries): the false-refusal rate and the vote error;
   - rarity: diagnoses grouped into terciles of patient count.
   Main table: one compact table per level for the primary scores. Everything else goes in CSV for the supplement. Descriptive only, no tests. Suppress cells with fewer than 10 patients, as in the demographics.
3. **Operating-point FPIR/FNIR at the frozen threshold** (§12): at the frozen risk-controlled threshold (α = 10% and 20%), FPIR = the share of no-match queries answered, and FNIR = the share of match queries refused or wrongly voted. Seen and unseen sites. Mean [CI].
Scripts go in `scripts/` / `figures/` following the figures rule, with sidecars and tables. Add them to `make_all.py`, and add tests on hand-computed examples.

## Step 2: `docs/deviations.md`, a register of every gap between the methodology and what was done or reported
One row per item, with: the methodology section, what was planned, what was done, the reason, whether it affects any conclusion, and the file pointer. At least these items (verify each against the repository; add any others you find):
- A. Planned, not computed before M6e: selective macro-F1 (now M6e); diagnosis/rarity breakdown (now M6e); operating-point FPIR/FNIR (now M6e); Camelyon closed-set check (not run; features extracted at M1); CHIME multi-scanner test (optional, no access); CONCHv1.5 at 224 px (optional, not run); the optional combined repair run (conditional on a working label-free repair, which never occurred).
- B. Computed but easy to miss in the paper (give the headline result and the file of each):
  - M7, the three pre-registered new scores (TC, r₄, CN): the decision per encoder and level;
  - CMC (vault secondary, M5): the decisions;
  - TC in the M5 confirmatory family;
  - the Mahalanobis far-OOD gate baseline;
  - the number of exploration attempts and scores before the vault (45 / 50; verify);
  - the tile-level track (M2);
  - the threshold-rule sensitivities (30% start, n_min start, SGR, hand-set without early stop): did any conclusion change?;
  - leave-one-hospital-out (Barretos) and the diagnosis-standardised ΔAUROC;
  - the TCGA 4×4 results;
  - the H6 paired encoder test: state that no pair is significant after Holm, with the smallest Holm p;
  - local recalibration: eligible hospitals per split and certified τ̂_B for the 30-case, 50-case and pooled variants;
  - the M5 sensitivities (release-only, left-out): did any conclusion change?;
  - the M5 TITAN code check and the TRIDENT own-extraction count;
  - the network-intermediary exclusions; the SKCM metastatic share; the 17 M5 exclusions;
  - the v2.19 split-rule changes and the Group B share chosen;
  - the M0 simulation check of the guarantee;
  - TITAN vs mosaic + CONCHv1.5;
  - prevalence-standardised vs raw risk–coverage figures.
- C. Post hoc analyses: list every analysis labelled post hoc in the methodology, with its version.
Keep it factual, one line per item where possible. **Do not change `docs/methodology.md`** apart from one dated v2.21 entry pointing to `docs/deviations.md` and stating the M6e late additions.

## Finish
- `make test`; `make figures` (all committed files byte-identical, only new files added); `make anonymous-copy` (PASS).
- Reviewer subagent: check that no existing result changed, that the three new metrics are correct on a hand-checked example, and that the register is complete against `docs/methodology.md` (§2–§17).
- Write `reports/M6e_completeness.md` with the headline numbers of the three new metrics, the register summary, and questions for the PI.
- Commit with the message "M6e: late metrics (selective F1, diagnosis breakdown, operating point) and deviations register". Push, then stop.
