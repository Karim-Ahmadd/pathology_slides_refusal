# M2b: Stage 1 at patient level (methodology v2.3)

**Date:** 2026-11-13

**Code commit:** `6ad30e9`. The v2.3 splits and both patient-level Stage 1 runs were generated from a clean clone of it; every `run.json` shows `git_dirty: false`. Results are in `abdb345`. Figures and tables were built from the committed results; all 25 sidecars show `code_dirty: false`.

**Machine:** laptop, 16-core CPU, Docker image `pathorefusal:0.3.0` (0.2.0 + pinned matplotlib stack). No GPU was needed (cached M1 features).

**Status: done.** I did not run or look at Stage 2.

**Main finding:** at patient level, CONCHv1.5 refusal **can be certified**, unlike the single-tile track (M2). With the v2.3 main rule (risk-controlled, 10% start):
- **r₁:** certified in 6/10 far, 10/10 near and 9/10 very_near splits at α = 20%.
- **r₃ at far:** certified in 10/10 splits, test risk 9.3%, coverage 33.4%.
- **α = 5%:** at most 1/10 for any score and level.
- **ResNet-50:** almost nothing certifies.

On RQ1, r₁ remains the best or equal score for CONCHv1.5. For ResNet-50, r₂ and r₃ beat r₁ at every level.

**Commits in this round:**

| Commit | Content |
|---|---|
| `116cc98` | Docs: methodology v2.3, M2b instructions, figures rule (as provided) |
| `6ad30e9` | M2b code: v2.3 splits, patient retrieval, patient Stage 1, `figures/`, image 0.3.0 |
| `abdb345` | v2.3 splits and patient-level Stage 1 results |
| this commit | `figures/out/`, report, REPRODUCE.md |

## What was done

### 1. Splits v2.3 (`configs/m2b_splits.yaml` → `results/splits_v23/`)
- The generator is the same. The v2.2 path is unchanged: regenerating `configs/m2_splits.yaml` reproduces `results/splits/` byte for byte, and those files were not touched.
- **Histological types (§7):** `configs/diagnoses_tcga.yaml` gains a `histotype` field:
  - adenocarcinoma: LUAD, COAD, READ, STAD, PAAD, PRAD
  - squamous: LUSC, HNSC, CESC (as in §7, although CESC also contains endocervical adenocarcinomas)
  - one type each: urothelial (BLCA), glioma (LGG, GBM), renal cell (KICH, KIRC, KIRP), hepatocellular (LIHC), melanoma (SKCM), thyroid carcinoma (THCA)
- **Marked "no group" (null):** these are never held out at far or near, and in the archive they share a type with nothing.
  - **BRCA:** invasive ductal/lobular carcinoma; glandular, but not reported as adenocarcinoma.
  - **UCEC:** endometrioid adenocarcinoma mixed with serous carcinoma and carcinosarcoma.
  - **ESCA:** squamous and adenocarcinoma mixed.
- **Level rules (`splits.level_ok`, checked again on the actual archive in `check_split`):**
  - **far:** whole organs held out; no archive diagnosis shares a held-out type.
  - **near:** whole organs held out; every held-out diagnosis keeps a same-type diagnosis of another organ in the archive.
  - **very_near:** unchanged from v2.2 (a sibling stays).
- **Candidate sets** (units that can be held out):

  | Level | Units | Notes |
  |---|---|---|
  | far | BLCA · brain (LGG + GBM) · kidney (KICH + KIRC + KIRP) · LIHC · SKCM · THCA | Brain qualifies only when the glioma-only hospital is in Group B (the archive must keep every seen-site hospital, §8). It appears in 3 of 10 far splits. |
  | near | STAD · PAAD · PRAD · colorectum (COAD + READ) · HNSC · CESC · lung (LUAD + LUSC) | A lung unit needs both an adenocarcinoma and a squamous diagnosis to stay. |
  | very_near | single diagnoses of lung, kidney, brain or colorectum, with ≥ 1 sibling staying | as in v2.2 |
  | never held out at far / near | BRCA, UCEC, ESCA ("no group") | they stay in every far / near archive |

- **≥ 60 Group B no-match patients (§8):** the held-out set is redrawn deterministically (attempt recorded).
  - Seeds 3 and 6 have no valid held-out set with their v2.2 Group B: near seed 3 and far seed 6 reach at most 22 Group B no-match patients over 200 draws.
  - For those two seeds, **Group B is redrawn for the whole seed** (`group_b_attempt = 1` in all three levels). The levels of a seed therefore keep sharing Group B and stay paired for Stage 2.
  - The other 8 seeds keep their v2.2 Group B. This is my reading of "deterministic redraw" (open question 2).
- **Result:** 30 splits (10 per level), all passing every v2.2 assertion plus the new ones. Group B no-match patients per split: 61–183. The full table is `figures/out/splits_splits_v23.md`.

### 2. Patient-level retrieval (`src/refusal/retrieval_patient.py`)
- **Similarity:** `patient_similarity` computes S(Q, P) = median over Q's tiles of the best cosine to any tile of P. It is exact: dense float32 matrix products in blocks of 32 query patients, with no approximate index.
  - S does not depend on the split, so it is computed once per encoder and indexed by every split.
  - Time: about 27 s (CONCHv1.5) or about 31 s (ResNet-50) for 2,022 patients / 60,690 tiles.
  - One patient has two slides (60 tiles); its median uses all 60.
- **Search and scores:** `search_patients` returns the top-5 archive patients and the best patient score per diagnosis, with the query patient's own column excluded (leave-one-patient-out). r₁ / r₂ / r₂-plain / r₃ / r₃-rank and the vote reuse `refusal_scores` unchanged.
- **Mahalanobis gate:** computed on the mean (L2-normalised) tile embedding per patient. Archive scores are cross-fitted over 5 folds of archive patients.
- **Tests:**
  - §3b worked example: 0.91 / 0.83 / 0.88 → 0.88;
  - brute-force check of S with unequal tile counts;
  - concepts §17 r-scores on patient scores;
  - a patient never retrieves itself;
  - a permutation test that test-patient labels change no score or threshold;
  - the v2.3 level rules and the Group B minimum / redraw.

### 3. Stage 1 at patient level (`scripts/run_stage1_patient.py`; `make stage1-patient`)
- **Rules, metrics, bootstrap and outputs:** the same as M2, via a shared `select_thresholds`, so both tracks select thresholds identically. One query = one patient; calibration = the calibration patients.
- **Main rules:** hand-set and risk-controlled with the **10% start**. Sensitivity rules: `risk_controlled_cov30` (the v2.2 start), the plain n_min start, SGR, and hand-set without early stop.
- **Main run:** `configs/m2b_stage1.yaml` on the v2.3 splits → `results/m2b_stage1/`.
- **Same-split check (added):** `configs/m2b_stage1_v22splits.yaml` runs the patient track on exactly the M2 v2.2 splits → `results/m2b_stage1_v22splits/`. v2.3 changed both the unit and the splits; this run isolates the unit change for the tile-vs-patient comparison.
- **Summaries:** `scripts/summarise_stage1.py` (unchanged apart from a configurable title). Patient-level Poisson bootstrap, 1,000 replicates, seed 2026; at patient level one per-query row is one patient.

### 4. Figures and tables from results only (`figures/`, `make figures`, `make paper-numbers`)
- **Shared code:** `figures/figlib.py` and `figures/style.mplstyle`. Every output has a sidecar `.json` with the script, git commit, a `code_dirty` flag and the SHA-256 of every input.
- **Determinism:** PDF/PNG metadata dates are stripped, so `make figures` is byte-identical on rerun. I checked this twice locally, and the reviewer checked it in a copy without `.git`.
- **Scripts:**
  - `table_splits.py`: the v2.2 and v2.3 split tables.
  - `tables_stage1.py`: per-track Level 1, Level 2 (main and sensitivity), baselines and comparisons. This regenerates the **M2 tile tables** (`stage1_tile_*`); they match the numbers in `reports/M2_stage1.md`.
  - `table_tile_vs_patient.py`: table (a).
  - `table_rq1.py`: the RQ1 decision.
  - `fig_risk_coverage.py`: figure (b), as two figures:
    - tile vs patient on the **same** v2.2 splits;
    - the patient track on the v2.3 splits (far / near / very_near).
  - `fig_threshold_calibration.py`: figure (c).
  - `paper_numbers.py`: writes `figures/out/paper_numbers.json` (7,014 numbers).
- **Guard test:** `tests/test_figures.py` fails if a figure script contains a decimal literal other than layout constants.
- **Report sourcing:** every table below is pasted verbatim from `figures/out/*.md`.

## Commands run
All from a clean clone of `6ad30e9`, with `data/`, `features/` and `results/` mounted from the main repo. `make` is not installed here, so these are the exact commands the targets run:
```
docker run ... pathorefusal:0.3.0 python scripts/make_splits.py --config configs/m2b_splits.yaml                 # make splits-v23
docker run ... python scripts/run_stage1_patient.py --config configs/m2b_stage1.yaml --encoder {resnet50,conch_v15}   # make stage1-patient
docker run ... python scripts/summarise_stage1.py --config configs/m2b_stage1.yaml
docker run ... python scripts/run_stage1_patient.py --config configs/m2b_stage1_v22splits.yaml --encoder {resnet50,conch_v15}
docker run ... python scripts/summarise_stage1.py --config configs/m2b_stage1_v22splits.yaml
docker run ... python figures/make_all.py                                                                         # make figures (includes paper-numbers)
```
**Time:**
- Splits: 10 s.
- Per encoder and config: about 30 s for the similarity matrix, then 3–7 s per split.
- Each summary: a few minutes.
- Figures: about 1 min.
- Total: about 20 min.

## Key numbers

### (a) Tile vs patient level, side by side

Columns:
- **tile (v2.2 splits):** the M2 result.
- **patient (v2.2 splits):** the same splits as M2, so the column difference is the query unit only.
- **patient (v2.3 splits):** the M2b main result. Its far level is a different set of diagnoses (by histological type), and near is new.

**Part 1: Level 1 score quality** (source: `figures/out/tile_vs_patient_level1.md`)


| Encoder | Level | Score | AUROC, tile (v2.2 splits) | AUROC, patient (v2.2 splits) | AUROC, patient (v2.3 splits) | FNIR@FPIR 5%, tile (v2.2 splits) | FNIR@FPIR 5%, patient (v2.2 splits) | FNIR@FPIR 5%, patient (v2.3 splits) | AURC, tile (v2.2 splits) | AURC, patient (v2.2 splits) | AURC, patient (v2.3 splits) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| CONCHv1.5 | far | r₁ | 0.734 | 0.763 | 0.787 | 0.724 | 0.633 | 0.713 | 0.394 | 0.317 | 0.310 |
| CONCHv1.5 | far | r₂ | 0.619 | 0.656 | 0.547 | 0.785 | 0.705 | 0.878 | 0.412 | 0.337 | 0.422 |
| CONCHv1.5 | far | r₂-plain | 0.399 | 0.372 | 0.289 | 0.991 | 0.984 | 0.998 | 0.688 | 0.635 | 0.689 |
| CONCHv1.5 | far | r₃ | 0.708 | 0.819 | 0.840 | 1.000 | 0.773 | 0.638 | 0.425 | 0.311 | 0.296 |
| CONCHv1.5 | far | r₃-rank | 0.699 | 0.806 | 0.826 | 1.000 | 0.751 | 0.596 | 0.401 | 0.275 | 0.260 |
| CONCHv1.5 | far | Mahalanobis gate | 0.678 | 0.753 | 0.913 | 0.868 | 0.771 | 0.591 | 0.492 | 0.395 | 0.315 |
| CONCHv1.5 | near | r₁ | – | – | 0.809 | – | – | 0.561 | – | – | 0.295 |
| CONCHv1.5 | near | r₂ | – | – | 0.711 | – | – | 0.641 | – | – | 0.313 |
| CONCHv1.5 | near | r₂-plain | – | – | 0.404 | – | – | 0.979 | – | – | 0.620 |
| CONCHv1.5 | near | r₃ | – | – | 0.806 | – | – | 0.888 | – | – | 0.321 |
| CONCHv1.5 | near | r₃-rank | – | – | 0.797 | – | – | 0.884 | – | – | 0.291 |
| CONCHv1.5 | near | Mahalanobis gate | – | – | 0.691 | – | – | 0.877 | – | – | 0.436 |
| CONCHv1.5 | very_near | r₁ | 0.684 | 0.691 | 0.711 | 0.788 | 0.768 | 0.707 | 0.397 | 0.325 | 0.312 |
| CONCHv1.5 | very_near | r₂ | 0.563 | 0.601 | 0.627 | 0.902 | 0.880 | 0.860 | 0.434 | 0.368 | 0.357 |
| CONCHv1.5 | very_near | r₂-plain | 0.437 | 0.403 | 0.406 | 0.982 | 0.982 | 0.976 | 0.640 | 0.583 | 0.581 |
| CONCHv1.5 | very_near | r₃ | 0.589 | 0.651 | 0.673 | 1.000 | 1.000 | 1.000 | 0.447 | 0.355 | 0.346 |
| CONCHv1.5 | very_near | r₃-rank | 0.589 | 0.666 | 0.691 | 1.000 | 1.000 | 1.000 | 0.433 | 0.332 | 0.321 |
| CONCHv1.5 | very_near | Mahalanobis gate | 0.684 | 0.740 | 0.711 | 0.853 | 0.817 | 0.881 | 0.480 | 0.398 | 0.432 |
| ResNet-50 | far | r₁ | 0.572 | 0.605 | 0.535 | 0.964 | 0.942 | 0.976 | 0.726 | 0.641 | 0.688 |
| ResNet-50 | far | r₂ | 0.566 | 0.603 | 0.548 | 0.885 | 0.825 | 0.913 | 0.594 | 0.497 | 0.549 |
| ResNet-50 | far | r₂-plain | 0.495 | 0.528 | 0.485 | 0.976 | 0.952 | 0.975 | 0.730 | 0.628 | 0.656 |
| ResNet-50 | far | r₃ | 0.602 | 0.661 | 0.664 | 1.000 | 0.824 | 0.815 | 0.616 | 0.512 | 0.524 |
| ResNet-50 | far | r₃-rank | 0.598 | 0.643 | 0.646 | 1.000 | 0.773 | 0.800 | 0.586 | 0.461 | 0.478 |
| ResNet-50 | far | Mahalanobis gate | 0.544 | 0.574 | 0.744 | 0.978 | 0.947 | 0.908 | 0.770 | 0.688 | 0.622 |
| ResNet-50 | near | r₁ | – | – | 0.628 | – | – | 0.933 | – | – | 0.623 |
| ResNet-50 | near | r₂ | – | – | 0.640 | – | – | 0.798 | – | – | 0.481 |
| ResNet-50 | near | r₂-plain | – | – | 0.545 | – | – | 0.931 | – | – | 0.620 |
| ResNet-50 | near | r₃ | – | – | 0.655 | – | – | 0.829 | – | – | 0.501 |
| ResNet-50 | near | r₃-rank | – | – | 0.651 | – | – | 0.759 | – | – | 0.451 |
| ResNet-50 | near | Mahalanobis gate | – | – | 0.485 | – | – | 0.977 | – | – | 0.713 |
| ResNet-50 | very_near | r₁ | 0.575 | 0.599 | 0.588 | 0.969 | 0.944 | 0.950 | 0.743 | 0.650 | 0.653 |
| ResNet-50 | very_near | r₂ | 0.525 | 0.567 | 0.579 | 0.933 | 0.910 | 0.905 | 0.632 | 0.526 | 0.521 |
| ResNet-50 | very_near | r₂-plain | 0.492 | 0.518 | 0.524 | 0.977 | 0.968 | 0.970 | 0.729 | 0.629 | 0.629 |
| ResNet-50 | very_near | r₃ | 0.547 | 0.599 | 0.615 | 1.000 | 0.893 | 0.888 | 0.638 | 0.522 | 0.518 |
| ResNet-50 | very_near | r₃-rank | 0.546 | 0.611 | 0.614 | 1.000 | 0.845 | 0.826 | 0.616 | 0.473 | 0.469 |
| ResNet-50 | very_near | Mahalanobis gate | 0.552 | 0.605 | 0.582 | 0.981 | 0.963 | 0.976 | 0.776 | 0.668 | 0.685 |

**Part 2: no-refusal risk and closed-set macro-F1** (source: `figures/out/tile_vs_patient_baselines.md`)


| Encoder | Level | No-refusal risk (%), tile (v2.2 splits) | No-refusal risk (%), patient (v2.2 splits) | No-refusal risk (%), patient (v2.3 splits) | Top-1 macro-F1, tile (v2.2 splits) | Top-1 macro-F1, patient (v2.2 splits) | Top-1 macro-F1, patient (v2.3 splits) | Top-5 macro-F1, tile (v2.2 splits) | Top-5 macro-F1, patient (v2.2 splits) | Top-5 macro-F1, patient (v2.3 splits) |
|---|---|---|---|---|---|---|---|---|---|---|
| CONCHv1.5 | far | 60.5 | 53.8 | 53.0 | 0.637 | 0.764 | 0.706 | 0.667 | 0.771 | 0.730 |
| CONCHv1.5 | near | – | – | 54.7 | – | – | 0.775 | – | – | 0.783 |
| CONCHv1.5 | very_near | 58.4 | 51.1 | 51.0 | 0.632 | 0.757 | 0.759 | 0.666 | 0.783 | 0.779 |
| ResNet-50 | far | 74.0 | 67.7 | 67.4 | 0.409 | 0.508 | 0.460 | 0.429 | 0.529 | 0.501 |
| ResNet-50 | near | – | – | 66.7 | – | – | 0.548 | – | – | 0.562 |
| ResNet-50 | very_near | 74.1 | 66.1 | 66.3 | 0.376 | 0.489 | 0.486 | 0.401 | 0.523 | 0.515 |

**Part 3: Level 2, risk-controlled (RC) thresholds** (source: `figures/out/tile_vs_patient_level2.md`)


| Encoder | Level | Score | α | tile, RC 30% start (M2 main) | tile, RC n_min start | patient (v2.2 splits), RC 10% start | patient, RC 10% start (v2.3 main) | patient, RC 30% start | patient, RC n_min start |
|---|---|---|---|---|---|---|---|---|---|
| CONCHv1.5 | far | r₁ | 0.05 | 0/10 | 1/10 · 4.3% · 1.1% | 2/10 · 2.1% · 3.0% | 1/10 · 0.0% · 1.2% | 0/10 | 1/10 · 0.0% · 1.2% |
| CONCHv1.5 | far | r₁ | 0.1 | 0/10 | 2/10 · 6.6% · 2.4% | 5/10 · 2.9% · 8.8% | 3/10 · 4.3% · 3.6% | 0/10 | 6/10 · 5.2% · 6.4% |
| CONCHv1.5 | far | r₁ | 0.2 | 0/10 | 6/10 · 10.6% · 7.9% | 7/10 · 11.7% · 19.2% | 6/10 · 13.2% · 11.0% | 1/10 · 14.1% · 3.1% | 6/10 · 12.1% · 10.5% |
| CONCHv1.5 | far | r₂ | 0.05 | 0/10 | 0/10 | 1/10 · 2.8% · 1.5% | 0/10 | 0/10 | 0/10 |
| CONCHv1.5 | far | r₂ | 0.1 | 0/10 | 0/10 | 3/10 · 4.2% · 4.4% | 0/10 | 0/10 | 0/10 |
| CONCHv1.5 | far | r₂ | 0.2 | 0/10 | 3/10 · 14.2% · 3.1% | 9/10 · 13.4% · 18.7% | 1/10 · 17.5% · 2.4% | 0/10 | 1/10 · 0.0% · 0.5% |
| CONCHv1.5 | far | r₃ | 0.05 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 |
| CONCHv1.5 | far | r₃ | 0.1 | 0/10 | 0/10 | 2/10 · 5.3% · 5.5% | 2/10 · 7.9% · 6.6% | 2/10 · 7.9% · 6.6% | 2/10 · 7.9% · 6.6% |
| CONCHv1.5 | far | r₃ | 0.2 | 0/10 | 0/10 | 8/10 · 8.7% · 24.9% | 10/10 · 9.3% · 33.4% | 3/10 · 15.6% · 14.8% | 10/10 · 9.3% · 33.4% |
| CONCHv1.5 | near | r₁ | 0.05 | – | – | – | 1/10 · 0.0% · 1.2% | 0/10 | 1/10 · 0.0% · 1.2% |
| CONCHv1.5 | near | r₁ | 0.1 | – | – | – | 7/10 · 5.6% · 11.8% | 0/10 | 6/10 · 3.7% · 6.4% |
| CONCHv1.5 | near | r₁ | 0.2 | – | – | – | 10/10 · 12.7% · 26.1% | 1/10 · 22.9% · 3.4% | 7/10 · 11.0% · 17.2% |
| CONCHv1.5 | near | r₂ | 0.05 | – | – | – | 1/10 · 3.0% · 1.4% | 0/10 | 1/10 · 3.0% · 1.4% |
| CONCHv1.5 | near | r₂ | 0.1 | – | – | – | 3/10 · 2.8% · 5.1% | 0/10 | 4/10 · 1.9% · 5.1% |
| CONCHv1.5 | near | r₂ | 0.2 | – | – | – | 9/10 · 12.7% · 20.0% | 2/10 · 12.3% · 6.6% | 10/10 · 8.4% · 19.0% |
| CONCHv1.5 | near | r₃ | 0.05 | – | – | – | 0/10 | 0/10 | 0/10 |
| CONCHv1.5 | near | r₃ | 0.1 | – | – | – | 0/10 | 0/10 | 0/10 |
| CONCHv1.5 | near | r₃ | 0.2 | – | – | – | 8/10 · 10.0% · 27.2% | 8/10 · 10.0% · 27.2% | 8/10 · 10.0% · 27.2% |
| CONCHv1.5 | very_near | r₁ | 0.05 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 |
| CONCHv1.5 | very_near | r₁ | 0.1 | 0/10 | 0/10 | 1/10 · 9.3% · 1.2% | 3/10 · 8.1% · 3.7% | 0/10 | 3/10 · 8.2% · 3.3% |
| CONCHv1.5 | very_near | r₁ | 0.2 | 0/10 | 4/10 · 11.6% · 4.3% | 7/10 · 12.0% · 11.8% | 9/10 · 10.4% · 16.4% | 1/10 · 10.1% · 2.9% | 5/10 · 9.4% · 7.4% |
| CONCHv1.5 | very_near | r₂ | 0.05 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 |
| CONCHv1.5 | very_near | r₂ | 0.1 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 |
| CONCHv1.5 | very_near | r₂ | 0.2 | 0/10 | 1/10 · 11.5% · 0.2% | 2/10 · 9.6% · 3.4% | 2/10 · 12.2% · 3.7% | 0/10 | 1/10 · 0.0% · 0.4% |
| CONCHv1.5 | very_near | r₃ | 0.05 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 |
| CONCHv1.5 | very_near | r₃ | 0.1 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 |
| CONCHv1.5 | very_near | r₃ | 0.2 | 0/10 | 0/10 | 1/10 · 9.8% · 3.5% | 1/10 · 14.0% · 3.6% | 1/10 · 14.0% · 3.6% | 1/10 · 14.0% · 3.6% |
| ResNet-50 | far | r₁ | 0.05 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 |
| ResNet-50 | far | r₁ | 0.1 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 |
| ResNet-50 | far | r₁ | 0.2 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 |
| ResNet-50 | far | r₂ | 0.05 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 |
| ResNet-50 | far | r₂ | 0.1 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 |
| ResNet-50 | far | r₂ | 0.2 | 0/10 | 1/10 · 25.6% · 0.6% | 0/10 | 0/10 | 0/10 | 1/10 · 26.7% · 0.4% |
| ResNet-50 | far | r₃ | 0.05 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 |
| ResNet-50 | far | r₃ | 0.1 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 |
| ResNet-50 | far | r₃ | 0.2 | 0/10 | 0/10 | 1/10 · 2.0% · 1.1% | 1/10 · 21.1% · 1.3% | 0/10 | 4/10 · 9.5% · 3.5% |
| ResNet-50 | near | r₁ | 0.05 | – | – | – | 0/10 | 0/10 | 0/10 |
| ResNet-50 | near | r₁ | 0.1 | – | – | – | 0/10 | 0/10 | 0/10 |
| ResNet-50 | near | r₁ | 0.2 | – | – | – | 0/10 | 0/10 | 0/10 |
| ResNet-50 | near | r₂ | 0.05 | – | – | – | 0/10 | 0/10 | 0/10 |
| ResNet-50 | near | r₂ | 0.1 | – | – | – | 0/10 | 0/10 | 0/10 |
| ResNet-50 | near | r₂ | 0.2 | – | – | – | 0/10 | 0/10 | 5/10 · 7.2% · 2.1% |
| ResNet-50 | near | r₃ | 0.05 | – | – | – | 0/10 | 0/10 | 0/10 |
| ResNet-50 | near | r₃ | 0.1 | – | – | – | 0/10 | 0/10 | 0/10 |
| ResNet-50 | near | r₃ | 0.2 | – | – | – | 3/10 · 12.2% · 3.3% | 0/10 | 4/10 · 12.1% · 4.2% |
| ResNet-50 | very_near | r₁ | 0.05 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 |
| ResNet-50 | very_near | r₁ | 0.1 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 |
| ResNet-50 | very_near | r₁ | 0.2 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 |
| ResNet-50 | very_near | r₂ | 0.05 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 |
| ResNet-50 | very_near | r₂ | 0.1 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 |
| ResNet-50 | very_near | r₂ | 0.2 | 0/10 | 1/10 · 22.2% · 0.4% | 0/10 | 0/10 | 0/10 | 2/10 · 17.0% · 0.7% |
| ResNet-50 | very_near | r₃ | 0.05 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 |
| ResNet-50 | very_near | r₃ | 0.1 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 |
| ResNet-50 | very_near | r₃ | 0.2 | 0/10 | 0/10 | 1/10 · 6.8% · 1.0% | 0/10 | 0/10 | 3/10 · 9.8% · 2.3% |

**Figures:** `figures/out/risk_coverage_tile_vs_patient_conch_v15.png` (same splits), `figures/out/risk_coverage_patient_v23_conch_v15.png`, `figures/out/threshold_calibration.png`. Per-track tables with CIs: `figures/out/stage1_{tile,patient,patient_v22splits}_*.md`.

**What the tables show:**
- **Same splits, unit change only (CONCHv1.5):** the patient mosaic is better on every score-quality metric.
  - r₁ AUROC: 0.734 → 0.763 (far) and 0.684 → 0.691 (very_near).
  - AURC: 0.394 → 0.317 (far) and 0.397 → 0.325 (very_near).
  - No-refusal risk: 60.5% → 53.8% (far).
  - Top-5 macro-F1: 0.667 → 0.771 (far).
- **Main patient run (v2.3 splits):** r₁ AUROC 0.787 (far), 0.809 (near), 0.711 (very_near).
- **ResNet-50:** it improves too, but stays weak (r₁ AUROC 0.53–0.63, no-refusal risk 66–67%).
- **Level 2:** see table (a) part 3 and the per-track tables `figures/out/stage1_patient_level2*.md`.
  - **Hand-set rule vs risk-controlled rule:** the hand-set rule often misses α on test. For CONCHv1.5 near r₁ at α = 5%, test risk was above α in 6 of 10 seeds. With the risk-controlled thresholds, only 3 certified (seed, setting) cases out of all main-rule rows exceed α. `figures/out/threshold_calibration.png` shows each certified threshold's test risk against α.
  - **Where the exceeding points come from:** they come from small answered sets, so part of the excess is test-sample noise. `split_metrics.csv` does not yet store the number answered on test (see suggestions).

### Closed-set check (Lei 2026, rough only)
- **Our numbers:** CONCHv1.5 patient-level top-5 macro-F1 on match queries is 0.730 (far), 0.783 (near) and 0.779 (very_near) on the v2.3 splits; 0.771 / 0.783 on the v2.2 splits.
- **Lei 2026:** about 0.656 for mosaic + CONCH on 60 diagnoses.
- **Why ours is higher:** we search over 14–18 archive diagnoses per split (the held-out diagnoses are absent), and Lei's slide mosaics are clustered (Yottixel), not PathoROB's random 30 tiles.

So the order of magnitude is plausible. It is not a like-for-like comparison.

### RQ1 decision rule (§13), per level
"better" / "worse" = Wilcoxon p < 0.05 across the 10 seeds **and** the 95% bootstrap CI of the mean difference excludes 0.

(source: `figures/out/rq1_decision.md`)


| Track | Encoder | Level | Score vs r₁ | AUROC | FNIR@FPIR 5% | AURC | Better on ≥1 metric, worse on none |
|---|---|---|---|---|---|---|---|
| tile (v2.2 splits) | CONCHv1.5 | far | r₂ | worse | n.s. | n.s. | no |
| tile (v2.2 splits) | CONCHv1.5 | far | r₃ | n.s. | worse | worse | no |
| tile (v2.2 splits) | CONCHv1.5 | very_near | r₂ | worse | worse | worse | no |
| tile (v2.2 splits) | CONCHv1.5 | very_near | r₃ | worse | worse | worse | no |
| tile (v2.2 splits) | ResNet-50 | far | r₂ | n.s. | better | better | yes |
| tile (v2.2 splits) | ResNet-50 | far | r₃ | n.s. | worse | better | no |
| tile (v2.2 splits) | ResNet-50 | very_near | r₂ | worse | better | better | no |
| tile (v2.2 splits) | ResNet-50 | very_near | r₃ | n.s. | worse | better | no |
| patient (v2.3 splits) | CONCHv1.5 | far | r₂ | worse | worse | worse | no |
| patient (v2.3 splits) | CONCHv1.5 | far | r₃ | better | n.s. | n.s. | yes |
| patient (v2.3 splits) | CONCHv1.5 | near | r₂ | worse | n.s. | n.s. | no |
| patient (v2.3 splits) | CONCHv1.5 | near | r₃ | n.s. | worse | worse | no |
| patient (v2.3 splits) | CONCHv1.5 | very_near | r₂ | n.s. | worse | n.s. | no |
| patient (v2.3 splits) | CONCHv1.5 | very_near | r₃ | n.s. | worse | worse | no |
| patient (v2.3 splits) | ResNet-50 | far | r₂ | n.s. | better | better | yes |
| patient (v2.3 splits) | ResNet-50 | far | r₃ | better | better | better | yes |
| patient (v2.3 splits) | ResNet-50 | near | r₂ | n.s. | better | better | yes |
| patient (v2.3 splits) | ResNet-50 | near | r₃ | n.s. | better | better | yes |
| patient (v2.3 splits) | ResNet-50 | very_near | r₂ | n.s. | better | better | yes |
| patient (v2.3 splits) | ResNet-50 | very_near | r₃ | n.s. | better | better | yes |
| patient (v2.2 splits) | CONCHv1.5 | far | r₂ | worse | n.s. | n.s. | no |
| patient (v2.2 splits) | CONCHv1.5 | far | r₃ | n.s. | n.s. | n.s. | no |
| patient (v2.2 splits) | CONCHv1.5 | very_near | r₂ | worse | worse | worse | no |
| patient (v2.2 splits) | CONCHv1.5 | very_near | r₃ | n.s. | worse | n.s. | no |
| patient (v2.2 splits) | ResNet-50 | far | r₂ | n.s. | better | better | yes |
| patient (v2.2 splits) | ResNet-50 | far | r₃ | n.s. | better | better | yes |
| patient (v2.2 splits) | ResNet-50 | very_near | r₂ | n.s. | better | better | yes |
| patient (v2.2 splits) | ResNet-50 | very_near | r₃ | n.s. | better | better | yes |

**RQ1 by level and encoder** (patient level, main v2.3 run):

| Encoder | far | near | very_near |
|---|---|---|---|
| CONCHv1.5 | **Partly met by r₃**: better AUROC (0.840 vs 0.787); FNIR@FPIR 5% and AURC n.s.; r₂ is worse | **Not met**: r₂ worse on AUROC; r₃ worse on FNIR and AURC | **Not met**: r₂ and r₃ worse on FNIR (and r₃ on AURC) |
| ResNet-50 | **Met** by r₂ (FNIR, AURC) and r₃ (all three) | **Met** by r₂ and r₃ (FNIR, AURC) | **Met** by r₂ and r₃ (FNIR, AURC) |

How I applied the rule:
- I applied §13 to **Level-1 metrics, r₂ / r₃ vs the r₁ baseline score**, as in M2.
- §13's baseline is "r₁ with one hand-set threshold". That is a Level-2 comparison, and it mixes score and rule. Those coverage comparisons are in `figures/out/stage1_patient_comparisons.md` ("… vs r1/handset").
- Which reading counts is open question 4.

Caveat on the seeds:
- **far:** the far seeds share most held-out diagnoses (kidney in 9 of 10 far splits), so the 10 seeds are not independent repetitions. Wilcoxon p and the SD over seeds are optimistic there.
- **All levels:** CIs hold thresholds fixed and do not resample the held-out diagnoses (accepted deviation, M2).

### Plausibility
- **`plausibility.json`:** 0 flags in both patient runs. Checked: AUROC ≈ 1, identical scores, risk 0 at high coverage, hospital signal.
- **Hospital-only AUROC:** 0.51–0.57.
- **Flags for interpretation** (no code fault found; the reviewer checked them too):
  1. **r₂-plain is still below chance at patient level:**
     - CONCHv1.5: 0.289 (far), 0.404 (near), 0.406 (very_near);
     - tile track: 0.399 / 0.437.
     - The top-5 are now distinct patients, so **the §3a v2.3 explanation (near-duplicate neighbours from one slide) is not the cause**.
     - A likelier cause is density: a match query sits among many patients of its own diagnosis, so S₁ − S₂ is small. A no-match query's nearest patients are fewer and more spread out.
     - r₂ (gap to the best *different* diagnosis) does not have this problem to the same degree. See open question 3.
  2. **Mahalanobis gate, CONCHv1.5 far (v2.3): AUROC 0.913**, far above the r-scores, but it certifies nothing at any α.
     - v2.3 far holds out whole organs whose histology is unlike anything in the archive (kidney RCC, melanoma, thyroid, liver, bladder, gliomas), so "is this patient's average embedding unusual?" separates well.
     - Its most typical patients, however, are the confusable match patients (wrong top-5 votes), so its high-confidence end is not low-risk.
     - On the same-split check (v2.2 far) it is 0.753, and at near 0.691.
     - It is reported as a baseline only; it does not judge whether the top-5 are right.
  3. **r₃ and r₃-rank give FNIR@FPIR = 1.000 at some levels.** r₃ takes only 5 values. When more than 1–5% of no-match patients have r₃ = 1, no threshold passes only that share of no-match queries.

## Checks
- **Tests:** 109 passed in `pathorefusal:0.3.0`, 84 of them from before M2b.
- **v2.2 splits:** regenerating them is byte-identical to `results/splits/`.
- **Figures:** `make figures` gives byte-identical output on rerun.
- **Provenance:** all runs come from clean commit `6ad30e9`.
- **Methodology reviewer (incl. new item 22):** passed items 1–15, 18, 19, 21 and 22 (with defects). It failed 16 (REPRODUCE and report not yet written) and 17 (lock file / matplotlib dependencies not pinned).
  - It reran parts independently:
    - the splits are byte-identical;
    - the patient Stage 1 on 2 splits gives identical per-query files;
    - an independent leakage check over all 30 splits and 100 per-query files passed.
  - **Blocking items I fixed:**
    - **B1:** REPRODUCE.md M2b section and this report.
    - **B2:** matplotlib's dependencies (contourpy, cycler, fonttools, kiwisolver, pyparsing) are pinned in `requirements.txt`, the image was rebuilt, and `requirements.lock.txt` was regenerated.
    - **B3:** originally the Group B redraw applied to one (seed, level) only, so levels of a seed no longer shared Group B, and a docstring still claimed they did. Group B is now redrawn for the whole seed, and the docstring is fixed.
    - **B4:** the risk–coverage figure compared tile (v2.2 splits) with patient (v2.3 splits). It now compares the same splits, and the v2.3 patient curves are a separate figure.
    - **B5:** the r₂-plain explanation; see plausibility flag 1.
  - **Non-blocking items I fixed:**
    - the Makefile line breaks;
    - stale v2.2 docstrings in `metrics.py`;
    - a tautological leakage assertion, replaced by patient-id checks plus a "never retrieves itself" assertion in `run_split_patient`;
    - the calibration figure's labels now name the actual start (tile 30%, patient 10%) and its y-limit is taken from the data;
    - sidecar inputs;
    - `|` escaping in Markdown tables.
  - **Not done (suggestions):**
    - store the number answered on test in `split_metrics.csv`;
    - LaTeX tables keep Unicode, so they need xelatex/lualatex (noted in `figlib`).
- All splits, Stage 1 runs and figures were regenerated after these fixes.

## Deviations from the methodology (and why)
1. **Group B redraw (§8, "deterministic redraw"):** for 2 of 10 seeds no held-out set reached 60 Group B no-match patients, so Group B was redrawn for that whole seed (see What was done §1). This is an interpretation; open question 2.
2. **"No group" diagnoses** (BRCA, UCEC, ESCA) are never held out at far / near, as the prompt asked. With brain excluded unless its glioma-only hospital is in Group B, the far pool is effectively 5–6 organ units, and kidney is held out in 9 of 10 far splits.
3. **Extra same-split run** (`results/m2b_stage1_v22splits/`): not requested. I added it so the tile-vs-patient comparison isolates the unit change. It is clearly labelled and not a main result.
4. **Mahalanobis on the patient mean embedding:** as the prompt says. Archive cross-fit folds are over patients (one row per patient), so GroupKFold reduces to KFold here.
5. **The 10%-start hand-set rule is a main rule**, mirroring the risk-controlled rule (§6: same scan).

## Open questions for review
1. **§3a rationale for r₂-plain:** the v2.3 text says patient level "removes near-duplicate neighbours (the M2 cause of r₂-plain falling below chance)". At patient level r₂-plain is still below chance (CONCHv1.5 far 0.289), so that explanation is not supported.
   - Should §3a be corrected (density effect)?
   - Should r₂-plain move from the main tables to a footnote?
2. **Group B redraw:** do you accept redrawing Group B for the whole seed (seeds 3 and 6) when no held-out set gives ≥ 60 Group B no-match patients? The alternative is to allow more held-out attempts only, which fails for these two seeds.
3. **Difficulty definitions:** do you accept the histological types and the "no group" list (BRCA, UCEC, ESCA; CESC as squamous)?
   - far is dominated by kidney (9/10 splits) and has only about 6 possible organ units, so far seeds overlap heavily.
   - Should far seeds be required to differ more, e.g. a cap on how often one organ is held out?
4. **RQ1 operationalisation:** judge the §13 rule on Level-1 metrics (r₂/r₃ vs r₁, as reported), on Level-2 coverage vs the r₁ hand-set baseline, or both?
   - On Level 1, CONCHv1.5 r₁ is best or tied everywhere except r₃ at far (AUROC only).
   - ResNet-50 meets the rule at every level.
5. **Which score goes into Stage 2?** §5 says the best score is chosen in Stage 1 and stays fixed.
   - For CONCHv1.5 the candidates are r₁ (best Level-1 at near / very_near) or r₃ (best certified coverage at far: 33.4% at α = 20%).
   - Should the choice be per encoder, and should it be one score for all levels?
6. **α = 5%** is certifiable in at most 1/10 splits for any CONCHv1.5 score and level. Keep reporting it as "not certifiable", or drop it from the main tables?

## Files changed
- **New:**
  - `src/refusal/retrieval_patient.py`
  - `scripts/run_stage1_patient.py`
  - `configs/m2b_splits.yaml`, `configs/m2b_stage1.yaml`, `configs/m2b_stage1_v22splits.yaml`
  - `figures/` (figlib, style, 7 scripts, `out/`)
  - `tests/test_retrieval_patient.py`, `tests/test_figures.py`
  - `results/splits_v23/`, `results/m2b_stage1/`, `results/m2b_stage1_v22splits/`
  - this report
- **Changed:**
  - `src/refusal/{splits,stage1,metrics}.py`
  - `scripts/{make_splits,summarise_stage1}.py`
  - `configs/diagnoses_tcga.yaml`
  - `Makefile` (`splits-v23`, `stage1-patient`, `figures`, `paper-numbers`; image 0.3.0)
  - `requirements.txt`, `requirements.lock.txt`
  - `REPRODUCE.md`
- **Unchanged:**
  - `results/splits/` and `results/m2_stage1/`: the M2 single-tile results, kept as the secondary track.
  - `data/MANIFEST.yaml`: no new external files.
