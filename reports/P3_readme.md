# P3 — README.md as the replication landing page

**Date:** 2026-12-11 · Docs only: no code, config, result, figure or table changed; `docs/release/` and `release/`
untouched.

## 0. Tag
The annotated tag `course-submission-2026-12-10` was created on `ee16661` ("State of the repository at the CSC689 course
submission") and pushed. `git ls-remote` shows the tag object `8bf144f`, which points to `ee16661`.

## 1. What moved where
| Old README content | New place |
|---|---|
| Title, one-line subtitle, author line | Title and a one-paragraph summary; authors in "Paper and citation" (with a BibTeX block for the repository and the data DOI) |
| Pointers to the methodology, concepts, milestones, M5 Phase 1 review, CLAUDE.md, prompts, reports, REPRODUCE, MANIFEST | "Where things are" table, and the development note (CLAUDE.md, prompts, milestones, reviewer, reports). The M5 Phase 1 review stays reachable from `reports/M5_tcga_slides.md` and the methodology |
| "Workflow" (Claude Code reads `prompts/next.md` ...) | Rewritten as the transparency note "How this project was developed" (last section), matching `docs/paper_statements.md` (code written and run by Claude Code under the first author's written instructions and review; reviewer agent; author reviews each report) |
| "Replication levels" (3 lines) | "Replicate in three levels": setup plus a 4-row table (level 1; level 2 ResNet-50; level 2 statistics; level 3 ResNet-50 / CONCHv1.5), then a pointer to `REPRODUCE.md` |
| "Licences and attribution" | Same content, tidied. The release list (split files, per-query results, embeddings) is folded into the data-files bullet and the "Data and model access" table |
| (new) | "Requirements" and "Data and model access" |

Length: 118 lines (limit about 150).

## 2. Checks
- **Make targets:** every target in the README exists in the `Makefile`: `build`, `test`, `reproduce-figures`, `release-unpack`, `download-pathorob`, `reproduce-experiments`, `reproduce-statistics`, `check-sample`, `extract-full`, `download-clinical`.
- **Paths:** every path in the README exists in the repository: `docs/methodology.md`, `docs/deviations.md`, `docs/replication_index.md`, `docs/concepts.md`, `docs/claim_checklist.md`, `results/`, `figures/`, `paper/`, `configs/`, `src/`, `scripts/`, `tests/`, `cloud/`, `reports/`, `REPRODUCE.md`, `data/MANIFEST.yaml`, `LICENSE`, `CLAUDE.md`, `prompts/next.md`, `docs/milestones.md`, `.claude/agents/methodology-reviewer.md`, `docs/paper_statements.md`, `results/demographics/`, `results/m1_pathorob_subset/subset_tiles.csv`.
- **Numbers, all from `REPRODUCE.md` "Quick start (M6)" or committed outputs:**

  | README value | Source |
  |---|---|
  | 2,022 patients; 23 sites (19 hospitals + 4 brokers) | `figures/out/table_demographics.csv` (Hospitals 23); `results/splits_v23/*.csv` (23 sites, 4 brokers) |
  | 1,243 patients, 94 hospitals | `figures/out/table_demographics.csv`, M5 row |
  | Level 1: ~8 min; `PASS: 687/687` | REPRODUCE.md quick start |
  | Level 2: unpack 1.5 min, ~70 min; 1.5 GB archive; PathoROB 1.9 GB; 704/704, largest absolute difference 0 | REPRODUCE.md quick start |
  | Statistics: 3.4 min; `PASS: 11/11` | REPRODUCE.md quick start |
  | Level 3: 300 tiles, 17 s / 7 min; min cosine 0.99999988 / 0.99999976 | REPRODUCE.md; `results/m6_check_*_n300/check.json` |
  | Re-extracting ResNet-50 takes ~1.5 min | REPRODUCE.md quick start |
  | ~10 GB disk; laptop specification | REPRODUCE.md "Prerequisites" and quick start |
  | TRIDENT commit `bdeeb74` | old README (unchanged) |
  | `MahmoodLab/TITAN` | `configs/m5.yaml` line 71 |

  The prompt said "23 hospitals". The README says "23 tissue source sites, i.e. 19 hospitals and 4 tissue brokers", because brokers are not hospitals (methodology §2).
- **No new result claims:** the summary states the question, data and encoders only, with no result.
- **`make test`:** 239 passed.
- **`make anonymous-copy`** (at the README commit):
  - `PASS: 34 identifying strings searched (case-insensitive, also inside gzip files); 0 left in release/anonymous`
  - `PASS: commit hashes (length >= 7, 189 commits of git rev-list --all): 0 left`
  - The anonymised README shows `[author] and [supervisor]`, `url = {[repository URL]}`, `git clone [repository URL] && cd [repository]` and `[DOI]`.
  - The copy was not pushed or uploaded.

## Questions
1. Does the BibTeX key `ahmad_watfa_2026_no_match` suit you? In the anonymised copy it becomes `[author]_[supervisor]_2026_no_match`, which is harmless but not valid BibTeX.
2. The M5 Phase 1 review (`docs/m5_phase1_review.md`) is no longer linked from the README. Add it back to "Where things are"?
