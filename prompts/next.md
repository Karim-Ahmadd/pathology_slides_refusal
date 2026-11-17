# Next instructions: M4b follow-up + M3 — UNI2-h and Virchow2 through Stages 1–3

First commit the documentation changes I made (docs/methodology.md v2.6 and this file) on their own: "Docs: methodology v2.6, M3 instructions".

Read `docs/methodology.md` **v2.6** (version history, §9 oracle check). Do not start M7.

## Decisions on the M4b open questions
1. **RQ3 for Z-norm / recalibration:** keep the verdict categories as implemented (no post hoc rule change). In the text, describe an uncertified τ̂_B as "refuses everything at that hospital" and always give the coverage next to the risk.
2. **Case mix:** add the oracle diagnosis-balanced centring (§9 v2.6), supplement only, clearly labelled "oracle — uses Group B labels, not a deployable repair".
3. **Pooled τ̂_B:** keep as implemented (eligible hospitals only).
4. **Reinhard target:** per-seed target accepted; no rerun.
5. **Z-norm reference:** keep as in §9, with the case-mix caveat in the report.
6. **Hospital-cluster bootstrap:** primary CI for every cross-site claim **from now on** (new encoders, H6, M7, M5). M4a/M4b keep their pre-registered decisions, with the cluster version next to them.

## Part A — M4b follow-up (separate commit)
1. Oracle diagnosis-balanced centring for both encoders (all levels, scores r₁/r₂/r₃): AUROC and closed-set change vs plain centring and no repair. Table + figure from `figures/`, short "M4b addendum" in the M4b report.

## Part B — M3: UNI2-h and Virchow2
1. **Access check first:** confirm (without printing the token) that `HF_TOKEN` can download `MahmoodLab/UNI2-h` and `paige-ai/Virchow2` at the pinned revisions. If either is refused, stop and tell me which.
2. **Where to run:** on the laptop, unless you estimate it won't fit. The weights are about 5.2 GB in total, which I approve, and may take several hours to download on this connection; it's resumable, so run it overnight if needed. Extraction of all 60,690 PathoROB-TCGA tiles is about 30 min per encoder at the benchmarked speed. Virchow2 uses `half_weights: true` on the 4 GB GPU; record it as a deviation. A rented GPU is only needed if the laptop fails; tell me before renting.
3. Pin both weights' SHA-256 in the configs and `data/MANIFEST.yaml`; 10-tile `check-features` for both; record throughput and VRAM.
4. **Stages 1–3 for both new encoders** with the frozen v2.5/v2.6 rules and the existing scripts: Stage 1 (patient level, v2.3 splits), primary score by the §5 rule (computed by script before Stage 2 is run, written to `figures/out/primary_score.json`), Stage 2 (RQ2 with the pre-registered patient bootstrap **and** the hospital-cluster bootstrap as primary for these encoders), Stage 3 (centring, ComBat, Z-norm, recalibration; Reinhard stays CONCHv1.5 only).
5. **H6 (now decidable, §13 v2.5):** all four encoders: ΔAUROC and the drop in (AUROC − 0.5), with hospital-cluster CIs; does seen-site quality (PathoROB's robustness ranking) predict a smaller drop?
6. **Outputs, figures and tables** as before, all from `figures/` scripts, with the four encoders side by side; `paper_numbers.json` updated.
7. **Report** `reports/M3_encoders.md`: extraction details, Stage 1–3 results for the new encoders, the four-encoder comparison, H6 decision, plausibility, deviations, open questions.

Reviewer subagent, REPRODUCE.md section, commit, push, stop.
