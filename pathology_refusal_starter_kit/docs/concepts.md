# Explained concepts: reference notes (Q&A from the proposal sessions)

Short, beginner-level explanations with worked examples. All numbers in examples are illustrative unless a paper is cited.

**Contents**
1. Data and hospitals
2. Tiles vs whole slides, the mosaic, and how mosaic retrieval works
3. What "risk" means
4. Risk-controlled threshold: how it's made, step by step
5. The upper bound: standard-deviation version vs Clopper–Pearson
6. Why test risk can differ from calibration risk
7. Evaluation: two levels of metrics
8. Why 3 scores × 2 threshold rules, and where the idea came from
9. Baselines
10. Synthesis-table terms: "stop gate" and "set size"
11. Kahya 2026 (ZIO): pathology OOD detection
12. Other refusal methods, and the distance-profile model (Wang 2026)
13. Repair: Reinhard colour transfer (with worked example)
14. Repair: ComBat and empirical Bayes (with worked example)
15. TITAN vs Prov-GigaPath, and how iBOT learns from the tile-vector grid
16. FNIR@FPIR: how it is computed and used
17. AUROC: what it is, how r₁/r₂/r₃ feed it, how it changes, and when it's used

---

## 1. Data and hospitals

**Hospital in the TCGA slide ID.** Barcode example: `TCGA-A2-A0T2-01Z-00-DX1`.
- **A2** is the *Tissue Source Site* code, i.e. the hospital that sent the tissue.
- **A0T2** is the patient.
- A public table maps each code to its institution.

**Hospital groups are the same in every stage.**
- **Group A** hospitals (e.g. 1–20) provide the **archive + calibration set**.
- **Group B** hospitals (e.g. 21–30) are held out and never in the archive.

| Stage | Archive and calibration | Test queries from | Measures |
|---|---|---|---|
| 1 Same-site (RQ1) | Group A | Group A (other patients) | Does refusal work? |
| 2 Cross-site (RQ2) | Group A | Group B | Does it survive a new hospital? |
| 3 Repair (RQ3) | Group A | Group B, one repair on | Which repair recovers the loss? |
| Optional | Group A | Same slides on another scanner | Scanner effect alone |

Details:
- "Same-site" still means several hospitals.
- Patients are never matched to their own slides (leave-one-patient-out).
- Splits are **balanced by hospital**, so a refusal can't be made just by recognising the hospital.
- **Local recalibration** is the only repair that uses Group B labels: 30–50 cases, kept out of B's test set.

---

## 2. Tiles vs whole slides, the mosaic, and mosaic retrieval

**Which models read what**

| Model | Input | Output |
|---|---|---|
| CONCHv1.5, Virchow2, UNI, ResNet-50 | One small tile | One vector per tile |
| TITAN | All of a slide's CONCHv1.5 tile features | One vector per slide |

**Two comparison tracks (always compare at the same unit)**
- **Tile track (PathoROB, 34 centres; tiles only):** the 4 tile encoders, head to head on the same tiles.
- **Slide track (TCGA):**
  - TITAN;
  - mosaic + CONCHv1.5 / Virchow2 / UNI / ResNet-50.

  All return "top-5 similar **slides**". This is how *Lei 2026* (TITAN 0.689 vs mosaic + CONCH 0.656) and *Alfasly 2025* (GigaPath slide embedding 42% vs mosaic + UNI 44%) compared them in one experiment. TITAN vs mosaic + CONCHv1.5 isolates "learned slide summary vs tile voting" with the same features.

**What a mosaic is** *(Kalra 2020, Yottixel)*
- A set of **small square tissue pictures**, about 20–50 tiles of roughly 1,000 × 1,000 px, picked from every tissue region (group similar tiles, pick a few from each group).
- **Not** one stitched image and **not** a vector. After encoding, the slide is represented by **a set of vectors**, one per tile.
- It covers only a few percent of the slide's area: fast, but a small rare region can be missed.

**How mosaic retrieval works** (cosine similarity tile-by-tile, then combined per slide)

Query mosaic q1–q3 vs archive slide X's mosaic x1–x4:

| | x1 | x2 | x3 | x4 | best |
|---|---|---|---|---|---|
| q1 | 0.62 | **0.91** | 0.55 | 0.70 | 0.91 |
| q2 | 0.48 | 0.60 | **0.83** | 0.51 | 0.83 |
| q3 | **0.88** | 0.66 | 0.59 | 0.72 | 0.88 |

1. Slide score = **median** of the best matches = median(0.91, 0.83, 0.88) = **0.88**. The median stops one odd tile from dominating. Yottixel describes the same thing as the "median of minimum distances", where cosine distance = 1 − similarity.
2. Repeat for every archive slide, rank them, take the top 5 and vote: X ductal 0.88, Y ductal 0.85, Z lobular 0.80, W ductal 0.79, V ductal 0.76 → **ductal**.
3. Refusal scores from the slide scores:
   - r₁ = 0.88;
   - r₂ = 0.88 − 0.80 = 0.08 (gap to the best slide with another diagnosis);
   - r₃ = 4 of 5 agree.
4. **In practice:** put all archive mosaic tiles in a **FAISS** index, search each query tile, and group the hits by slide. A variant: each retrieved tile casts one vote for its slide.
5. The original Yottixel used binary barcodes and Hamming distance; foundation-model features use cosine similarity.
6. **TITAN route:** all tiles → one slide vector → compare slide vectors. Ranking, voting and refusal are the same.

---

## 3. What "risk" means

| | System answers (top-5) | System refuses |
|---|---|---|
| **Match query** (diagnosis in the archive) | ✅ right vote / ❌ **error** if the vote is wrong | ⚠️ **false refusal** (lowers coverage, **not** counted in risk) |
| **No-match query** (diagnosis missing) | ❌ **error**: misleading cases shown | ✅ correct refusal |

- **Risk** = errors among answered ÷ number answered. This is the share of shown results that mislead.
- **Coverage** = answered ÷ all queries.

**Is a refused match query counted in risk?** No. Nothing is shown, so nothing misleading reaches the pathologist. It is counted in **coverage** (lower), the **false-refusal rate** and **FNIR**. Unnecessary refusals can even raise risk slightly. Example: answering 75 instead of 80 with the same 8 errors gives 8/75 ≈ 10.7% instead of 10%, because correct answers were removed. That's why risk is always reported together with coverage (a system that refuses everything has 0% risk and 0% coverage).

Example: 100 queries (70 match, 30 no-match). The system answers 80: 66 correct, 4 wrong votes, 10 no-match answered. It refuses 20 no-match queries. **Risk = 14/80 = 17.5%; coverage = 80%.**

---

## 4. Risk-controlled threshold: how it's made

Goal: "At most **α = 10%** of shown results are wrong, with **95%** confidence (δ = 5%)."
1. Build a labelled calibration set from Group A, e.g. 300 queries (200 match, 100 no-match).
2. Score every query (e.g. r₁).
3. For each candidate threshold τ: n = answered, e = errors.
4. Compute the Clopper–Pearson upper bound U for each τ.
5. Pick the **loosest** τ with U ≤ α, then **freeze** it.

| τ | n | e | Observed | Upper bound | ≤ 10%? |
|---|---|---|---|---|---|
| 0.70 | 280 | 45 | 16.1% | 20.1% | ❌ |
| 0.75 | 250 | 30 | 12.0% | 15.9% | ❌ |
| 0.80 | 220 | 15 | 6.8% | 10.3% | ❌ (observed looks fine, but too uncertain) |
| **0.85** | 180 | 6 | 3.3% | **6.5%** | ✅ **chosen** |
| 0.90 | 120 | 1 | 0.8% | 3.9% | ✅ |

- A simple rule (observed ≤ α) would pick 0.80. The risk-controlled rule picks 0.85. The difference is the guarantee.
- δ is made slightly stricter because many thresholds are tried.
- **Local recalibration** = repeat steps 1–5 with 30–50 labelled cases from the new hospital.

**Recipe source:** Jürgens 2026 (gap score + risk-controlled threshold + risk–coverage). Cai 2023 shows a calibration-set guarantee in image retrieval.

---

## 5. The upper bound: two versions

**Simple version (uses the standard deviation).** Example: 8 errors in 200.
- p̂ = 0.04.
- SE = √(0.04 × 0.96 / 200) ≈ 0.014.
- Upper bound = 0.04 + 1.645 × 0.014 ≈ **6.3%**.

**Clopper–Pearson (used in the project).** The highest true error rate that could still plausibly (≥ 5% chance) produce so few errors.
- **0 errors in 50:** solve (1 − p)⁵⁰ = 0.05 → p = **5.8%**.
- **8 errors in 200:** p = **7.1%**, where P(≤ 8 errors) drops to 5%.

| p | P(≤ 8 errors in 200) |
|---|---|
| 4% | 59% |
| 5% | 33% |
| 6% | 15% |
| 7.1% | **5% → bound** |
| 8% | 1.8% |

- In code: `scipy.stats.beta.ppf(0.95, e+1, n−e)`.
- Why not the standard-deviation version: it's overconfident for small n and few errors. With 0 errors it claims 0% risk.

| Calibration result | SD bound | Clopper–Pearson |
|---|---|---|
| 8 / 200 | 6.3% | 7.1% |
| 1 / 50 | 5.3% | 9.1% |
| 0 / 50 | 0% | 5.8% |

---

## 6. Why test risk can differ from calibration risk

1. **Luck of the draw (covered by the guarantee).** A different random sample of similar queries gives a slightly different rate. The upper bound absorbs this. Same-site test risk should stay ≤ α.
2. **Different queries (not covered; this is RQ2).** A new hospital shifts the features and scores. Example with the r₁ threshold at 0.80:
   - Group A: answers 160/200, risk 5% ✅.
   - Hospital B: correct matches drop to 0.75–0.85 and are **falsely refused**; some no-match queries rise above 0.80 and are **wrongly answered**. It answers 120/200 with risk **15%** ❌.
   - Repairs try to bring the risk back under α.

---

## 7. Evaluation: two levels of metrics

**Level 1: quality of the score (no deployed threshold; all thresholds swept)**
- **AUROC:** how often a match query scores above a no-match query.
- **FNIR@FPIR 1% / 5%:** fix the share of no-match queries let through, then measure the share of real matches refused. It uses its own oracle threshold set on test data, so it shows the best the score could do *(Su 2024)*.
- **Risk–coverage curve / AURC** *(Zenk 2024, Jürgens 2026)*.

**Level 2: the threshold actually chosen (frozen from calibration)**
- Test **risk vs α** (did the guarantee hold?), **coverage**, actual **FPIR/FNIR**, and **closed-set accuracy**.
- Optional: plot the deployed point next to the score's curve. Example: deployed FPIR 4%, FNIR 30% vs the best possible FNIR 22% at FPIR 4%, an 8-point "price" of not seeing the test data. It grows under hospital shift.

**Main comparisons**
- Scores: r₁ vs r₂ vs r₃ (RQ1).
- Same-site vs cross-site (RQ2).
- Repair vs no repair (RQ3).

All with bootstrap CIs, paired Wilcoxon tests over 10 splits, and breakdowns by difficulty and rarity.

---

## 8. Why 3 scores × 2 threshold rules, and where the idea came from

| Score | Measures | Scale | Example threshold | Source |
|---|---|---|---|---|
| r₁ top-1 | Is anything close? | 0–1 | 0.80 | Standard baseline; open-set biometrics *(Su 2024)* |
| r₂ gap | Is the winner clearly ahead? | 0–~0.3 | 0.05 | *Jürgens 2026, Gisserot-Boukhlef 2024* |
| r₃ agreement | Do the neighbours agree? | 1–5 votes | 4 of 5 | *Bhatta 2025* (97.7% vs 71.4%); *Hellman 1970* (agreement reject rule) |

- Each score has its own scale, so **each needs its own threshold**.
- r₂ and r₃ are relative, so they may survive a uniform hospital shift better than r₁. That is testable in RQ2.
- **2 rules:** hand-set (what a practitioner would do) vs risk-controlled (statistical promise). That gives 6 variants, so a gain can be attributed to the **signal** or to **how the threshold is chosen**.
- **Own contribution:** risk control applied to **all three** scores, in **pathology**, tested **across hospitals**. Cai 2023 and Jürgens 2026 assumed future queries resemble the calibration ones.
- **Pending fix:** the proposal cites Hellman for r₁; it belongs with r₃.

---

## 9. Baselines

1. **Top-k without refusal:** today's practice. Coverage 100%, and every no-match query becomes an error *(Lei 2026, Alfasly 2025)*.
2. **Global threshold:** r₁ with one fixed, hand-set threshold for every query. RQ1's decision rule is "beat this".
3. **Far-OOD gate:** in the style of ACIR *(Nan 2025)*. Checks only whether the query image is unusual. Expected to catch far queries but miss near and very-near ones.
4. **No repair:** the Stage 2 pipeline, used for RQ3.

---

## 10. Synthesis-table terms

- **Stop gate (ACIR, Nan 2025):** a small network rebuilds the query image. If it rebuilds it badly, retrieval is **stopped**. It looks at the image alone, not at whether the archive has a match, and was tested only on images from other modalities (MRI, retina).
- **Set size (Cai 2023):** no refusal. It returns **more results when unsure**, calibrated so the true match is inside the list with probability ≥ 1 − α. It assumes a match always exists, so a no-match query just gets a longer wrong list.

---

## 11. Kahya 2026 (ZIO): pathology OOD detection

- **Idea:** with TITAN or CONCH, build a **prototype** per known class from a text description ("an H&E image of lung adenocarcinoma") plus one example slide. Score = highest similarity to any prototype (MaxLogit). A low score means "unknown", so the model **abstains**. Training-free.
- **Difficulty ladder** (more than 14,700 slides):

| Level | Example (lung model) | AUROC |
|---|---|---|
| Very-far | Different stain (IHC) | ≈ 99.96 |
| Far | Different organ | high |
| Near | Similar tumour from another organ (breast adenocarcinoma) | ≈ 95 |
| Very-near | Look-alikes, rare subtypes | rare brain cancers ≈ 97 |

- **Use in this project:** your no-match queries follow this ladder (far / near / very-near). Their score ≈ your r₁.
- **Difference:** it protects a **classifier** with a fixed class list. Yours protects an **archive** whose contents differ per hospital and change over time. It has no cross-hospital test.

---

## 12. Other refusal methods, and the distance-profile model

| Method | Idea | Reported | Catch |
|---|---|---|---|
| Distance profiles *(Wang 2026)* | 9 distance statistics + logistic regression | Best of 7 frozen-feature scores, but only **+0.0095 AUROC** over nearest distance | Trained on other datasets; threshold = 95th percentile, **no guarantee** |
| LocalScore *(Su 2026)* | Local class density | FNIR@FPIR 53% → 40% | Needs many cases per class |
| Class-aware Mahalanobis *(Graf 2026)* | Per-class distance + per-class threshold | Detects unseen lesions | Many calibration cases per class |
| Linear list model *(Gisserot-Boukhlef 2024)* | Small model on score-list statistics | nAUC 37.4% vs 28.5% | Calibration failed across domains |
| Open-set training *(Su 2024)* | Retrain the encoder | 45.98% → 43.48% error | Breaks the frozen-encoder design |

**Wang 2026, exactly (SDSE):**
1. Frozen OSNet; distances to all gallery images.
2. 9 statistics: nearest, second-nearest, mean, std, median, max, coefficient of variation, gap, SoftCV.
3. Regularised logistic regression trained on episodes from **other** datasets (80 per dataset; 40 known + 40 pseudo-unknown identities).
4. Threshold = 95th percentile of leave-one-out gallery scores (about 5% of known people rejected).
5. Gains are clearest across camera networks. They come mainly from combining local and global distance evidence. It struggles with sparse identities (≈ rare diagnoses).

**Takeaway:** simple signals carry most of the information. This is a possible optional 4th score (thresholded with risk control) or future work.

---

## 13. Repair: Reinhard colour transfer *(Reinhard 2001)*

**Method**
1. Convert RGB → XYZ → LMS → log → **lαβ**: l = brightness, α = yellow–blue, β = red–green. The channels are almost independent, unlike RGB.
2. For each channel: **new = (pixel − source mean) × (target std ÷ source std) + target mean**.
3. Convert back to RGB.

Results: plausible colour transfers; the same transfer done in RGB "doesn't improve the image". **Limitation:** it works only when the two images have similar composition.

**Pathology use:**
- It works across **patients and hospitals for the same tissue type**, because it only corrects colour statistics.
- It fails when content differs (stroma-heavy vs tumour-heavy tiles, different organs, white background).
- Mitigations:
  - compute statistics on **tissue pixels only**;
  - compute them over **many tiles per slide or per hospital**, not per tile;
  - use a reference from the same tissue type.

**Worked example** (Hospital B more purple and paler than archive A):

| Channel | B mean / std | Archive mean / std | Ratio |
|---|---|---|---|
| l | 0.55 / 0.15 | 0.45 / 0.18 | 1.2 |
| α | 0.20 / 0.08 | 0.12 / 0.05 | 0.625 |

| Pixel | α before → after | l before → after |
|---|---|---|
| Nucleus | 0.32 → **0.195** | 0.30 → **0.15** |
| Cytoplasm | 0.20 → **0.120** | 0.55 → **0.45** |
| Stroma | 0.10 → **0.058** | 0.75 → **0.69** |

- The colour moves to the archive's style, the contrast is matched, and the **order is kept** (nuclei are still darkest and most purple).
- Then convert back to RGB, **re-extract features** (optional; one encoder only), and re-run.
- Evidence: +19% robustness *(Kömen 2026)*.
- Risk: strong encoders may already be colour-robust.

---

## 14. Repair: ComBat and empirical Bayes *(Johnson 2007; Fortin 2018; Kömen 2026)*

**Original problem:** lab batches add non-biological shifts to gene-expression data. Older methods needed batches of more than 25 samples.

**Method (location–scale model)**
1. **Standardise** each feature (known biology can be protected as a covariate).
2. **Estimate each batch's shift and scale with empirical Bayes:** learn the batch's overall pattern across **all** features, then shrink each feature's noisy estimate toward it (parametric or non-parametric prior).
3. **Adjust:** remove the shift and scale, then return to the common scale.

**Evidence**
- Independent comparison of six methods (Chen et al. 2011): about 98% of batch variation removed; AUC 0.937 vs 0.854 uncorrected; best with **small** batches.
- MRI scanners: biology preserved *(Fortin 2018)*.
- Pathology foundation-model embeddings: +28% robustness *(Kömen 2026)*.

**Mapping to this project:** gene → **embedding dimension**; batch → **hospital**. Shift and scale are estimated from Hospital B's **unlabelled** query embeddings.

**Empirical Bayes in one formula**

final shift = w × (this dimension's own estimate) + (1 − w) × (hospital's overall pattern)

The weight w is small when the hospital has few samples (trust the pattern) and close to 1 with many samples.

**Worked example** (4 dimensions, Hospital B sends only 4 tiles; shift only)

| | dim 1 | dim 2 | dim 3 | dim 4 |
|---|---|---|---|---|
| Archive mean | 0.30 | 0.50 | 0.20 | 0.40 |
| B mean (4 tiles) | 0.45 | 0.64 | 0.35 | 0.58 |
| Raw shift | +0.15 | +0.14 | +0.15 | +0.18 (one odd tile) |
| Weight w | 0.49 | 0.31 | 0.47 | 0.22 |
| **EB shift** (pattern +0.155) | +0.153 | +0.150 | +0.153 | **+0.161** |

| B tile | Before | After (minus EB shift) |
|---|---|---|
| t1 | 0.48, 0.62, 0.37, 0.52 | **0.33, 0.47, 0.22, 0.36** |
| t2 | 0.40, 0.66, 0.33, 0.58 | 0.25, 0.51, 0.18, 0.42 |
| t3 | 0.47, 0.70, 0.31, 0.55 | 0.32, 0.55, 0.16, 0.39 |
| t4 | 0.45, 0.58, 0.39, 0.67 | 0.30, 0.43, 0.24, 0.51 |

**Effect on retrieval:** t1 (truly ductal) vs archive ductal case X = (0.31, 0.49, 0.21, 0.40).
- Distance **0.29 before** → **0.05 after**.
- Before, the hospital offset could cause a false refusal. After, X is the top match.

**Risk:** at test time the diagnosis is unknown and can't be protected. If Hospital B sends mostly one tumour type, part of the "shift" is biology and gets erased. That's why closed-set accuracy (≤ 2-point loss) is monitored and splits are site-stratified.

---

## 15. TITAN vs Prov-GigaPath, and how iBOT learns from the grid

Both are **slide encoders**: a tile encoder turns tiles into vectors, then a second network combines thousands of tile vectors into **one slide vector**.

| | Prov-GigaPath *(Xu 2024)* | TITAN *(Ding 2025)* |
|---|---|---|
| Tile features from | Its own DINOv2 tile encoder (1.38 B tiles, 171,189 slides, 28 centres) | Frozen **CONCHv1.5** (image + text model) |
| How tiles are combined | One long sequence (LongNet, dilated attention, up to ~70,000 tiles) | **2D grid** that keeps tile positions (ViT) |
| Learns from | Images only (masked-autoencoder reconstruction) | 1) images (iBOT) → 2) 423,122 synthetic region captions (PathChat) → 3) 182,862 real reports (CoCa) |
| Data | 171k slides | Mass-340K: 335,645 slides, 20 organs |
| Text abilities | No | Yes (zero-shot, report search and generation) |
| Retrieval evidence | Weakest slide model in *Lei 2026* (0.590); slide vector 42% vs mosaic + UNI 44% *(Alfasly 2025)* | Best in *Lei 2026* (0.689); +30.8% rare-cancer retrieval over GigaPath |

Both still carry a **site and scanner fingerprint** (TITAN's authors say so), which is the cross-site problem this project tests.

**TITAN reads vectors, not pixels**

```
 pixels ──► CONCHv1.5 ──► tile vectors (grid) ──► TITAN ──► 1 slide vector
           (sees images)                       (sees only numbers)
```

- TITAN can only be as good as CONCHv1.5's tile vectors. Any colour or hospital fingerprint is inherited.
- Repairs can act at either level: Reinhard changes **pixels** before CONCHv1.5; ComBat changes **vectors** (tile vectors before TITAN, or TITAN's slide vector).

**How iBOT learns from the grid (self-supervised, no labels)**
- The grid: a slide region (about 8k × 8k px) is split into tiles. Each tile becomes a CONCHv1.5 vector, and the vectors are kept in position, giving roughly a 16 × 16 grid, like a tiny image whose "pixels" are vectors.
- **Student:** the ViT being trained. **Teacher:** a slowly updated copy of the student (moving average of its weights), so its targets are stable.
- Two views of the same grid are made (crops, flips, rotations).
  1. **Summaries agree (self-distillation):** the student's summary of view A must match the teacher's summary of view B. It learns what the region *is*, regardless of crop or rotation.
  2. **Fill in the blanks (masked modelling):** some grid cells are hidden from the student, which must predict the teacher's output at those cells from the neighbours. It learns **context**: how tissue patterns fit together across the slide.
- The teacher's outputs are centred and sharpened, so the networks can't collapse to a constant answer.
- After pretraining, a whole slide's grid gives one meaningful slide vector. The caption and report alignment stages build on it.

---

## 16. FNIR@FPIR: how it is computed and used
17. AUROC: what it is, how r₁/r₂/r₃ feed it, how it changes, and when it's used

**The two rates**
- **FPIR:** the share of **no-match** queries wrongly answered (misleading results shown).
- **FNIR:** the share of **match** queries lost, either refused or answered with the wrong diagnosis (useful answers missed).
- A stricter threshold lowers FPIR but raises FNIR.

**FNIR@FPIR = 1%** asks: "If only 1% of no-match queries may get through, how many genuine matches are lost?" **Lower is better.** It comes from open-set biometrics *(Su 2024)*.

**How to compute it** (one score, one condition, one split; example: 100 no-match and 200 match test queries, score r₂)
1. Set the threshold from the **no-match** scores: for FPIR 1%, only 1 of the 100 scores lies above it (e.g. 0.086); for 5%, 5 of 100 (e.g. 0.061).
2. Count the match queries lost at that threshold:

| | Threshold | Match queries lost | FNIR |
|---|---|---|---|
| FPIR = 1% | 0.086 | 90 / 200 | **45%** |
| FPIR = 5% | 0.061 | 50 / 200 | **25%** |

3. Repeat for r₁ and r₃. Example at FPIR 1%: r₁ 60%, r₂ 45%, r₃ 52%, so r₂ separates best at the strict end.

The threshold is set **on the test set using its labels** (an oracle). The metric is for **comparing scores fairly**, not for deployment.

**Use in the project**

| Question | Comparison |
|---|---|
| RQ1: best score? | FNIR@FPIR 1% / 5% for r₁ vs r₂ vs r₃ (plus baselines), same-site |
| RQ2: does it break? | Same score, same-site vs cross-site (e.g. 45% → 70% at Hospital B) |
| RQ3: does a repair help? | Cross-site, each repair on vs off |
| By difficulty | Far, near and very-near no-match queries separately |

Always over 10 splits, with 95% bootstrap CIs and paired Wilcoxon tests (e.g. r₂ vs r₁).

**Why 1% and 5%:** showing a misleading match is the dangerous clinical error, so scores are compared where very few no-match queries pass. That is where they differ most. AUROC averages over thresholds nobody would use.

**Caution:** at FPIR 1% with only 100 no-match queries, the threshold depends on a single query, which is unstable. Use several hundred no-match queries per condition (or pool across splits), and always report 5% alongside 1%.

**Link to the deployed threshold:** the risk-controlled threshold lands at its own (FPIR, FNIR) operating point. Plot it next to the FNIR@FPIR curve to see how close it gets to the best possible. Example: deployed FPIR 4% with FNIR 30%, vs the best possible 22% at FPIR 4%.

---

## 17. AUROC

**Meaning.** Pick one random **match** query and one random **no-match** query. AUROC is the probability that the match query gets the **higher** refusal score. It is the same as the area under the ROC curve: sweep every threshold and plot the share of match queries answered against the share of no-match queries answered.

| AUROC | Meaning |
|---|---|
| 1.0 | Perfect separation |
| 0.9 | Very good |
| 0.7 | Moderate |
| 0.5 | Coin flip (useless for refusal) |

**Small example.** Match 0.9, 0.8, 0.6; no-match 0.7, 0.5, 0.4. Of the 9 match–no-match pairs, the match query wins 8, so **AUROC = 8/9 = 0.89**. A tie counts as half a win.

### How r₁, r₂ and r₃ feed AUROC
The scores don't change the search. They are three ways of reading the **same** top-5 list into one confidence number per query, and **AUROC is computed separately for each score**. Only the archive cases' diagnoses are used to compute the scores; the query's own label is used only to evaluate.

| Query | Type | Top-5 retrieved (similarity, archive diagnosis) |
|---|---|---|
| M1 | match (ductal) | 0.88 ductal · 0.86 ductal · 0.85 ductal · 0.80 lobular · 0.79 ductal |
| M2 | match (lobular) | 0.81 lobular · 0.79 lobular · 0.74 ductal · 0.73 lobular · 0.70 lobular |
| N1 | no-match (mucinous) | 0.84 ductal · 0.83 lobular · 0.82 ductal · 0.81 tubular · 0.80 lobular |
| N2 | no-match | 0.76 lobular · 0.75 ductal · 0.74 lobular · 0.72 ductal · 0.70 tubular |

| Query | r₁ top-1 | r₂ top-1 − best other diagnosis | r₃ majority share |
|---|---|---|---|
| M1 | 0.88 | 0.08 | 0.8 |
| M2 | 0.81 | 0.07 | 0.8 |
| N1 | **0.84** (looks close!) | 0.01 | 0.4 |
| N2 | 0.76 | 0.01 | 0.4 |

| Pair | r₁ | r₂ | r₃ |
|---|---|---|---|
| M1 vs N1 | ✓ | ✓ | ✓ |
| M1 vs N2 | ✓ | ✓ | ✓ |
| M2 vs N1 | ✗ (0.81 < 0.84) | ✓ | ✓ |
| M2 vs N2 | ✓ | ✓ | ✓ |
| **AUROC** | **0.75** | **1.0** | **1.0** |

r₁ is fooled by a no-match query whose nearest case happens to be close. r₂ (the winner is barely ahead of another diagnosis) and r₃ (the neighbours disagree) expose it. The numbers are illustrative; real differences will be smaller, and Stage 1 measures them.

### How AUROC changes
AUROC depends only on the **order** of match vs no-match scores.

| Case | What happens | AUROC | What it breaks |
|---|---|---|---|
| **Uniform shift:** Hospital B lowers all scores by 0.2 (match 0.7/0.6/0.4; no-match 0.5/0.3/0.2) | Order unchanged | **Same (0.89)** | The **threshold** (set at A): many false refusals, coverage collapses. Visible in risk/coverage, **not** AUROC |
| **Squeeze:** the site fingerprint dominates and all scores bunch together (match 0.62/0.58/0.50; no-match 0.60/0.55/0.48) | Order mixed | **Drops (6/9 = 0.67)** | The score's ability to separate |
| **Embedding repair** (e.g. ComBat) | Biology dominates the neighbours again | **Rises** (e.g. 0.86) | Recovery is measured as "gap closed" |

**Which repairs can change AUROC** (at a single test hospital):

| Repair | Acts on | Changes AUROC? |
|---|---|---|
| Per-site centring, ComBat | Embeddings | **Yes** |
| Reinhard | Pixels → embeddings | **Yes** |
| Z-norm | Scores (rescaled uniformly per site) | **No.** It fixes the threshold, not the order (it can change a *pooled* AUROC across several hospitals) |
| Local recalibration | Threshold only | **No** |

So Z-norm and recalibration are judged by **risk vs α, coverage and false-refusal rate**, not by AUROC. *(To add to proposal Section 8.7.)*

### When AUROC is used

| Stage | Use | Importance |
|---|---|---|
| 1 Same-site (RQ1) | Rank r₁ vs r₂ vs r₃ (and baselines) per encoder and difficulty level | **Main metric** for comparing scores |
| 2 Cross-site (RQ2) | **ΔAUROC** = same-site − cross-site (e.g. 0.89 − 0.78 = 0.11); degradation is real if its 95% CI excludes 0 | One of two main results; always paired with risk vs α and coverage |
| 3 Repairs (RQ3) | Gap closed = (repaired − cross-site) ÷ (same-site − cross-site); e.g. (0.86 − 0.78) / (0.89 − 0.78) = 73% ≥ 50% ✓ | Main metric for **embedding** repairs only |

Always over 10 splits, with 95% bootstrap CIs and paired Wilcoxon tests.

**What AUROC misses**
- It averages over all thresholds, including unrealistic ones. That's why FNIR@FPIR 1% / 5% is added.
- It says nothing about the deployed threshold. That's why test risk vs α and coverage are added.
- It is independent of the share of no-match queries. That's good for comparing scores, but the share should still be reported.

---

*See also:* `docs/methodology.md` (full method and references) · `literature-review/summaries_REPAIR_methods_beginner.md` · `literature-review/summaries_MAP_gap_papers_beginner.md`
