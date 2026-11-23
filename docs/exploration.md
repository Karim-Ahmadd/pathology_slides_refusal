# Exploration track (NOT part of the research study)

**Status:** sandbox for new ideas. Nothing here is a result of the study, and nothing here appears in the paper unless it is **promoted** (see the end of this file). The study is defined only by `docs/methodology.md`.

## Why a separate track
Trying many ideas on the same data and keeping the best one finds "winners" that are partly luck. The exploration track lets us try freely, but keeps a **locked vault** so a winner can be tested honestly once before it may enter the paper.

## Rules (in addition to every hard rule in CLAUDE.md)
1. **Separation:**
   - all exploration code lives in `explore/` (it may import `src/refusal/` read-only, but never changes it);
   - all outputs go to `explore/results/` and `explore/figures/`;
   - nothing is written to `results/`, `figures/out/`, `paper_numbers*.json`, `reports/M*`, `docs/methodology.md` or the main configs.
2. **Data:**
   - sandbox splits = seeds **300–309** (all three levels), from the same v2.3 generator and rules;
   - **vault seeds 400–409 must never be drawn during exploration** (assert it in code);
   - the study's seeds (0–9, 100–109, 200–209) and their results are not used to choose or tune anything.
3. **Freedom inside the sandbox:** any variant, combination or tuning is allowed on sandbox data, but within each split:
   - nothing is fitted on that split's test queries;
   - the query's own label is never an input;
   - encoders stay frozen. Small learned models (e.g. a refusal "judge") are allowed, trained only on data built from the split's archive, never on its calibration or test queries.
4. **Log everything:** every attempt (idea, variant, date, key numbers, kept or dropped, and why) goes in `explore/LOG.md`, failures included. The number of attempts is reported if anything is promoted.
5. **Same yardstick:** each idea is compared with each encoder's primary score (CONCHv1.5/UNI2-h r₁, ResNet-50/Virchow2 r₃) and with tile consensus. Measures:
   - AUROC and AURC;
   - certified seeds and coverage at α = 10% and 20% (§6 risk-controlled rule, 10% start);
   - seen and unseen sites.
   Every exploration figure is titled "EXPLORATION — not a study result".
6. **Cost:** CPU freely; GPU re-encoding up to about 3 h in total is approved. Ask before any download over 5 GB or any new gated model.

## Ideas in this round (X1)
1. **Cross-model consensus (CMC).** Each encoder gives its own top-5 patient vote. The score measures how many of the other encoders agree with the base encoder's vote (variants: agreement share; agreement combined with r₁; agreement among foundation models only).
2. **Image–text cross-check (ITC).** Using a vision-language model's text encoder, compare the query (mean tile embedding from that model's image encoder) with text prompts for each diagnosis. Score = how strongly the text check supports the retrieval vote (e.g. its rank or margin among the archive's diagnoses). **Feasibility first:** find which text encoder we can legally use (CONCH v1 `MahmoodLab/CONCH`, TITAN's text side, or another). If it needs a new gated access or more than 5 GB, stop and ask.
3. **Learned refusal judge (LRJ).** Within each split, simulate no-match and wrong-vote cases **inside the archive only**: hide diagnoses, query archive patients against the rest, record errors. Train a small model (logistic regression or gradient boosting) on retrieval evidence to predict "this answer is wrong":
   - top-k similarities, r₁/r₂/r₃, TC, r₄, CN;
   - cross-model agreement.
   Its output is a score, thresholded with the §6 rule on the calibration set.
4. **Stain stability (SST).** Re-encode each query's tiles under a few small, fixed H&E colour perturbations (fixed seed). Score = how stable the vote and r₁ stay across perturbations. Start with CONCHv1.5 only (GPU).

## Promotion (only way into the paper)
If an idea clearly beats the yardstick on sandbox data:
1. Write `explore/PROMOTION_<idea>.md`: the exact frozen definition (no free parameters left), the sandbox evidence and the attempt log.
2. The PI and reviewer decide. If accepted, it gets a methodology entry and a pre-registration commit, and is evaluated **once** on vault seeds 400–409 (seen and unseen sites), then on the M5 slide track if available.
3. Only vault results may appear in the paper, labelled as a post-study addition, with the number of ideas tried disclosed.

Caveat for any promoted result: the vault reuses PathoROB-TCGA patients in new splits; the truly independent test is M5 (or another dataset).
