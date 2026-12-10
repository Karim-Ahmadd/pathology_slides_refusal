# Next instructions: P1b — PI answers to P1 (small; no result changes)

P1 is accepted. The PI's answers:
1. **Fig. 11:** the text (Section 6.6) reports certified **coverage** (1–6% → 14–25% at α = 10%). Use the figure that shows certified coverage at α = 10%: `pres_vault`, exported through the journal machinery like the others, with its caption updated (mean over levels; seen and unseen sites; primary score vs ctrl_r1r3 vs c_r1r3_lcs). Move `vault_certified` (the certified-seed counts) to the supplement as a new S-figure.
2. **Fig. 7:** keep it without a band. The caption must say "mean over 10 splits" and that the CIs of the operating points are given in Supplementary Table S04.
3. **Supplement:** add the M7 and vault risk–coverage figures (`m7_risk_coverage_*`, `vault_risk_coverage_*`) as S-figures.

Renumber the supplement items consistently, and update `CONTENTS.md`, `ASSETS.json` and the captions. Rerun `make paper-assets` and `make check-paper` (PASS), `make test`, and `make figures` (all committed outputs byte-identical). Append a short "P1b" note to `reports/P1_paper_assets.md`. Commit with the message "P1b: Fig. 11 shows certified coverage; supplement additions". Push, then stop.
