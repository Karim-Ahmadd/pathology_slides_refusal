# Next instructions: cluster-bootstrap sensitivity (A5) — small follow-up before M7

First commit the documentation changes I made (docs/methodology.md v2.9 and this file) on their own: "Docs: methodology v2.9, A5 instructions".

Read the v2.9 entry in the version history. Do not start M7 yet (its instructions follow after the literature check).

## Decisions on the M3 addendum questions
- **A1:** one cautious sentence in the paper ("ResNet-50 tends to lose a larger share of its margin; not significant after Holm correction"); the numbers stay in the table.
- **A2:** keep the two-sided CP 95% lower bound per run, and "upper end ≤ α" for "below α" in the pooled check. Don't commit the one-sided script.
- **A3:** accepted: CP reported as nominal; the patient-cluster bootstrap decides. No per-score split needed.
- **A4:** keep Holm over 6 pairs per level × metric.
- **A5:** add the sensitivity version below; the committed CIs stay as the primary ones.

## Tasks
1. **Pooled-AUROC cluster bootstrap (v2.9):** per replicate, use the same shared hospital (and patient) weights, but compute each AUROC on the pooled queries of all 10 seeds of a level (seen queries pooled likewise), so no replicate loses a seed. Point estimate = pooled AUROC difference on the original data.
2. Apply it to: RQ2 ΔAUROC for all four encoders (main scores + Mahalanobis gate), the H6 pairs (with Holm as before), and the RQ3 AUROC gap closed for the embedding/image repairs.
3. **Table** `cluster_bootstrap_variants` (and per-analysis columns): committed CI vs pooled-variant CI, and the decision under each. List every cell where a conclusion differs.
4. **Report:** a short "M3 addendum 2" in `reports/M3_encoders.md`: what changed, if anything, in the RQ2 / RQ3 / H6 statements.
5. Tables from `figures/` scripts, `paper_numbers.json`, reviewer subagent, REPRODUCE.md; commit, push, stop.
