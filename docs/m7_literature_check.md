# M7 literature check: candidate refusal scores (Nov 2026)

Searched with Undermind (semantic search over the global corpus). One PDF read in full (Roesel 2026) and one in part (Xiong 2022). A narrow search result does not prove that nothing exists, so the novelty claims below are "not found", not "proven new".

| Candidate | Closest prior work | Verdict |
|---|---|---|
| **Tile consensus**: share of the query patient's tiles whose nearest archive tile carries the voted diagnosis | **Roesel et al. 2026**, "Pathology foundation models for training-free case retrieval in salivary gland tumors" (arXiv 2610.22087). A modified Chamfer similarity (query-to-case coverage + case-to-query support) separates correct from incorrect top-5 matches, AUC 0.65–0.75. No threshold, no refusal, no guarantee, no no-match queries, single site. **Kalra et al. 2020** (npj Digit Med, doi:10.1038/s41746-020-0238-2): majority-vote consensus over retrieved *slides*, not over query tiles. **Papernot & McDaniel 2018**, deep k-NN (arXiv 1803.04765): neighbour-label conformity as a confidence signal. | **Partly new.** The score is a natural patch-vote idea. What we did not find is its use as a refusal score with a risk guarantee, against no-match queries, across hospitals. Cite Roesel 2026 as the closest work. |
| **Class-normalised closeness**: percentile of S₁ among the archive's same-diagnosis S₁ values | **Jiang et al. 2018**, "To Trust or Not to Trust a Classifier" (NeurIPS; arXiv 1805.11783): Trust Score, the distance ratio to the predicted vs the nearest other class. **Sun et al. 2022**, k-NN OOD (ICML, doi:10.48550/arXiv.2204.06507). LocalScore (Su 2026) and class-conditional Mahalanobis (Graf 2026), already in our map. **Xiong et al. 2022**, NeighborAgg (doi:10.48550/arXiv.2211.16466): learned class-wise neighbour aggregation; no guarantee. | **Not new.** An adaptation of Trust Score / LocalScore. Useful as a strong, known baseline to compare against, not as a contribution. |
| **r₄ site-diverse agreement**: top-k agreement counted over distinct archive hospitals | **de Jong et al. 2025** (doi:10.48550/arXiv.2501.18055): a dataset-level robustness index from same-cancer vs same-hospital neighbours. A diagnostic of the encoder, not a per-query score. | **Not found as a per-query refusal score.** This is the most novel candidate. Caveat: unseen-hospital queries never retrieve their own hospital, so r₄ mainly guards against neighbours clustering in one archive hospital. |
| **Two-gate rule**: OOD gate first, then a risk-controlled threshold on r₁ | **Selective classification with OOD detection (SCOD):** Narasimhan et al. 2023 (ICLR; arXiv 2301.12386); Franc et al. 2023 (doi:10.48550/arXiv.2307.05199). **Selective conformal risk control:** Xu et al. 2025 (doi:10.48550/arXiv.2512.12844). | **Not new** as a principle. It also targets no-match queries, while our remaining errors are confident wrong votes on known diagnoses (M4a), and the Mahalanobis gate certified nothing (M2b). |

**Recommendation for M7 (≤ 3 candidates, §15b):**
1. **Tile consensus**: aimed at the main failure mode (wrong votes); partly new.
2. **r₄ site-diverse agreement**: most novel; aimed at the site problem.
3. **Class-normalised closeness**: framed explicitly as a Trust-Score/LocalScore-style known baseline, so any gain from 1 or 2 is measured against the best established alternative.

Drop the two-gate rule, because it is known and aimed at the wrong error type. Mention it in related work.

**Also relevant for related work:** Liu et al. 2026, CLEAR-WSI (arXiv 2611.07935), scalable diagnostic-driven WSI retrieval; it has no refusal.
