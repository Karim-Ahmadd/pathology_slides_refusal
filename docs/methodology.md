# Methodology — Knowing When There Is No Match

**Project:** *Knowing When There Is No Match: Archive-Aware Refusal and Cross-Site Robustness in Pathology Case Retrieval*
**Main question:** Can a pathology case-search system tell when its archive has **no** case of the query's diagnosis, and does that ability survive when the query comes from a hospital or scanner the archive has **never seen**?

> This file is the single source of truth for the experiments. Code must follow it. If something here is unclear or seems wrong, stop and ask instead of improvising.

**Version history**
- v2.2 (Nov 2026): after M1 review. Data roles fixed (PathoROB-TCGA = main tile set; Camelyon = closed-set cross-site check only; Tolkach excluded); canonical hospitals (alias merge, tissue brokers Group A only); Group B selection rule for the centre–diagnosis confound + balanced 4×4 check; §6 pre-registered scan start (≥ 30% calibration coverage) and −∞ grid point; encoder specifics (ResNet-50 layer-3 1024-d, CONCHv1.5 at 448 px, UNI2-h); release policy for embeddings; one tile per patient in the calibration set and patient-level bootstrap (tiles of one slide are correlated).
- v2.1 (Nov 2026): after M0 review (Q1–Q4). §6 risk-controlled rule fixed — label-free threshold grid, start at n_min, fixed-sequence at full δ (no Bonferroni); SGR binary search as sensitivity check; simulation check of the guarantee; hand-set rule uses the same scan (observed risk instead of bound); "nothing passes" reported as not certifiable.
- v2 (Nov 2026): hospital groups (seen / unseen), calibration-set contents, archive-as-reference repair formulas, per-hospital thresholds after recalibration, which repairs can change AUROC, recalibration α limit, query-source assumption, mosaic scoring, FNIR definition, candidate novelties.
- v1 (Oct 2026): original methodology.

---

## 0. The whole method in one paragraph

A frozen pathology foundation model turns tissue images into feature vectors. Each query is searched against an archive and the 5 most similar cases are retrieved. Three **refusal scores** (closeness r₁, margin r₂, agreement r₃) summarise that list. Each score gets a threshold chosen on a calibration set in two ways: by hand, or with a statistical risk guarantee (6 variants). The pipeline runs in three stages: (1) queries from **seen** hospitals — does refusal work? (2) queries from **unseen** hospitals — does it break? (3) unseen hospitals with **one repair switched on at a time** — which repair fixes it? Every result is measured over 10 splits with confidence intervals and paired tests.

---

## 1. Research approach

- A **controlled experiment**: change one thing at a time and measure the effect.
- **Encoders are frozen** (never retrained). Differences come from the refusal method, the hospital or the repair. *(Isensee 2024)*
- **Everything that is fitted** (thresholds, ComBat statistics, normalisation statistics, weights) uses **archive or calibration data only, never test data.** *(Dolezal 2022)*

## 2. Data

| Dataset | What it is | Used for |
|---|---|---|
| **PathoROB-TCGA** | 60,690 tiles (256 px, 30 per slide), 2,023 slides, 2,022 patients, **26 centres, 21 diagnoses** | **Main tile-level track** (all three stages) *(Kömen 2026)* — **run first** |
| **PathoROB-Camelyon** | 22,402 tiles, 5 centres, 2 classes (tumour / normal) | Closed-set cross-site retrieval check only (2 classes cannot support leave-diagnosis-out) |
| **PathoROB-Tolkach ESCA** | 16,300 tiles, 4 centres, 6 classes, no patient IDs | **Excluded** (case-level IDs only; one set overlaps TCGA oesophageal slides) |
| **TCGA whole slides** | Many organs and diagnoses; hospital coded in the slide ID | Slide-level track; sanity check vs published results *(Lei 2026, Alfasly 2025)* |
| **CHIME breast (optional)** | Same slides scanned on 5 scanners | Pure scanner-shift test *(Thiringer 2026)* |

**Hospital in the TCGA slide ID.** Barcode `TCGA-A2-A0T2-01Z-00-DX1`: **A2** is the *Tissue Source Site* (the hospital that sent the tissue); **A0T2** is the patient. A public table maps codes to institutions.

**Hospitals (canonical sites).** A committed alias map merges centres that are the same institution under two names (MSKCC / Memorial Sloan Kettering, UCSF, UNC). **Tissue brokers** (Asterand, ILSBio, Cureline, International Genomics Consortium) are not hospitals: they may be in Group A, never in Group B. Splits are by **patient** (one patient can have several slides or labels).

**Assumption (state it in the paper):** the query's source hospital is known — in deployment from who submits it and the slide metadata (DICOM institution / scanner fields); in our data from the TCGA barcode or PathoROB centre labels.

## 3. How a query is searched (pipeline)

1. **Tiling:** whole slides are cut into tiles (CLAM/TRIDENT-style).
2. **Frozen encoder → feature vector.**
   - Tile encoders: **CONCHv1.5, Virchow2, UNI2-h, ResNet-50** (ImageNet baseline). *(Kömen 2026, Shafique 2026, Thiringer 2026)*
   - Settings: ResNet-50 = ImageNet weights truncated after layer 3, average-pooled, 1024-d (CLAM/TRIDENT baseline). CONCHv1.5 at its official **448 px** (256-px tiles upsampled); 224 px only as an optional sensitivity check. UNI2-h (the version PathoROB benchmarks). Virchow2 may run with fp16 weights on the 4 GB laptop (recorded as a deviation).
   - Slide level: **TITAN** (one vector per slide, built on CONCHv1.5 tile features) *(Ding 2025)*, or a **mosaic** + tile encoder *(Kalra 2020, Lei 2026)*.
3. **Search:** cosine similarity (FAISS), top-5 archive cases.
4. **Refusal score + threshold:** show the top-5 or answer "no adequate match".
5. **Diagnosis suggestion:** majority vote of the top-5.

### 3a. Two comparison tracks (always compare at the same unit)

| Track | Data | One case = | Models |
|---|---|---|---|
| **Tile** | PathoROB-TCGA | one tile | CONCHv1.5, Virchow2, UNI2-h, ResNet-50 |
| **Slide** | TCGA | one slide | TITAN · mosaic + CONCHv1.5 · mosaic + Virchow2 · mosaic + UNI2-h · mosaic + ResNet-50 |

Research questions are answered **within each encoder and track**. TITAN vs mosaic + CONCHv1.5 isolates "learned slide summary vs tile voting" with the same underlying features.

### 3b. Mosaic retrieval *(Kalra 2020)*

- **Mosaic** = a set of ~20–50 representative tissue tiles per slide (group similar tiles by colour/texture, pick a few from each group). Each tile is encoded separately → a slide = a set of vectors.
- **Slide score:** for each query mosaic tile, cosine similarity to every tile of an archive slide's mosaic → keep its **best match** in that slide → slide score = **median** of these best matches.
- In practice: all archive mosaic tiles in one FAISS index; search each query tile; group hits by slide.
- **Refusal scores for mosaics:** r₁ = best slide score; r₂ = best slide score − best slide score with a different diagnosis; r₃ = share of the top-5 slides agreeing with the vote.

## 4. Right and wrong

| | Answered (top-5 shown) | Refused |
|---|---|---|
| **Match query** (diagnosis in archive) | ✅ vote right / ❌ **error** vote wrong | ⚠️ **false refusal** (lowers coverage, not an error) |
| **No-match query** (diagnosis missing) | ❌ **error** | ✅ correct |

- **Risk** = errors among answered ÷ answered. **Coverage** = answered ÷ all.
- Risk is always reported together with coverage (refusing everything gives 0% risk and 0% coverage).

## 5. The three refusal scores (each has its own scale → its own threshold)

| Score | Definition | Asks | Source |
|---|---|---|---|
| **r₁** | S₁ = similarity of the closest archive case | Is anything close? | Standard reject rule; open-set biometrics *(Su 2024)* |
| **r₂** | S₁ − S₂′, S₂′ = best case with a **different diagnosis** (plain S₁ − S₂ as a variant) | Is the winner clearly ahead? | *Jürgens 2026* (best for exact top-1); *Gisserot-Boukhlef 2024* |
| **r₃** | Share of the top-5 with the majority diagnosis (plus rank-based variant) | Do the neighbours agree? | *Bhatta 2025*; *Hellman 1970* (agreement reject rule) |

- All are **training-free** and use only the archive cases' similarities and diagnoses (never the query's label).
- Note *(Jürgens 2026)*: the gap was best for **exact top-1** correctness; for top-5/top-20 rank variance and confidence did better. Our error is a top-5 majority vote, so whether r₂ or r₃ wins is an open question (RQ1).
- The **best score is chosen in Stage 1** and stays fixed; repairs never change which score is used.

## 6. Thresholds: two rules per score → 6 variants

| Rule | How | Gives |
|---|---|---|
| **Hand-set** | Same grid, same n_min start, same strict → loose scan with stop at the first failure — but uses the **observed** calibration risk e/n ≤ α instead of the bound | No promise |
| **Risk-controlled** | Loosest τ whose **Clopper–Pearson upper bound** U(τ) ≤ α | With prob. ≥ 1 − δ, risk among answered ≤ α — **if** future queries resemble the calibration queries |

**Risk-controlled selection** *(fixed-sequence testing as in Learn-then-Test, Angelopoulos et al.; Clopper–Pearson bounds as in SGR, Geifman & El-Yaniv 2017; used for retrieval by Jürgens 2026; Cai 2023)*:
1. Choose α ∈ {5%, 10%, 20%}, δ = 0.05.
2. **Fix the threshold grid without calibration labels:** τ₁ (strictest) … τ_m (loosest) = 100 quantiles of the archive's leave-one-patient-out scores, plus **−∞** as the loosest point (answer everything), because no-match queries can score below every archive score. The order is fixed before any calibration error is looked at.
3. Score every labelled calibration query. For each τ_j: n_j = answered, e_j = errors.
4. **Pre-registered start of the scan:** start at the first τ_j whose calibration coverage is **≥ 30%** (counted from scores only, no labels) and with n_j ≥ n_min. This avoids a scan that dies on one early error among the strictest few dozen answers (M0 Q5 simulation: at 3% wrong votes, α = 10%, coverage 0.15 → 0.52 with the guarantee intact). For small sets (local recalibration, 30–50 cases) the n_min condition dominates. The plain n_min start is reported as a sensitivity check. n_min is defined as follows: where n_min = ⌈ln δ / ln(1 − α)⌉ is the smallest n at which 0 errors can pass (α = 5% → 59; 10% → 29; 20% → 14). Below n_min no threshold could ever pass, so testing there only stops the scan early.
5. U(τ_j) = `scipy.stats.beta.ppf(1 − δ, e_j + 1, n_j − e_j)` (Clopper–Pearson) at **full δ — no division by the number of thresholds.** Fixed-sequence testing keeps the guarantee without a Bonferroni correction because hypotheses are tested in a pre-set order and testing stops at the first failure.
6. Scan from strict to loose; keep the loosest τ_j with U ≤ α; **stop at the first failure.** If the first tested point fails, refuse everything (coverage 0) and report it.
7. **Freeze** τ̂ and apply it to test queries.

*Why the hand-set rule uses the same scan (v2.1):* the two rules then differ **only** in observed risk vs upper bound, so any difference in test risk is caused by the bound alone. (A no-early-stop hand-set variant may be reported as a sensitivity check; it uses the same grid and start.)
*When nothing passes:* τ̂ = +∞ (refuse everything) is a valid outcome, not an error. It is reported as "not certifiable at this α" — e.g. when α is close to the rate of wrong top-5 votes among confident matches, or with the 30–50-case recalibration set at α = 5% (§9). It is counted in the results tables.
*Sensitivity check (reported, not the main rule):* the original SGR binary search with δ/⌈log₂ m⌉.
*Why the change (v2.1):* the v2 text divided δ by the number of thresholds **and** stopped at the first failure. That double correction made the strictest thresholds (n of 1–10 answered) fail at once, so the scan stopped immediately: about 0.3% coverage at α = 10% even when scores separated almost perfectly (M0 reviewer simulation).
*Required check:* a simulation test that, over many synthetic calibration/test draws, the share of runs with test risk > α is ≤ δ (guarantee holds) and coverage is non-trivial when scores separate well.

### Calibration set
- From **all Group A hospitals** (held-out patients, disjoint from archive and test).
- Contains **both match and no-match** queries; no-match queries come from the same held-out diagnoses as that split's test no-match queries (different patients).
- **One tile per patient (v2.2).** Tiles from the same slide are strongly correlated (30 tiles per slide), but the Clopper–Pearson bound assumes independent queries. The calibration set therefore uses **one randomly chosen tile per calibration patient** (fixed seed). Test metrics use all test tiles, with CIs from a **patient-level** bootstrap.

## 7. No-match queries (leave-diagnosis-out)

- In each split, some diagnoses are **removed from the archive**; their cases become no-match queries.
- Difficulty *(Kahya 2026)*: **far** (organ absent from archive) · **near** (other diagnosis from an organ present) · **very-near** (sibling subtype of a diagnosis that stays).
- Match queries: remaining diagnoses, **leave-one-patient-out**. *(Lahr 2024, Lei 2026)*
- Roughly balanced match / no-match; the proportion is reported.

## 8. Hospital groups and conditions

| Group | Role |
|---|---|
| **Group A — seen hospitals** | Archive + calibration set + seen-site test queries (three disjoint patient sets) |
| **Group B — unseen hospitals** | Never in the archive; only cross-site test queries |

- **Seen-site (same-site) test:** query's hospital also contributed cases to the archive (other patients).
- **Unseen-site (cross-site) test:** query from a Group B hospital.
- **Optional cross-scanner:** same slides on another scanner.
- Splits are **balanced and stratified by hospital**, so refusal can't exploit the hospital signal. *(Zech 2018; Kömen 2026)*
- **Centre–diagnosis confound (TCGA).** Some diagnoses come from only 2–3 centres. **Group B rule:** a centre can be in Group B only if every diagnosis it contributes also has ≥ 10 patients in Group A centres. This way holding out B never removes a diagnosis by accident; diagnoses are removed only on purpose by leave-diagnosis-out. Each split records which B centres were eligible and chosen.
- **Confound-free check:** repeat RQ2 on PathoROB's balanced TCGA 4×4 design (diagnoses × centres fully crossed), where centre and diagnosis are independent by construction.

## 9. Repairs (RQ3): one per pipeline level, switched on one at a time

The **archive (Group A) is the reference** for the first four; the archive itself is never changed (no index rebuild).

| Level | Repair | Formula / action | Needs B labels | Can change AUROC | Source |
|---|---|---|---|---|---|
| Image (optional, one encoder) | **Reinhard** | per lαβ channel: x̃ = (x − μ_B) × σ_A/σ_B + μ_A (stats over many tissue tiles, background masked), then re-extract features | No | Yes | *Reinhard 2001; Kömen 2026 (+19%)* |
| Embedding | **Centring** | x̃ = x − μ_B + μ_A | No | Yes | special case of ComBat |
| Embedding | **ComBat (reference batch = archive)** | x = α + γ_site + δ_site·ε; empirical-Bayes estimates of B's shift/scale; x* = (x − γ*_B)/δ*_B mapped onto the archive's mean/sd per dimension | No | Yes | *Johnson 2007; Fortin 2018; Kömen 2026 (+28%)* |
| Score | **Z-norm** | S̃ = (S − m_B)/σ_B × σ_A + m_A (top-1 score stats from unlabelled queries) | No | **No** (monotonic per site) | *Auckenthaler 2000; Thiringer 2026* |
| Threshold | **Local recalibration** | Re-run Section 6 selection on 30–50 labelled B cases → B gets **its own** threshold τ̂_B | **Yes** | **No** | *Geifman 2017; Cai 2023; Jürgens 2026; Gisserot-Boukhlef 2024* |

Notes:
- **Per-hospital thresholds:** after recalibration, Group A queries keep τ̂_A; Hospital B queries use τ̂_B. τ̂_B is chosen on B-queries-vs-A-archive scores, exactly how it is used. Recalibrate again if the archive changes substantially, B's slides are added to the archive, or B changes scanner/staining.
- **Recalibration limit:** with 30–50 cases, 0 errors in 30 answers gives U = 9.5%, in 50 gives 5.8% → α = 5% cannot be certified; report α = 10% and 20%.
- **Z-norm and recalibration fix threshold fit, not lost separation.** Judge them by risk vs α, coverage and false-refusal rate, not AUROC.
- Repairs match **overall statistics**, not slide pairs. Site differences mix technical shift and case mix; site-stratified splits and the closed-set check guard against erasing biology.
- Optional final run: best label-free repair + local recalibration.

## 10. Three stages

| Stage | Queries from | Repairs | Output |
|---|---|---|---|
| 1 (RQ1) | Seen hospitals (A) | Off | Best score/threshold per encoder and difficulty |
| 2 (RQ2) | Unseen hospitals (B) / scanner | Off | Size of the cross-site drop |
| 3 (RQ3) | Unseen hospitals (B) | One at a time | Gap closed; closed-set accuracy effect |

## 11. Baselines

1. **Top-k without refusal** (always answers). *(Lei 2026, Alfasly 2025)*
2. **Global threshold:** r₁ with one hand-set threshold.
3. **Far-OOD gate** (ACIR-style: image-level "is this unusual?"). *(Nan 2025)*
4. **No repair** (Stage 2) for RQ3.

Closed-set sanity check: our no-refusal numbers should be close to Lei 2026 (TITAN ≈ 0.689 macro-F1) and Alfasly 2025 (Yottixel-UNI ≈ 44%).

## 12. Metrics

**Level 1 — quality of the score (all thresholds swept)**
- **AUROC** (match vs no-match; ties count half). Changes only when the order of scores changes.
- **FPR at 95% TPR.**
- **FNIR@FPIR 1% / 5%**: threshold set from the no-match scores so 1% / 5% pass (oracle, on test labels — for comparing scores only); FNIR = share of match queries **refused or with a wrong vote**. *(Su 2024 used it to compare models; we use it to compare scores.)* Use enough no-match queries (hundreds) for stable 1%.
- **Risk–coverage curve, AURC**; selective macro-F1 at 80% coverage. *(Zenk 2024, Jürgens 2026)*

**Level 2 — the frozen threshold**
- **Test risk vs α**, **coverage**, operating-point FPIR/FNIR, **false-refusal rate** (esp. cross-site).

**Other**
- **Closed-set top-1/top-5 macro-F1** (repairs must not harm normal search).
- **Gap closed** = (M_repair − M_unseen) / (M_seen − M_unseen).

## 13. Validation and statistics

- **10 random leave-diagnosis-out splits** per difficulty level; fixed seeds; versioned split files.
- Disjoint by **patient** (archive / calibration / test); by **site** for cross-site; recalibration cases excluded from B's test set.
- **95% bootstrap CIs** on every number, resampling **patients**, not tiles, *(Christodoulou 2025)*; **paired Wilcoxon** across splits; **breakdown by diagnosis and rarity** *(Oakden-Rayner 2020)*.

**Decision rules**
- RQ1: best score beats the global-threshold baseline (Wilcoxon p < 0.05, CI shows improvement).
- RQ2: CI of the AUROC drop excludes 0, or CI of test risk lies above α.
- RQ3: a repair closes ≥ 50% of the gap with ≤ 2 points closed-set loss (for Z-norm / recalibration: gap closed in risk/coverage terms).

## 14. Implementation

- Python 3, PyTorch, timm, Hugging Face weights (gated: UNI2-h, CONCHv1.5, Virchow2, TITAN), OpenSlide, CLAM/TRIDENT tiling, FAISS, scikit-learn, pyComBat/neuroCombat, SciPy, statsmodels.
- **Compute plan:** develop and test on the laptop (RTX 3050 Ti, 4 GB: fp16, small batches; fine for ResNet-50, CONCH, UNI); bulk feature extraction on a rented GPU (vast.ai); everything after extraction runs on cached embeddings on CPU.
- **Order:** PathoROB tile track first (all three stages), then TCGA slide track (pre-extracted features if available, else a subset with mosaics), CHIME only if access arrives.
- **Release policy:** TCGA-derived files are CC-BY-NC-SA (non-commercial, same licence). Released for replication: split files, per-query results, ResNet-50 embeddings. Embeddings from gated models (CONCHv1.5, UNI2-h, Virchow2) are **not** released unless their terms clearly allow it; replicators re-extract them (≈ 2.5 h laptop GPU / ≈ 30 min rented GPU) after requesting access.
- **Reproducibility levels:** (1) per-query result files + split files → all tables/figures in minutes; (2) released embeddings (~1–5 GB, licence permitting) → all experiments on CPU; (3) 10–20-slide sample → re-extract and compare features (cosine ≈ 1). Docker image, configs, seeds, one `make` target per level.

## 15. Candidate novelties (pending literature check — not yet in scope)

| Idea | Summary | Status |
|---|---|---|
| **r₄ site-diverse agreement** | Agreement counted across distinct archive hospitals among the top-k | Candidate (low effort) |
| **Shift-aware risk control** | Reweight archive calibration cases by density ratio w = P(B|x)/P(A|x) from B's **unlabelled** queries; weighted counts + effective n; label-free threshold for B. Compare with local recalibration. *(Tibshirani et al. 2019; Bickel et al. 2007; Angelopoulos et al.)* | Candidate (strongest novelty) |
| Archive self-calibration | Create no-match calibration queries by holding out archive diagnoses | Candidate |
| Recalibration alarm | Detect from unlabelled B scores when the guarantee is likely broken | Candidate |
| Benchmark name | e.g. "PathNoMatch" open-set cross-site protocol | Optional |

## 16. Future work / limitations

- Learned or density-based scores (distance profiles: *Wang 2026*, ≈ +0.01 AUROC, no guarantee; class-conditional Mahalanobis).
- Queries with **unknown source hospital**: infer the site from the embedding; unrecognised site → stricter default threshold; only Reinhard works per single slide.
- **Generative stain normalisation** (GAN/diffusion): risk of hallucinated tissue features → false matches; verify on same-slide multi-scanner data.

---

# References (short citation → paper)

- **Alfasly 2025** — "Validation of histopathology foundation models through whole slide image retrieval," *Sci. Rep.* https://doi.org/10.1038/s41598-025-88545-9
- **Auckenthaler 2000** — "Score normalization for text-independent speaker verification systems," *Digit. Signal Process.* https://doi.org/10.1006/dspr.1999.0360
- **Bernhardt 2022** — "Failure detection in medical image classification: a reality check and benchmarking testbed," *TMLR.* https://arxiv.org/abs/2205.14094
- **Bhatta 2025** — "Are you in or out (of gallery)? Wisdom from the same-identity crowd," *ICCV Workshops.* https://doi.org/10.1109/ICCVW69036.2025.00625
- **Cai 2023** — "Risk controlled image retrieval," arXiv:2307.07336. https://arxiv.org/abs/2307.07336
- **Christodoulou 2025** — "False promises in medical imaging AI?," arXiv:2505.04720. https://arxiv.org/abs/2505.04720
- **Ding 2025** — "A multimodal whole-slide foundation model for pathology" (TITAN), *Nat. Med.* https://doi.org/10.1038/s41591-025-03982-3
- **Dolezal 2022** — "Uncertainty-informed deep learning models enable high-confidence predictions for digital histopathology," *Nat. Commun.* https://doi.org/10.1038/s41467-022-34025-x
- **Fortin 2018** — "Harmonization of cortical thickness measurements across scanners and sites," *NeuroImage.* https://doi.org/10.1016/j.neuroimage.2017.11.024
- **Gisserot-Boukhlef 2024** — "Towards trustworthy reranking: a simple yet effective abstention mechanism," *TMLR.* https://arxiv.org/abs/2402.12997
- **Hellman 1970** — "The nearest neighbor classification rule with a reject option," *IEEE TSSC.* https://doi.org/10.1109/TSSC.1970.300339
- **Isensee 2024** — "nnU-Net revisited," *MICCAI.* https://arxiv.org/abs/2404.09556
- **Johnson 2007** — "Adjusting batch effects in microarray expression data using empirical Bayes methods" (ComBat), *Biostatistics.* https://doi.org/10.1093/biostatistics/kxj037
- **Jürgens 2026** — "When should we trust the annotation? Selective prediction for molecular structure retrieval from mass spectra," arXiv:2603.10950. https://arxiv.org/abs/2603.10950
- **Kahya 2026** — "Training-free out-of-distribution detection for pathology whole-slide images," arXiv:2608.01407. https://arxiv.org/abs/2608.01407
- **Kalra 2020** — "Yottixel," *Med. Image Anal.* https://doi.org/10.1016/j.media.2020.101757
- **Kömen 2026** — "Towards robust foundation models for digital pathology" (PathoROB), *Nat. Commun.* https://doi.org/10.1038/s41467-026-73923-2
- **Lahr 2024** — "Analysis and validation of image search engines in histopathology," *IEEE Rev. Biomed. Eng.* https://doi.org/10.1109/RBME.2024.3425769
- **Lei 2026** — "Validation of whole-slide foundation models for image retrieval in TCGA data," arXiv:2605.00902. https://arxiv.org/abs/2605.00902
- **Nan 2025** — "Revisiting medical image retrieval via knowledge consolidation" (ACIR), *Med. Image Anal.* https://doi.org/10.1016/j.media.2025.103553
- **Oakden-Rayner 2020** — "Hidden stratification causes clinically meaningful failures in machine learning for medical imaging," *ACM CHIL.* https://doi.org/10.1145/3368555.3384468
- **Reinhard 2001** — "Color transfer between images," *IEEE CG&A.* https://doi.org/10.1109/38.946629
- **Shafique 2026** — "Reliability of foundation models for image retrieval in histopathology," *npj Imaging.* https://doi.org/10.1038/s44303-026-00174-7
- **Su 2024** — "Open-set biometrics: beyond good closed-set models," *ECCV.* https://doi.org/10.1007/978-3-031-73033-7_14
- **Thiringer 2026** — "Scanner-induced domain shifts undermine the robustness of pathology foundation models," arXiv:2601.04163. https://arxiv.org/abs/2601.04163
- **Wang 2026** — "Gallery-distance profiles for open-set person re-identification with frozen encoders in camera networks," *Sensors.* https://doi.org/10.3390/s26175479
- **Zech 2018** — "Variable generalization performance of a deep learning model to detect pneumonia in chest radiographs," *PLoS Med.* https://doi.org/10.1371/journal.pmed.1002683
- **Zenk 2024** — "Comparative benchmarking of failure detection methods in medical image segmentation," arXiv:2406.03323. https://arxiv.org/abs/2406.03323
- *To verify before citing (named from memory):* Geifman & El-Yaniv 2017 (SGR, NeurIPS); Tibshirani et al. 2019 (conformal prediction under covariate shift, NeurIPS); Bickel et al. 2007 (ICML); Angelopoulos et al. (Learn then Test; conformal risk control).
