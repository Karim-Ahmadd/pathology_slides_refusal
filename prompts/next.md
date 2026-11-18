# Next instructions: M4b follow-up + M3 — UNI2-h and Virchow2 through Stages 1–3

First commit the documentation changes I made (docs/methodology.md v2.7 and this updated file) on their own: "Docs: methodology v2.7 (Reinhard for all encoders), M3 instructions". (v2.6 was already committed in `770ceb1`.)

Read `docs/methodology.md` **v2.7** (version history, §9: oracle check and Reinhard for all encoders). Do not start M7.

## Decisions on the M4b open questions
1. **RQ3 for Z-norm / recalibration:** keep the verdict categories as implemented (no post hoc rule change). In the text, describe an uncertified τ̂_B as "refuses everything at that hospital" and always give the coverage next to the risk.
2. **Case mix:** add the oracle diagnosis-balanced centring (§9 v2.6), supplement only, clearly labelled "oracle — uses Group B labels, not a deployable repair".
3. **Pooled τ̂_B:** keep as implemented (eligible hospitals only).
4. **Reinhard target:** per-seed target accepted; no rerun.
5. **Z-norm reference:** keep as in §9, with the case-mix caveat in the report.
6. **Hospital-cluster bootstrap:** primary CI for every cross-site claim **from now on** (new encoders, H6, M7, M5). M4a/M4b keep their pre-registered decisions, with the cluster version next to them.

## Part A — M4b follow-up (separate commit)
Part A1 (oracle centring) is done (`d5368d3`). Remaining: add the norm diagnostic ‖μ_B,oracle − μ_B,plain‖ relative to ‖μ_B,plain − μ_A‖ (per hospital and split, both encoders) to the M4b addendum, and soften its conclusion if the two μ_B are close. Keep the patient bootstrap for the oracle comparison; no diagnosis-balanced μ_A.

## Part B — M3: UNI2-h and Virchow2
1. **Access check first** (UNI2-h access has now been approved; the earlier refusal was before approval): confirm (without printing the token) that `HF_TOKEN` can download `MahmoodLab/UNI2-h` and `paige-ai/Virchow2` at the pinned revisions. If either is refused, stop and tell me which.
2. **Where to run:** on the laptop, unless you estimate it won't fit. The weights are about 5.2 GB in total, which I approve, and may take several hours to download on this connection; it's resumable, so run it overnight if needed. Extraction of all 60,690 PathoROB-TCGA tiles is about 30 min per encoder at the benchmarked speed. Virchow2 uses `half_weights: true` on the 4 GB GPU; record it as a deviation. A rented GPU is only needed if the laptop fails; tell me before renting.
3. Pin both weights' SHA-256 in the configs and `data/MANIFEST.yaml`; 10-tile `check-features` for both; record throughput and VRAM.
4. **Stages 1–3 for both new encoders** with the frozen v2.5/v2.6 rules and the existing scripts: Stage 1 (patient level, v2.3 splits), primary score by the §5 rule (computed by script before Stage 2 is run, written to `figures/out/primary_score.json`), Stage 2 (RQ2 with the pre-registered patient bootstrap **and** the hospital-cluster bootstrap as primary for these encoders), Stage 3 (centring, ComBat, Z-norm, recalibration, **Reinhard**).
4b. **Same analyses as CONCHv1.5 and ResNet-50, so the four encoders are comparable:** also run for both new encoders the TCGA 4×4 confound check, the M4a post hoc sensitivities (Wilcoxon-also, hospital-cluster bootstrap, leave-one-hospital-out, diagnosis-standardised ΔAUROC, prevalence-standardised curves), the pooled RQ1 rule part, and the oracle centring check. Skip only the single-tile track and the v2.2-split same-split check (those were one-off comparisons for the query unit). **Reinhard now applies to all four encoders (§9 v2.7):** re-encode the same Reinhard-normalised Group B tiles (same per-seed targets as CONCHv1.5) with ResNet-50 (~3 min), Virchow2 and UNI2-h (~50 min each; I approve this GPU time), resumable and fingerprinted under `features/<encoder>_reinhard/`, run the identity-mapping control for each, and add ResNet-50's Reinhard rows to the M4b results as an addendum (its other Stage 3 results stay as they are). In every four-encoder table, give **both** CI types (patient bootstrap and hospital-cluster bootstrap) for **all four** encoders, so no encoder is judged with a different yardstick.
5. **H6 (now decidable, §13 v2.5):** all four encoders: ΔAUROC and the drop in (AUROC − 0.5), with hospital-cluster CIs; does seen-site quality (PathoROB's robustness ranking) predict a smaller drop?
6. **Outputs, figures and tables** as before, all from `figures/` scripts, with the four encoders side by side; `paper_numbers.json` updated.
7. **Report** `reports/M3_encoders.md`: extraction details, Stage 1–3 results for the new encoders, the four-encoder comparison, H6 decision, plausibility, deviations, open questions.

Reviewer subagent, REPRODUCE.md section, commit, push, stop.
