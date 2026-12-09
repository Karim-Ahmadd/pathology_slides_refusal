# Methodology — Knowing When There Is No Match

**Project:** *Knowing When There Is No Match: Archive-Aware Refusal and Cross-Site Robustness in Pathology Case Retrieval*
**Main question:** Can a pathology case-search system tell when its archive has **no** case of the query's diagnosis, and does that ability survive when the query comes from a hospital or scanner the archive has **never seen**?

> This file is the single source of truth for the experiments. Code must follow it. If something here is unclear or seems wrong, stop and ask instead of improvising.

**Version history**
- v2.16 (Nov 2026): **M5 design fixed (§17) before any M5 slide, feature or result is downloaded or seen**: independent TCGA patients (not in PathoROB-TCGA), a Yottixel mosaic track with all four tile encoders and their layers (from raw slides, on a rented GPU), and a TITAN track (TITAN run on pre-extracted CONCHv1.5 features, checked against the official TITAN embeddings). Confirmatory family as in v2.15; TITAN layer consensus is a pre-specified extension.
- v2.17 (Dec 2026): **§17 amendment before any M5 data were downloaded** (after the Phase 1 selection, metadata only): (1) Track T slides missing from the pinned TRIDENT release are extracted with TRIDENT CONCHv1.5 by us, after an equivalence check against the release; (2) hospitals reached through a network intermediary ("Washington University – X", "BLN – X") keep the tissue-source hospital X, but such hospitals are never placed in Group B; (3) the rental rule requires on-demand (non-interruptible) machines.
- v2.18 (Dec 2026): **§17 Track T validity check split in two, after the Phase 2 smoke test and before the full extraction** (no retrieval result computed): the official `TCGA_TITAN_features.pkl` was found to differ from the public CONCHv1.5 release in its input patches (smoke test: 0.932–0.997), so the ≥ 0.99 criterion now applies to a code check on identical input; agreement with the official embeddings is reported descriptively.
- v2.19 (Dec 2026): **§17 split rules adapted to the M5 cohort, before any M5 split, score or result exists** (features only; `results/m5/analysis/split_feasibility.csv`): with 94 mostly small hospitals and 60 patients per diagnosis, the PathoROB split rules admit no far or near split. (1) Seen-site rule redefined per split; (2) Group B share chosen by a fixed fallback order on feasibility alone. See the §17 "Amendment (v2.19)" block.
- v2.20 (Dec 2026): after the M5 report, **before any TITAN layer score was computed**: TITAN layer-consensus extension fixed by analogy with the vault's ViT layers (blocks 1, 2, 3 of L = 6, Python rounding; each block through the final norm, then concat(CLS, mean of tissue tokens)); M5 left-out sensitivity uses the study's existing diagnosis-standardised ΔAUROC and prevalence-standardised risk; guard overrides need the PI's OK. No M5 result changes.
- v2.21 (Dec 2026, M6e): **deviations register** `docs/deviations.md` lists every gap between this file and what was done or reported. **Late additions (M6e), planned in §12/§13 but not computed before; computed after all other results were known:** selective macro-F1 at 80% coverage, the breakdown by diagnosis and rarity, and the operating-point FNIR at the frozen threshold (FPIR there was already reported). No existing result changes; nothing else in this file changes.
- v2.15 (Nov 2026): after the vault (V1, `reports/V1_vault.md`); no result changed. Reporting decisions: **(1)** the paper recommends **ctrl_r1r3 as the free default** single-encoder score (passes the primary rule in 7/12 cells, certified seed-cells 32 → 94) and **c_r1r3_lcs as the stronger option** at extra storage cost (9/12 cells, 126), stating that its extra gain over ctrl_r1r3 is significant at seen sites but not at unseen sites (secondary (a), 0/12); **(2)** CMC is presented as a remedy for weak encoders only (secondary (c): better than c_r1r3_lcs only for ResNet-50); **(3)** M5's confirmatory family becomes TC (M7 D3), ctrl_r1r3 and c_r1r3_lcs, each vs the encoder's primary score, Holm over the three, wherever the slide track allows them. The one amendment of the vault pre-registration before the draw (`a7d2881`, code_commit pointer only) is disclosed.
- v2.14 (Nov 2026): after exploration round X2 (`explore/X2_summary.md`; 45 attempts / 50 scores in total), **before any vault split exists. Final promoted set, exploration closed for this study:** single-encoder candidates **ctrl_r1r3** and **c_r1r3_lcs** (layer consensus with r₁ and r₃, frozen as in `explore/PROMOTION_LCS.md`), compared with the primary score with Holm over these two; secondary, pre-specified: c_r1r3_lcs vs ctrl_r1r3, and CMC (multi-model) vs the primary score and vs the better single-encoder candidate. Not promoted: c_r1r3_tsc (between the two, adds a Holm penalty), single-encoder judges, ITC (CONCH v1 not better than ctrl_r1r3 for the foundation models).
- v2.13 (Nov 2026): before any vault split exists. **Single-encoder methods come first:** a method that needs four encoders per query cannot be used by a study or hospital running one model. §15c therefore makes the **single-encoder** candidate primary (ctrl_r1r3, or a single-encoder winner of round X2) and CMC a **secondary, multi-model** analysis. Round X2 adds single-encoder consensus ideas before the vault is opened; after X2 the PI decides the final promoted set (the vault is still opened once).
- v2.12 (Nov 2026): after exploration round X1 (`explore/X1_summary.md`; 25 attempts / 30 scores on sandbox seeds 300–309), **before any vault split exists**. **Promoted to a post-study evaluation (§15c):** cross-model consensus **CMC** (frozen as in `explore/PROMOTION_CMC.md`) and the free control **r₁+r₃ rank average** (`ctrl_r1r3`), which also serves as CMC's baseline. Not promoted: LRJ (same evidence through a fitted model; at most one cross-model score), SST (no gain over its no-perturbation control). ITC gets one more sandbox test with CONCH v1 (round X2) before the vault is opened; the vault is opened **once** for everything promoted.
- v2.11 (Nov 2026): records the M7 decisions **taken before the pre-registration commit `6b1a0d2`** (they are in `configs/m7_scores.yaml`): **C1** at unseen sites a seed counts for the certified part only if its threshold is certified *and* answers ≥ 1 Group B patient with risk ≤ α (seen sites: certified); **C3** in r₄ each archive site, including each tissue broker, contributes at most one patient; **C4** the guarantee check is reported per candidate and pooled over candidates. After the M7 evaluation (no change to any M7 result): **D1** the paper states the M7 outcome as 1 of 36 cells, with no correction across cells; **D2** the ResNet-50 α = 20% contrast goes to the supplement only; **D3** M5 tests **tile consensus vs each encoder's primary score** as its pre-specified confirmatory M7 hypothesis, with r₄ and CN reported descriptively.
- v2.10 (Nov 2026): after M3 addendum 2 and the M7 literature check (`docs/m7_literature_check.md`), **before any M7 code**. B1: H6 wording accepted (primary result in the main text; the pooled-variant Holm p = 0.048 in the supplement as borderline). B2: the pooled variant is kept for all scores, with Mahalanobis-gate rows marked as not comparable across archives. **M7 candidates fixed (§15b):** tile consensus, r₄ site-diverse agreement, and class-normalised closeness (as a known Trust-Score/LocalScore-style baseline); the two-gate rule is dropped (known; aimed at no-match errors, not wrong votes).
- v2.9 (Nov 2026): after the M3 addendum. Choices confirmed: per-run failure = lower end of the two-sided CP 95% interval above α; the pooled guarantee check is decided with the patient-cluster bootstrap CI (CP reported as nominal); Holm families = 6 encoder pairs per level × metric. **Cluster-bootstrap sensitivity (post hoc):** because a seed drops out of a replicate when all its Group B hospitals draw 0, a second version computes, per replicate, the AUROC on the pooled unseen (and seen) queries of all seeds with the shared hospital weights, so no replicate loses a seed. Reported next to the committed cluster CIs for RQ2, RQ3 and H6; if any conclusion differs between the two, both are stated.
- v2.8 (Nov 2026): after M3 review, before M7. **H6 analysis** fixed as paired between-encoder ΔAUROC differences under the hospital-cluster bootstrap (shared replicates), Holm-corrected over the six encoder pairs per level × primary score; reported as post hoc because the descriptive ρ summaries were already seen. **Guarantee check at small answered sets:** "test risk > α" on a handful of answered test patients is mostly test-sample noise, so the RQ1 rule part adds (post hoc) a pooled check — total errors / total answered over all certified runs per encoder and α, with a Clopper–Pearson CI — and a per-run version that counts a failure only when the test risk's CP lower bound exceeds α. **Wording:** cross-site degradation for the foundation models is reported as "not established under the hospital-cluster bootstrap (point estimates mostly positive)"; patient-bootstrap results are evidence within this hospital pool only. Virchow2 r₁ (primary-score margin 0.004 AURC) is a supplement sensitivity; single "not computable" cells (e.g. Virchow2 very-near Z-norm) are not highlighted.
- v2.7 (Nov 2026): before any Reinhard result for ResNet-50, Virchow2 or UNI2-h. **Reinhard is applied to all four encoders** (was CONCHv1.5 only). The one-encoder limit was a compute precaution from when extraction was expected to need a rented GPU; on the laptop the re-encoding costs about 3 min (ResNet-50) and about 50 min each (Virchow2, UNI2-h). Scientific reason: CONCHv1.5 is the most scanner-stable encoder (Thiringer 2026), so a neutral Reinhard effect there does not imply the same for less stable encoders such as UNI2-h. UNI2-h access is approved and it stays the UNI version (§3).
- v2.6 (Nov 2026): after M4b review, **before any UNI2-h / Virchow2 result and before M7**. For every cross-site claim not yet computed (new encoders, H6, M7, M5), the **hospital-cluster bootstrap** (resample Group B hospitals, then patients) is the primary CI; the M4a/M4b decisions keep their pre-registered patient bootstrap, with the cluster version reported next to them. RQ3 verdict categories kept as implemented; an uncertified τ̂_B is described as "refuses everything at that hospital". Added a clearly labelled **oracle** analysis: diagnosis-balanced centring (μ_B as the mean of per-diagnosis means, using Group B labels), only to test whether per-site centring fails because it removes case mix. Reinhard per-seed target and the Z-norm reference accepted with their caveats. UNI2-h and Virchow2 go through Stages 1–3 with the frozen v2.5 rules and their own primary score (§5).
- v2.5 (Nov 2026): after M4a review, **before any Stage 3 result was seen**. Pre-registered RQ1/RQ2 rules are kept unchanged as the primary decisions; added, clearly labelled as post hoc: a pooled binomial check of the RQ1 rule part, the RQ2 rule with Wilcoxon also required, a hospital-cluster bootstrap, a leave-one-hospital-out check (Barretos), prevalence-standardised risk–coverage curves and a diagnosis-standardised ΔAUROC. H6 is judged only after M3 (four encoders). The TCGA 4×4 check is supportive only. Stage 3 protocol made concrete (§9).
- v2.4 (Nov 2026): after M2b review, **before any Stage 2 result was seen**. RQ1 decision rule split into a signal part (Level 1, r₂/r₃ vs r₁) and a rule part (Level 2, risk-controlled vs hand-set: share of seeds with test risk > α). Stage 2 carries all three main scores; Stage 3 uses one primary score per encoder chosen by a fixed criterion (lowest mean patient-level AURC over the three levels among r₁/r₂/r₃: CONCHv1.5 → r₁, ResNet-50 → r₃). r₂-plain and r₃-rank move to the supplement. Group B is redrawn for the whole seed when no held-out set reaches 60 Group B no-match patients. §3a rationale corrected (r₂-plain stays below chance at patient level: a density effect, not near-duplicate tiles). α = 5% stays in the tables, reported as "not certifiable" where nothing passes. Test-set answered counts are stored. M7 protocol for a new refusal score added (§15b).
- v2.3 (Nov 2026): after M2 review, **before any Stage 2 result was seen**. Main query unit changed from a single tile to a **patient (its 30-tile PathoROB sample used as a mosaic)**, because single-tile retrieval was too weak to certify any risk level (M2: CONCHv1.5 r₁ AUROC 0.73, 28% wrong top-5 votes, no-refusal risk 60%); single-tile results are kept and reported as a secondary finding. §6 scan start lowered to ≥ 10% calibration coverage (30% and plain n_min as sensitivity checks). §7 difficulty levels redefined by histological type (Kahya-style near). §8 minimum of 60 Group B no-match patients per split. Slide-diverse r₂/r₃ come for free at patient level. TCGA 4×4 check keeps PathoROB's published design. All data figures and tables are generated by scripts in `figures/` from committed result files (CLAUDE.md).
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
| **Patient (main, v2.3)** | PathoROB-TCGA | one patient = its 30 PathoROB tiles used as a mosaic | CONCHv1.5, Virchow2, UNI2-h, ResNet-50 |
| **Tile (secondary)** | PathoROB-TCGA | one tile | same encoders; reported as the single-patch baseline (M2 result) |
| **Slide** | TCGA | one slide | TITAN · mosaic + CONCHv1.5 · mosaic + Virchow2 · mosaic + UNI2-h · mosaic + ResNet-50 |

**Patient-level mosaic retrieval on PathoROB-TCGA (v2.3).** Query = all tiles of a query patient; archive case = all tiles of an archive patient. Patient-to-patient similarity = for each query tile, its best cosine to any tile of the archive patient; then the **median** over query tiles (§3b, exact computation, no approximation). Top-5 archive **patients** → vote and r₁/r₂/r₃ as in §5. The 30 tiles are PathoROB's random sample per slide, not a clustered Yottixel mosaic; this is stated in the paper. Why: a pathologist searches with a region or slide, not one 128-µm patch; single tiles often show stroma or normal tissue labelled with the slide's diagnosis. It also makes each query one independent patient (calibration independence, §6) and the top-5 are always five different patients. (v2.4 correction: v2.3 said this would fix r₂-plain; it did not — r₂-plain stays below chance at patient level, most likely a density effect: a match query sits among many patients of its own diagnosis, so the plain gap S₁ − S₂ is small. r₂, the gap to the best *different* diagnosis, is not affected the same way.)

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
- **Scores carried forward (v2.4):** Stage 2 reports all three main scores (r₁, r₂, r₃), since whether relative scores survive a site shift better is itself a question. Stage 3 uses **one primary score per encoder**, fixed before Stage 2 by this rule: the main score with the lowest mean patient-level AURC over far / near / very-near in Stage 1 (M2b: CONCHv1.5 → **r₁**, 0.306 vs r₃ 0.321, r₂ 0.364; ResNet-50 → **r₃**, 0.514 vs r₂ 0.517, r₁ 0.655). Encoders added later (UNI2-h, Virchow2) get their primary score by the same rule from their own Stage 1. The other scores appear in the supplement for Stage 3.
- **Main vs supplementary variants:** r₂-plain and r₃-rank are reported in the supplement only.

## 6. Thresholds: two rules per score → 6 variants

| Rule | How | Gives |
|---|---|---|
| **Hand-set** | Same grid, same n_min start, same strict → loose scan with stop at the first failure — but uses the **observed** calibration risk e/n ≤ α instead of the bound | No promise |
| **Risk-controlled** | Loosest τ whose **Clopper–Pearson upper bound** U(τ) ≤ α | With prob. ≥ 1 − δ, risk among answered ≤ α — **if** future queries resemble the calibration queries |

**Risk-controlled selection** *(fixed-sequence testing as in Learn-then-Test, Angelopoulos et al.; Clopper–Pearson bounds as in SGR, Geifman & El-Yaniv 2017; used for retrieval by Jürgens 2026; Cai 2023)*:
1. Choose α ∈ {5%, 10%, 20%}, δ = 0.05.
2. **Fix the threshold grid without calibration labels:** τ₁ (strictest) … τ_m (loosest) = 100 quantiles of the archive's leave-one-patient-out scores, plus **−∞** as the loosest point (answer everything), because no-match queries can score below every archive score. The order is fixed before any calibration error is looked at.
3. Score every labelled calibration query. For each τ_j: n_j = answered, e_j = errors.
4. **Pre-registered start of the scan (v2.3):** start at the first τ_j whose calibration coverage is **≥ 10%** (counted from scores only, no labels) and with n_j ≥ n_min. This avoids a scan that dies on one early error among the strictest few dozen answers (M0 Q5 simulation: at 3% wrong votes, α = 10%, coverage 0.15 → 0.52 with the guarantee intact). v2.2 used 30%; on real tile-level data the certifiable region lay at 3–26% coverage, so 30% certified nothing. 10% is the smallest coverage still useful in practice. Sensitivity checks: 30% start, plain n_min start, SGR. For small sets (local recalibration, 30–50 cases) the n_min condition dominates. Here n_min = ⌈ln δ / ln(1 − α)⌉ is the smallest n at which 0 errors can pass (α = 5% → 59; 10% → 29; 20% → 14). Below n_min no threshold could ever pass, so testing there only stops the scan early.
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
- **One tile per patient (v2.2).** Tiles from the same slide are strongly correlated (30 tiles per slide), but the Clopper–Pearson bound assumes independent queries. The calibration set therefore uses **one query per calibration patient**: in the main patient-level track (v2.3) that is the patient itself; in the secondary tile track, one randomly chosen tile (fixed seed). CIs always come from a **patient-level** bootstrap.

## 7. No-match queries (leave-diagnosis-out)

- In each split, some diagnoses are **removed from the archive**; their cases become no-match queries.
- Difficulty *(Kahya 2026)*, defined in v2.3 by organ **and** histological type (committed config, e.g. adenocarcinoma: LUAD, COAD, READ, STAD, PAAD, PRAD; squamous: LUSC, HNSC, CESC; ambiguous types such as ESCA get no group):
  - **far:** the held-out diagnosis's organ is absent from the archive **and** no archive diagnosis shares its histological type (e.g. THCA, SKCM, the gliomas, LIHC);
  - **near:** organ absent, but a diagnosis of the **same histological type from another organ** stays in the archive (e.g. PAAD held out while COAD/STAD/LUAD stay), as in Kahya's near level;
  - **very-near:** a **sibling subtype in the same organ** stays (LUAD/LUSC, kidney RCC subtypes, gliomas, colon/rectum).
- (v2.2 defined near as "other diagnosis from an organ present"; that set is empty in PathoROB-TCGA.)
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
- **Minimum Group B no-match queries (v2.3):** each split must have ≥ 60 Group B no-match patients (deterministic redraw of the held-out set, attempt recorded; if no held-out set reaches 60, Group B is redrawn **for the whole seed** so all levels of a seed keep sharing Group B), so cross-site FNIR@FPIR 5% is stable. FNIR@FPIR 1% is reported only pooled across seeds.
- **Confound-free check:** repeat RQ2 on PathoROB's balanced TCGA 4×4 design (diagnoses × centres fully crossed), where centre and diagnosis are independent by construction. It is used as published: its two broker centres stay in its unseen group, as an exception to the broker rule; a sensitivity check uses Greater Poland Cancer Center + Johns Hopkins only.

## 9. Repairs (RQ3): one per pipeline level, switched on one at a time

The **archive (Group A) is the reference** for the first four; the archive itself is never changed (no index rebuild).

| Level | Repair | Formula / action | Needs B labels | Can change AUROC | Source |
|---|---|---|---|---|---|
| Image (all encoders, v2.7) | **Reinhard** | per lαβ channel: x̃ = (x − μ_B) × σ_A/σ_B + μ_A (stats over many tissue tiles, background masked), then re-extract features | No | Yes | *Reinhard 2001; Kömen 2026 (+19%)* |
| Embedding | **Centring** | x̃ = x − μ_B + μ_A | No | Yes | special case of ComBat |
| Embedding | **ComBat (reference batch = archive)** | x = α + γ_site + δ_site·ε; empirical-Bayes estimates of B's shift/scale; x* = (x − γ*_B)/δ*_B mapped onto the archive's mean/sd per dimension | No | Yes | *Johnson 2007; Fortin 2018; Kömen 2026 (+28%)* |
| Score | **Z-norm** | S̃ = (S − m_B)/σ_B × σ_A + m_A (top-1 score stats from unlabelled queries) | No | **No** (monotonic per site) | *Auckenthaler 2000; Thiringer 2026* |
| Threshold | **Local recalibration** | Re-run Section 6 selection on 30–50 labelled B cases → B gets **its own** threshold τ̂_B | **Yes** | **No** | *Geifman 2017; Cai 2023; Jürgens 2026; Gisserot-Boukhlef 2024* |

**Stage 3 protocol (v2.5).**
- **Where repairs act:** only on Group B (unseen-site) queries; the archive, Group A calibration and the frozen Stage 1 thresholds are untouched (except local recalibration, which adds τ̂_B).
- **Statistics per Group B hospital,** from that hospital's **unlabelled** query tiles in the split (no labels used). Embedding repairs act on every tile embedding; patient similarities are then recomputed (§3a).
- **Reinhard:** all four encoders (v2.7; CONCHv1.5 was run first in M4b). Target = lαβ statistics of the split's archive tiles (tissue pixels only; per-seed common-archive target as accepted in v2.6); source = each Group B hospital's tiles; the same normalised Group B tiles are re-encoded by each encoder.
- **Z-norm:** applied to each encoder's primary score (§5): m_B, σ_B from the hospital's unlabelled query scores; m_A, σ_A from the Group A calibration queries' scores (labels not used).
- **Local recalibration:** per Group B hospital with ≥ 60 patients in the split: 30 randomly chosen labelled patients recalibrate τ̂_B with the §6 rule (same grid, start rule and δ); the hospital's remaining patients are its test queries. Hospitals with fewer patients are reported as "not eligible". Sensitivity: 50 cases (hospitals with ≥ 100 patients) and one pooled τ̂_B for all of Group B. α = 10% and 20% only (5% is not certifiable with 30–50 cases).
- **Optional combined run:** best label-free repair + local recalibration (only if a label-free repair works).
- **Oracle check (v2.6, supplement only, not a repair):** diagnosis-balanced centring, μ_B = mean of the hospital's per-diagnosis mean embeddings (uses Group B labels). If it keeps closed-set accuracy where plain centring loses it, case mix explains the failure of per-site embedding repairs.
- **Metrics:** all Stage 2 metrics for each repair vs no repair, on the same Group B queries (recalibration: on the held-back patients only, compared with no repair on the same patients). Gap closed (§12) on AUROC for embedding repairs and on prevalence-standardised risk and coverage at the frozen threshold for every repair; computed only where Stage 2 declared degradation. Closed-set top-5 accuracy and true-label macro-F1 vs no repair (RQ3 allows ≤ 2 points loss).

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
- RQ1 (v2.4, two parts, per encoder and level):
  - **Signal:** r₂ or r₃ beats r₁ on at least one Level-1 metric (AUROC, FNIR@FPIR 5%, AURC) and is worse on none (Wilcoxon p < 0.05 and bootstrap CI excluding 0).
  - **Rule:** the risk-controlled rule keeps test risk ≤ α in at least 1 − δ of certified seeds, and does so more often than the hand-set rule (share of seeds with test risk > α, per score and α). Coverage at α = 10% and 20% is reported with it.
- α = 5% stays in every table; where nothing passes it is reported as "not certifiable".
- **Post hoc additions (v2.5, after M4a; the rules above remain the primary decisions):**
  - RQ1 rule part, pooled: per encoder and α, certified (seed, level, score) runs are pooled; the share with test risk > α is reported with a Clopper–Pearson CI for the risk-controlled and hand-set rules, compared with a Fisher exact test. Per-cell "zero failures in ≤ 10 seeds" is stricter than the guarantee itself.
  - RQ2 sensitivity: degradation also requiring Wilcoxon p < 0.05; a hospital-cluster bootstrap (resample Group B hospitals, then patients); leave-one-Group-B-hospital-out (notably Barretos Cancer Hospital); a diagnosis-standardised ΔAUROC (unseen queries reweighted to the seen-site diagnosis mix).
  - The RQ2 risk part refers to the risk-controlled rule at any α with ≥ 3 certified seeds; cells with fewer are flagged "few seeds" and not counted. Raw unseen risk is reported next to the risk standardised to the seen-site no-match share (Group B has a lower no-match share by construction).
  - Risk–coverage figures for Stage 2 and 3 are shown prevalence-standardised in the main text and raw in the supplement.
  - H6 is decided only when all four encoders have Stage 2 results (after M3), comparing ΔAUROC and the drop in (AUROC − 0.5).
  - The TCGA 4×4 check is supportive only (fixed 80-patient Group B; its Wilcoxon p-values are not interpreted).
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

### 15b. M7 protocol: a new refusal score aimed at low certified risk (v2.4, fixed before Stage 2)

**Goal.** Find a training-free score (never using the query's label) that catches **wrong top-5 votes among confident matches**, not only no-match queries, so that α = 5–10% can be certified at useful coverage.

**When.** After the pre-registered study is complete at the tile-encoder level (M4a Stage 2, M3 extraction, M4b Stage 3) and **before** the TCGA slide track (M5), so M5 serves as an untouched confirmation dataset. The main results (r₁/r₂/r₃, Stages 1–3) are never changed by M7.

**Candidates (fixed in v2.10 after the literature check; definitions are final, no tunable parameters):**

| Candidate | Exact definition (patient-level query Q, top-5 archive patients, voted diagnosis d̂) | Novelty (`docs/m7_literature_check.md`) |
|---|---|---|
| **Tile consensus (TC)** | Share of Q's tiles whose single nearest archive tile (cosine, over the whole archive) carries diagnosis d̂ | Partly new; closest: Roesel 2026 (Chamfer similarity, no refusal or guarantee) |
| **r₄ site-diverse agreement** | Rank archive patients by patient similarity; keep only the best-ranked patient of each archive hospital; take the top 5 such patients (5 distinct hospitals); r₄ = share of them with diagnosis d̂ (d̂ itself is unchanged, from the ordinary top-5) | Not found as a per-query score; closest: de Jong 2025 (encoder-level index) |
| **Class-normalised closeness (CN)** | Percentile of Q's S₁ among the archive leave-one-patient-out S₁ values of archive patients whose diagnosis is d̂ | Known (Trust Score, Jiang 2018; LocalScore, Su 2026); included as the established baseline |

Dropped: the two-gate rule (known from selective classification with OOD detection; targets no-match queries, while the remaining errors are confident wrong votes).
Each candidate gets its own label-free grid (archive LOPO quantiles of that score + −∞) and the §6 rules, exactly like r₁–r₃.

**Protocol.**
1. **Literature check** of the candidates before any code is written (novelty claim depends on it).
2. **Development** only on new splits from the same v2.3 generator with **seeds 100–109** (never the M2b/M4 seeds). The v2.10 definitions have no tunable parameters; development only checks the implementation (unit tests, score distributions, runtime) and may drop a candidate that is broken, never change its definition.
3. **Freeze:** the chosen candidates and every constant go into `configs/m7_scores.yaml` in a dedicated "pre-registration" commit before evaluation.
4. **Evaluation, once:** on **fresh seeds 200–209** (seen- and unseen-site queries, all encoders), with the same §6 rules, α ∈ {5%, 10%, 20%} and metrics; compared with each encoder's primary score (§5 v2.4). Then on the M5 TCGA slide track as independent confirmation.
5. **Decision rule:** a new score is better if it has lower AURC **and** more certified seeds at α = 10% than the primary score (Wilcoxon p < 0.05 and bootstrap CI excluding 0; patient bootstrap at seen sites, hospital-cluster bootstrap at unseen sites, v2.6), at seen-site **and** unseen-site queries, per encoder and level. Holm correction over the 3 candidates within each encoder × level × site.
6. **Reporting:** a clearly labelled exploratory section, whatever the outcome; development results go to the supplement.

### 15c. Post-study additions promoted from the exploration track (v2.12)

These are **not** part of the pre-registered study. They were chosen after 30 tries on sandbox data (`docs/exploration.md`, `explore/LOG.md`), so they are reported as a clearly labelled post-study addition, with the number of tries disclosed.

**Candidates (definitions frozen; no free parameters). Primary = single-encoder (usable with any one encoder); secondary = multi-model (v2.13):**
- **CMC, cross-model consensus** (secondary, multi-model). Exactly as in `explore/PROMOTION_CMC.md`:
  - the vote d̂ is the base encoder's study vote;
  - A(Q) = mean over the four encoders of the share of each encoder's own top-5 archive patients with diagnosis d̂;
  - CMC = ½[F_A(A) + F_P(primary score)], with F = the empirical CDF over the split's archive leave-one-patient-out values.
- **ctrl_r1r3** (primary, single encoder). ½[F(r₁) + F(r₃)] with the same archive-LOPO empirical CDFs; no extra cost. It may be replaced or joined by a single-encoder winner of round X2 if the PI promotes one before the vault.
- Both use the §6 rules: grid from archive LOPO values + −∞, 10% start, δ = 0.05; thresholds frozen from Group A calibration for seen and unseen sites.
- **c_r1r3_lcs** (primary, single encoder; v2.14). Exactly as in `explore/PROMOTION_LCS.md`: three intermediate-layer embeddings of the same encoder (fixed blocks/layers), per-layer patient retrieval, lcs_soft = mean of the three layers' top-5 shares of d̂ and r₃; score = ⅓[F(r₁) + F(r₃) + F(lcs_soft)].
- Final set (v2.14): ctrl_r1r3 and c_r1r3_lcs (primary, single encoder); CMC (secondary, multi-model). ITC, c_r1r3_tsc and the learned judges are not promoted.

**Vault evaluation, once:** fresh seeds **400–409**, all three levels, seen and unseen sites, all four encoders. The decision rule is the same as §15b step 5 with C1:
- lower AURC (Wilcoxon and bootstrap, both Holm-adjusted p < 0.05; patient bootstrap at seen sites, hospital-cluster bootstrap at unseen sites);
- and strictly more counted certified seeds at α = 10%;
- at seen and unseen sites.

Primary comparison: ctrl_r1r3 and c_r1r3_lcs each vs the encoder's primary score, with Holm over these two per encoder × level × site. Secondary, pre-specified (same rule, reported separately): (a) c_r1r3_lcs vs ctrl_r1r3 (does layer consensus add beyond r₁+r₃?); (b) CMC vs the primary score; (c) CMC vs c_r1r3_lcs (does consensus across encoders add beyond what one encoder can do?). The pooled guarantee check (v2.8, C4) is applied per candidate.

**Limits stated in the paper:** the vault reuses PathoROB-TCGA patients in new splits; CMC needs all four encoders per query (≈ 4× extraction); M5 is the independent test.

## 16. Future work / limitations

- Learned or density-based scores (distance profiles: *Wang 2026*, ≈ +0.01 AUROC, no guarantee; class-conditional Mahalanobis).
- Queries with **unknown source hospital**: infer the site from the embedding; unrecognised site → stricter default threshold; only Reinhard works per single slide.
- **Generative stain normalisation** (GAN/diffusion): risk of hallucinated tissue features → false matches; verify on same-slide multi-scanner data.

---

## 17. M5: TCGA whole-slide track (pre-registered in v2.16, before any M5 data are downloaded)

**Purpose.** An independent test on new patients and whole slides of the main findings (RQ1, RQ2) and of the confirmatory scores (v2.15).

**Patients and slides.**
- TCGA FFPE diagnostic slides ("DX") from the 21 PathoROB-TCGA diagnoses.
- **Only patients not in PathoROB-TCGA** (asserted on the TCGA barcode).
- One DX slide per patient (the first by file name).
- Up to 60 patients per diagnosis, drawn by `scripts/m5_select.py` (seed 5000), stratified by tissue-source site; target about 1,000 patients.
- The selection uses only GDC metadata (project, barcode, file IDs), never features or results. The selected list and its GDC file IDs are committed **before** any slide or feature is downloaded.

**Hospitals.**
- Canonical sites from the TCGA tissue-source-site (TSS) code, through a pinned public TSS table.
- The same alias merge and broker rule as §2/§8.
- Group B rule as §8 (≥ 10 Group A patients per Group B diagnosis; ≥ 60 Group B no-match patients per split, whole-seed redraw).
- Difficulty levels as §7 v2.3.
- Seeds **500–509**; roles and shares as M2b (archive / calibration / seen-site test 60 / 20 / 20; calibration one query per patient).

**Track M (Yottixel mosaics, four tile encoders).**
- **Tiling:** raw slides from the GDC (`gdc-client`, file IDs pinned); tissue mask (Otsu on a low-magnification thumbnail); 256 × 256 px tiles at 20× (≈ 0.5 µm/px, matching PathoROB).
- **Mosaic (Yottixel-style, Kalra 2020):**
  - nine colour clusters (k-means on tile colour histograms);
  - within each cluster, spatial k-means selecting 5% of its tiles (at least 1);
  - capped at 50 tiles per slide;
  - fixed seed.
- **Features:** each mosaic tile is encoded by CONCHv1.5, UNI2-h, Virchow2 and ResNet-50 with the study configs, plus the three intermediate layers fixed in the vault (`configs/vault_scores.yaml`).
- Raw slides are deleted after encoding (only features are kept).
- **Search:** patient similarity, scores and rules exactly as §3a/§5/§6 (median of best tile matches).

**Track T (TITAN).**
- **Features:** CONCHv1.5 tile features for the selected slides from the public TRIDENT extraction (`sofieneb/conch_v15_features`, revision pinned; 512 px at 20×).
- **TITAN:** run from `MahmoodLab/TITAN` (revision pinned), recording the final slide embedding and the outputs of the transformer blocks at about ⅓, ½ and ¾ of its depth (block indices round(L/3) − 1, round(L/2) − 1, round(3L/4) − 1 for L blocks), each passed through the final norm, fixed here.
- **Validity check (v2.18).**
  - *Code check (pass/fail):* our TITAN code, run on the **same patch features** that produced an official embedding, must reproduce it (cosine ≥ 0.99). Input: official patch features released by the TITAN authors for at least one TCGA slide in `TCGA_TITAN_features.pkl` (e.g. the model card's demo features). If no such official input exists, stop and report.
  - *Agreement (descriptive, not pass/fail):* cosine of our final embeddings (from the public CONCHv1.5 release) with the official embeddings for every slide in both, reported as median and range, with the reason they differ (different patch extraction). In the smoke test (v2.16 criterion) this was 0.932–0.997, so the original criterion conflated code correctness with differences in the input features.
  - *Equivalence of our own extraction with the release* (v2.17) is unchanged; it passed in the smoke test (6 slides: coordinate overlap 100 %, patch cosine 1.0, TITAN cosine ≥ 0.9999999).
- **Search:** slide-vector cosine, top-5 patients, the same scores and rules.
- Tile consensus and CMC do not apply to Track T.

**Analyses.**
- **Stage 1 and Stage 2** for every encoder: all §12 metrics, the RQ1 rule part (incl. the pooled check), and RQ2 ΔAUROC with the **hospital-cluster bootstrap as primary** (v2.6).
- **No repairs** (Stage 3 is not repeated).
- **Primary score per encoder:** the study's (§5) for the four tile encoders. For TITAN it is set by the §5 rule on its own Stage 1, committed before its Stage 2.
- **Closed-set sanity:** compared with Lei 2026 (TITAN ≈ 0.689, mosaic + CONCH ≈ 0.656 top-1 macro-F1 on 60 diagnoses) and Alfasly 2025, rough only.

**Confirmatory family (v2.15), Track M.**
- Each of TC, ctrl_r1r3 and c_r1r3_lcs vs the encoder's primary score, with the §15c decision rule (C1 at unseen sites) and Holm over the three, per encoder × level × site.
- Secondary: CMC vs the primary score and vs c_r1r3_lcs.

**Track T.**
- Confirmatory: ctrl_r1r3 vs TITAN's primary score.
- **Pre-specified extension (not a confirmation):** TITAN layer consensus with r₁ and r₃ (same formula as c_r1r3_lcs, using TITAN's three layers).

**Compute.**
- Rented GPU (vast.ai) through the repo's `cloud/` tooling (§17 compute rules in CLAUDE.md): an approved rule (GPU ≥ 24 GB, price cap per hour, total cap), a guard that copies results home and destroys the machine at completion, failure or the cap.
- Only public TCGA data and pinned gated weights (read-only token, deleted afterwards) go to the machine.
- Only small result files return; slides and weights are never copied home or committed.

**Amendment (v2.17, before any M5 slide or feature was downloaded).**
- **Track T coverage.** The file-list check first matched slides by exact path and reported 83 of 1,260 missing; matched by slide ID across the release's folders, 20 of them (KICH) are present under `TCGA/TCGA-RCC/`, so 63 are truly missing (31 where the release holds a different DX slide of the same patient, 32 where it holds none; mostly GBM). The selected slide is never swapped for the one in the release (both tracks use the same slide). For the missing slides, we run TRIDENT's CONCHv1.5 patch extraction ourselves on the raw slides (same TRIDENT version and settings as the release, pinned in `configs/m5.yaml`).
  - *Equivalence check (in the Phase 2 smoke test, before the full run):* run the same extraction on at least 5 slides that are in the release; require patch-feature cosine ≥ 0.99 (median over matched coordinates) and TITAN slide-embedding cosine ≥ 0.99. If it fails, stop and ask; do not mix sources.
  - Every slide records its feature source (`release` / `own`). *Sensitivity:* Track T Stage 1–2 and the confirmatory result restricted to the slides taken from the release.
- **Network intermediaries.** "Washington University – X" and "BLN – X" map to the tissue-source hospital X (rule A2). Because a shared processing step at the network cannot be ruled out, any hospital with at least one network-routed patient is **ineligible for Group B** (seen side only). Group B is drawn from the remaining eligible hospitals with the unchanged §8 rules; the number of hospitals excluded this way is reported.
- **SKCM sample type.** The first DX slide is kept whatever the sample type (as pre-registered); the share of metastatic (06) slides per diagnosis is reported, as TCGA-SKCM is mostly metastatic.
- **Machines.** On-demand rentals only (no interruptible/bid instances).

**Amendment (v2.19, after feature extraction, before any M5 split, score or result).**
- **Why.** The split generator replayed with the v2.3/v2.17 rules on the 1,243 analysis patients found 0 valid far and 0 valid near splits in 40,000 draws each (very near: 1,043). Two acceptance conditions fail: (a) a Group A hospital must keep at least one non-held-out patient (31 hospitals contribute a single diagnosis); (b) Group B must hold ≥ 60 no-match patients, but with a 15% Group B share (~186 patients) and a 20–32% no-match share it usually holds about 37–60.
- **(1) Seen-site rule (all levels).** Condition (a) is dropped. Instead, in each split a calibration or seen-site test patient counts as "seen site" only if its hospital has at least one **archive** patient in that split; Group A patients whose hospital has none are left out of calibration and seen-site test in that split (they are neither seen- nor unseen-site queries). Their number per split and level is reported.
- **(2) Group B size, fixed fallback order decided on feasibility only.** Keep ≥ 60 Group B no-match patients and all other §8 / v2.17 rules. Use the first Group B patient share in the order 0.15, 0.20, 0.25, 0.30 for which the unchanged generator (same seeds 500–509, same attempt limits) draws a valid split for **all 30** seed × level combinations; the same share is used for every level. If 0.30 still fails, stop and ask. Only split feasibility is examined; no score, threshold or outcome is computed before the choice is committed.
- PathoROB splits (v2.3) are unchanged; the generator must still reproduce them byte-identically with the M5 options off.

**Amendment (v2.20, after the M5 report, before any TITAN layer score was computed).**
- **TITAN layer consensus (pre-specified extension, still not a confirmation).** Blocks 1, 2 and 3 (0-based) of TITAN's L = 6: round(L/3) − 1, round(L/2) − 1 and round(3L/4) − 1 with Python's round (round half to even, so round(4.5) = 4), which keeps all three blocks below the final block. Pooling exactly as the vault's ViT layers: each block output through the final norm, then concat(CLS token, mean of the tissue tokens). Formula as c_r1r3_lcs. Other poolings and block 4 are not analysed.
- **Left-out patients (v2.19).** Supplement: the study's existing diagnosis-standardised ΔAUROC (v2.5) and prevalence-standardised risk for M5 Stage 1 / Stage 2, per level; state whether any RQ2 or confirmatory conclusion would change. No new method.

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
