# M5 Phase 1 review: patient selection and the TITAN feature gap

*PI/reviewer note, December 2026. Written before any M5 slide or feature was downloaded. Decisions are recorded in `docs/methodology.md` v2.17 (§17 amendment) and `prompts/next.md` ("PI decisions after Phase 1").*

## 1. Which patients M5 uses, and why

M5 uses **1,260 TCGA patients**: 60 for each of the 21 diagnoses used throughout the study. None of them is in PathoROB-TCGA. The selection script checks this and stops if any patient overlaps; Claude Code confirmed zero overlap.

They were chosen by a rule fixed in §17 before any data were seen, not by hand:

| Rule | Reason |
|---|---|
| Only patients not in PathoROB-TCGA | Independent confirmation (see §2) |
| The same 21 diagnoses | Direct comparability with M2–M7 and the vault |
| Diagnostic (FFPE) slides, one per patient, the first by file name | The slide a pathologist reviews; one slide gives each patient equal weight; a fixed tie-break |
| Up to 60 per diagnosis | Balance across diagnoses; enough patients for archive, calibration, seen-site test and unseen-site test; ~1.3 TB, which fits the budget; every diagnosis had ≥ 60 available |
| Proportional to tissue-source hospital | Many hospitals for the unseen-site question (94 hospitals; 81 eligible for Group B, 979 patients vs ~189 needed) |
| Random within each hospital, seed 5000 | No hand-picking; re-running the script gives the identical list (verified by an offline re-run on a clean tree) |

The 60-per-diagnosis cap is a design choice (balance, feasibility, budget), not the result of a formal power calculation.

## 2. Why not reuse the PathoROB patients

- **We designed the method on them.** Every design choice since M2 was made on PathoROB patients:
  - the primary score per encoder;
  - the sandbox ideas, including the r₁+r₃ combination;
  - layer consensus;
  - the vault candidates.

  The vault used new splits but the same patients. Testing the final method on them again would be optimistic, because the method was tuned to them.
- **It is partly the same tissue.** PathoROB tiles were cut from those patients' slides.
- **The claim is stronger with new patients:** "developed on one set of patients, confirmed on 1,260 different patients, with a different input (whole slides instead of benchmark tiles)."
- **What reusing would have offered:** a tile vs whole-slide comparison on identical patients. That is a narrower question. M5 still compares the tracks overall (planned figure e).

## 3. The TITAN feature gap

**Plan (§17).** Track T runs TITAN on public, pre-extracted CONCHv1.5 patch features (`sofieneb/conch_v15_features`, pinned revision), to avoid extracting every patch of every slide ourselves.

**How the gap was found without downloading anything.**
- Our list: the 1,260 slide names, from the GDC metadata catalogue.
- Their list: the 9,882 file names in the Hugging Face repository (the file listing only, no download).
- Each slide's expected file name was compared with that listing.

**First result:** 83 slides not found (`results/m5/selection/trident_coverage.csv`).

**Reviewer check:** the first check matched exact folder paths only. Matching by each slide's unique ID across all folders of the release gives:

| Finding | Slides | Consequence |
|---|---|---|
| Same slide, filed in another folder (KICH stored under `TCGA-RCC`) | 20 | Not missing; fix the check |
| The release holds a different diagnostic slide of the same patient | 31 | Keep our pre-registered slide; extract its features ourselves |
| No slide of the patient in the release (23 of them GBM) | 32 | Extract its features ourselves |

**"Missing" means only "not in that collection".** The release was made by other researchers, who did not process every TCGA slide. Our selection was made independently from TCGA's own catalogue.

**Why it matters.**
- Dropping the 63 slides would remove GBM patients unevenly, but only from the TITAN track.
- The two tracks would no longer cover the same patients.

**Decision (v2.17).**
1. Extract CONCHv1.5 features for the 63 slides ourselves with TRIDENT. The settings are the release's, pinned. These slides are downloaded for Track M anyway.
2. First, an equivalence check on ≥ 5 slides that are in the release:
   - median patch-feature cosine ≥ 0.99;
   - TITAN slide-embedding cosine ≥ 0.99.

   If either fails, stop; sources are not mixed.
3. Record the feature source (release / own) for every slide.
4. Sensitivity analysis: Track T restricted to the slides taken from the release.
5. Never swap a selected slide for the one that happens to be in the release; both tracks use the same slide.
6. The report states whether the release documents why slides are absent (e.g. quality control).

## 4. Other Phase 1 decisions (v2.17)

- **Network intermediaries** ("Washington University – X", "BLN – X"; about 59 patients):
  - they are mapped to the tissue-source hospital X;
  - any hospital with such a patient is ineligible for Group B, because a shared processing step at the network cannot be ruled out.
- **SKCM:** 22 of 60 slides are from metastases. They are kept as pre-registered (TCGA-SKCM is mostly metastatic); the share per diagnosis is reported.
- **Track M settings** in `configs/m5.yaml`: approved as written.
- **Rental rule:** approved as proposed, plus on-demand machines only. Limits:
  - smoke test: 4 h / $3;
  - full run: 40 h / $30;
  - credit floor: $3.

  Recommended top-up: $35 from Claude Code's estimate; $40 with the extra extraction.

All of the above were decided before any M5 slide, feature or result was downloaded or seen.
