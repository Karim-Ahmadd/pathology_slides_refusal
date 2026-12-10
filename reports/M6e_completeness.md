# M6e — protocol completeness (three late metrics and a deviations register)

**Date:** 2026-12-10 · **Commits:** `dd2dc16` (code and results), `b60b22b` (review fixes), `305c2f2` (results regenerated), final
commit "M6e: late metrics (selective F1, diagnosis breakdown, operating point) and deviations register" · **Machine:**
laptop, CPU only (Docker `pathorefusal:0.3.1`)

Everything new here is a **late addition (M6e), planned in methodology §12/§13 but not computed before; computed after
all other results were known.** No existing result changed: every committed file under `results/` and `figures/out/`
is byte-identical, and only new files were added.

## What was done
- **PI answers applied:**
  - Camelyon: one row in the register (A4).
  - Zenodo: the record stays a **draft until the paper is accepted** and is published on acceptance. This is now stated in the release README, `zenodo_metadata.md`, the quick start, `docs/paper_statements.md`, `README.md` and `data/MANIFEST.yaml`. The release was rebuilt; the four archives are byte-identical to the M6 build.
  - The supervisor's role stays [to confirm].
  - `Claude outputs/` is in `.gitignore`; the folder was not deleted.
- **Three late metrics.** `src/refusal/late_metrics.py` holds the pure functions; `scripts/late_metrics.py` and `configs/m6e_late_metrics.yaml` write `results/m6e_late_metrics/`; `figures/table_late_metrics.py` writes `figures/out/late_*`.
  - **Inputs:** only the committed per-query files, with no retrieval and no new split.
  - **Datasets:** the PathoROB study (v2.3; Stage 1 seen, Stage 2 unseen), the vault, M5 Track M and M5 Track T.
  - **Coverage:** all encoders, levels and sites, for each encoder's primary score plus ctrl_r1r3 and c_r1r3_lcs where they exist.
  - **Bootstrap:** Poisson(1) per patient, seed 2026, 1,000 replicates, shared across seeds, encoders and scores.
  1. **Selective macro-F1 at 80% coverage (§12).** The 20% lowest-scoring test queries are refused. Then the true-label macro-F1 of the top-5 vote is computed over the answered match queries and set next to the no-refusal F1 on the same match queries.
     - The group of tied scores at the cut is answered fractionally: these are the expected counts under random tie order (see Deviations).
  2. **Breakdown by diagnosis and rarity (§13).** Descriptive, with no test; cells with fewer than 10 patients are suppressed.
     - Per held-out diagnosis: the refusal rate at the frozen risk-controlled threshold (α = 10% and 20%) and the mean percentile score rank.
     - Per archive diagnosis: the false-refusal rate and the vote error.
     - Rarity terciles of the cohort patient count.
  3. **Operating point at the frozen threshold (§12).** FPIR is the share of no-match queries answered; FNIR is the share of match queries refused or answered with a wrong vote.
- **Deviations register:** `docs/deviations.md`.
  - A: 13 items planned but not computed before M6e.
  - B: 21 items computed but easy to miss.
  - C: 13 post hoc analyses and post-result amendments.
- **Methodology:** one dated v2.21 entry pointing to the register; nothing else in the file changed.
- **Plumbing:** `make late-metrics`, `figures/make_all.py`, the replication index, the REPRODUCE M6e section and level-2 row, and tests.

## Commands run
```
make late-metrics            # python scripts/late_metrics.py --config configs/m6e_late_metrics.yaml   (~1 min CPU)
make figures                 # + figures/table_late_metrics.py
make figures-journal ; python scripts/verify_figures.py
make test ; make release ; make anonymous-copy
```

## Key numbers (from `results/m6e_late_metrics/`, `figures/out/late_*`)
**1. Selective macro-F1, PathoROB study, primary score (`late_selective_f1`).** Refusing the lowest-scoring 20% raises
the macro-F1 of the answered match queries in every cell, by a small amount:

| Encoder (score) | Seen sites: no refusal → 80% coverage (far / near / very near) | Unseen sites (far / near / very near) |
|---|---|---|
| CONCHv1.5 (r₁) | 0.730→0.741 / 0.783→0.791 / 0.779→0.792 | 0.695→0.711 / 0.758→0.771 / 0.772→0.792 |
| ResNet-50 (r₃) | 0.501→0.526 / 0.562→0.596 / 0.515→0.549 | 0.382→0.399 / 0.437→0.463 / 0.380→0.400 |
| UNI2-h (r₁) | 0.741→0.742 / 0.834→0.840 / 0.813→0.829 | 0.704→0.717 / 0.791→0.800 / 0.761→0.783 |
| Virchow2 (r₃) | 0.710→0.739 / 0.802→0.829 / 0.785→0.823 | 0.695→0.738 / 0.754→0.799 / 0.754→0.794 |

- **Study gains:** +0.001 to +0.044; the CI of the gain excludes 0 in 17 of 24 cells. The CONCHv1.5 CIs include 0 at every level and site.
- **The combined scores gain more:**
  - vault: ctrl_r1r3 +0.006 to +0.051, CI > 0 in 22/24 cells; c_r1r3_lcs +0.017 to +0.049, CI > 0 in 24/24.
  - M5 Track M: c_r1r3_lcs CI > 0 in 24/24 cells.
  - TITAN's r₁: −0.001 to +0.011, CI > 0 in 1 of 6 cells.
- **Cross-check:** the no-refusal F1 equals the committed `top5_macro_f1_true_labels` in every study cell.

**2. Operating point at the frozen risk-controlled threshold, study (`late_operating_point`).**
- **FPIR stays low:** ≤ 0.7% at α = 10% and ≤ 7.5% at α = 20%, at both sites.
- **FNIR is high:**
  - α = 10%: 79–100%.
  - α = 20%: 44–100% (seen), 53–100% (unseen).
  - Lowest at α = 20%: UNI2-h near, 43.6% seen and 54.9% unseen.
- **Where FNIR is 100%:** every cell of ResNet-50 at α = 10%, Virchow2 at α = 10%, and UNI2-h very near at α = 10%. These cells have no certified seed, and an uncertified seed refuses everything.
- **Vault, α = 20%:** the combined scores lower FNIR. The mean over cells (seen sites) is 0.82 for the primary score, 0.65 for ctrl_r1r3 and 0.59 for c_r1r3_lcs, at FPIR ≤ 12.7%.
- **FPIR was not new:** it equals the `fpir` already in the Stage 1 / Stage 2 summaries in all 48 study cells, and the certified-seed counts match too. Only FNIR at the frozen threshold is new.

**3. Breakdown (`late_breakdown_{far,near,very_near}`, α = 20%, primary scores).**
- **Hidden stratification by rarity.** The vote error of match queries rises sharply for rare diagnoses, and more at unseen sites:

  | Site | Mean vote error over the 12 encoder × level cells: common / middle / rare tercile |
  |---|---|
  | Seen | 17.5% / 23.4% / 38.4% |
  | Unseen | 21.3% / 33.0% / 58.0% |

  Example, CONCHv1.5 far: rare 41% (seen) and 67% (unseen) vs common 14% and 17%.
- **No-match refusal is near 100%** for almost every held-out diagnosis, mostly because uncertified seeds refuse everything.
- **The score rank is more informative.** For CONCHv1.5 and UNI2-h, gliomas held out at far rank lowest (mean rank 0.04–0.10, refused first). For CONCHv1.5, kidney renal clear cell and bladder carcinoma rank near the middle (0.4–0.56), so they would be answered first at looser thresholds.
- **Suppression:** 56 no-match and 320 match diagnosis cells (all datasets) are suppressed (< 10 patients); no rarity cell is.

**4. Register highlights (`docs/deviations.md`).**
- **Not done:**
  - the Camelyon check (features extracted at M1, no reported result uses them);
  - CHIME (no access);
  - CONCHv1.5 at 224 px;
  - the combined repair run (no label-free repair worked);
  - **r₄ and CN on M5** (A12: planned as descriptive in v2.11 D3, never computed, never dropped by an amendment);
  - the simulation of the v2.3 10% scan start (A8; the simulation predates v2.3).
- **Easy to miss:**
  - the Mahalanobis far-OOD gate has the highest AUROC at **far** for every encoder (B5);
  - TC did not replicate on M5 (0/12, B4);
  - RQ2 degradation is 32/48 by the primary rule but 7/48 under the hospital-cluster bootstrap (B9);
  - H6: no pair is significant after Holm (smallest Holm p 0.072, B11);
  - the M5 sensitivity sets change 4 RQ2 flags and 1 confirmatory cell (B13).

## Checks
- **Tests:** 235 passed. The new hand-computed tests cover:
  - the selective mask and exact coverage, with fractional ties and bootstrap weights;
  - selective F1 (2/3 vs 0.5), with an order-free tie (5/11);
  - weighted macro-F1 = duplicated rows;
  - FPIR 1/2 and FNIR 2/3;
  - percentile ranks, terciles and seed summaries;
  - the number guard for the new table script.
- **Level 1 after M6e:** `PASS: 687/687 committed files reproduced (503 outputs byte-identical, 184 sidecars with identical inputs)` (659 earlier files + 28 new). No file committed before M6e changed: the reviewer confirmed `git diff --name-status 9802578 dd2dc16 -- results figures/out` shows only additions.
- **Late metrics:** rerunning `make late-metrics` gives byte-identical CSVs.
- **`make release`:** the 4 tar archives are byte-identical to M6 (same SHA-256); `make release-unpack` verifies all 8 entries.
- **`make anonymous-copy`:** both PASS lines (25 identifying strings, 0 left; commit hashes, 0 left).
- **Reviewer (methodology-reviewer):**
  - It recomputed by hand the per-seed values for CONCHv1.5 far seeds 0 and 1 and ResNet-50 unseen near seed 3. Every one matched exactly, as did the seed means of FPIR and F1 against the summaries.
  - No query label enters a refusal score.
  - **Blocking, fixed:**
    - (1) The 80% cut broke ties by file order, i.e. by patient ID (TCGA barcode → hospital → diagnosis). This biased the r₃ cells: ResNet-50 seen far 0.540 → 0.526 with order-free ties (reviewer's random-tie estimate 0.525). Fixed by fractional answering of the tie group, and regenerated. Only the selective-F1 files changed; the operating point and breakdown were unaffected.
    - (2) Register B13 was incomplete (4 RQ2 flags change on the M5 sensitivity sets); fixed.
    - (3) r₄ / CN on M5 was missing from the register; added as A12.
  - **Non-blocking, fixed:**
    - stale Zenodo lines in the quick start and README;
    - the hard-coded seed count in a caption;
    - register wording (B2 secondary (a), B7, B21 mosaic + CONCH 0.656, A13 release timing);
    - provenance: the final results were rerun after the code commit (`git_dirty: false`).
  - **Not done:**
    - tests for the aggregation helpers in `scripts/late_metrics.py`. They are covered indirectly: the exact matches with the summaries above check the same code paths.
    - a certified-seeds-only breakdown (question 3 below).

## Deviations from the methodology (and why)
- **The three metrics are late:** planned in §12 / §13 and computed only after every other result was known. They are labelled as such everywhere and are not used in any decision.
- **Selective F1 under ties:** §12 says "refuse the 20% lowest-scoring queries" and does not define ties. I used the expected value under random tie order (fractional answering of the tied group at the cut, coverage exactly 80%). With few distinct values (r₃: 6), any fixed order would select diagnoses systematically. **Confirmed by the PI (M6f).**
- **Main breakdown at α = 20%:** at α = 10% most seeds are uncertified, so nearly every no-match query is refused. α = 10% is in the CSVs.

## Open questions for review
1. **Selective F1 ties:** keep the expected-value rule (fractional tie group, exact 80%)? The alternative is threshold semantics: answer the whole tie group and report the actual coverage.
2. **r₄ and CN on M5 (A12):** compute them now as a descriptive late addition (CPU, from the M5 per-query inputs; needs a new run of the M5 score code), or record them as not done?
3. **Breakdown:** add a certified-seeds-only version? Uncertified seeds refuse everything, so pooled refusal rates are about 100% almost everywhere. The score rank column is the informative one.
4. **Paper:** should the rarity result (rare diagnoses: about 2–3× the vote error of common ones, worse at unseen sites) and the Mahalanobis-gate result at far (B5) enter the main text or the limitations?
5. The supervisor's role in the AI-use statement is still [to confirm].

## Files changed
- **New:**
  - code: `src/refusal/late_metrics.py`, `scripts/late_metrics.py`, `figures/table_late_metrics.py`;
  - config and tests: `configs/m6e_late_metrics.yaml`, `tests/test_late_metrics.py`;
  - outputs: `results/m6e_late_metrics/`, `figures/out/late_*`;
  - documents: `docs/deviations.md`, this report.
- **Modified:**
  - `docs/methodology.md` (v2.21 line only), `docs/paper_statements.md`, `docs/release/{README.md,zenodo_metadata.md}`;
  - `REPRODUCE.md`, `README.md`, `data/MANIFEST.yaml`, `.gitignore`, `Makefile`;
  - `figures/make_all.py`, `scripts/replication_index.py`, `docs/replication_index.md`;
  - `tests/test_figures.py`, `prompts/next.md`.

## M6f — PI answers to M6e and the supervisor's name (2026-12-10)

No result changed.

**PI answers, recorded in `docs/deviations.md`:**
- **Selective-F1 ties:** the expected-value rule stays (fractional tie group, exactly 80% coverage). Recorded in A1 and in "Deviations" above.
- **r₄ and CN on M5 (A12):** not done and not computed, because both failed in M7 and were descriptive only.
- **Certified-seeds-only breakdown:** not needed, because the score-rank column is the informative one (A2).
- **Main text:** the rarity result (A2) and the Mahalanobis far-gate result (B5).

**Supervisor's name.** Every "Mohamad" became "Mohamed" (Mohamed K. Watfa) in `CLAUDE.md`, `README.md`, `docs/paper_statements.md`, `docs/release/README.md`, `docs/release/zenodo_metadata.md` and `reports/M6_replication.md` (name only).
- `prompts/next.md` keeps the old spelling, because it quotes it as the thing to replace.
- The anonymiser now lists both spellings: "Mohamed" and "Mohamad", each alone, with "K.", with "Dr.", and in the reversed "Watfa, Mohamed K." / "Watfa, Mohamad K." forms. The leftover search covers all 31 strings. A test checks both spellings.

**Release (`make release`).**
- The four tar archives are byte-identical (same SHA-256 as M6).
- Three small files changed against the M6e build. The author replaces them in the Zenodo draft:

  | File | Bytes |
  |---|---|
  | `README.md` | 5,126 |
  | `zenodo_metadata.md` | 3,339 |
  | `MANIFEST.sha256` | 694 |

- `CONTENTS.sha256` and `SIZES.md` are unchanged. The manifest verifies all 8 entries.

**Checks.**
- `make test`: 236 passed.
- Level 1: `PASS: 687/687 committed files reproduced (503 outputs byte-identical, 184 sidecars with identical inputs)`.
- `make anonymous-copy` at `125f1e6`:
  - `PASS: 31 identifying strings ... 0 left`
  - `PASS: commit hashes (... 181 commits ...): 0 left`
  - An independent search of the copy, including inside gzip files, finds 0 files with "Mohamed", "Mohamad" or "Watfa".
