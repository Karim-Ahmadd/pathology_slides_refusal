# M6 — Replication package and journal readiness

**Date:** 2026-12-08 · **Commits:** `e088b37` … (this report's commit) · **Machine:** laptop (Intel Core i7-11800H,
Docker Desktop VM 7.6 GB RAM, RTX 3050 Ti 4 GB); no rental

M6 changes no result. Every figure, table, `paper_numbers.json` and per-query file is byte-identical to M5's; the
only changed outputs are sidecars (the commit that ran the script, and one input hash explained under "Fresh-clone
findings", item 1).

## What a replicator does

| Level | Commands | Runtime (measured, fresh clone) | Downloads | Result in the fresh clone |
|---|---|---|---|---|
| Setup | `git clone …`, `make build`, `make test` | clone 3.5 min (462 MB); image build 7–21 min once the base image is cached; tests 0.5 min | base image ~4 GB, pinned packages | 213 tests pass; installed packages equal `requirements.lock.txt` |
| 1: figures and tables | `make reproduce-figures` | 7.7 min, CPU | none | **PASS 649/649**: 475 outputs byte-identical (figures, tables, journal EPS, paper numbers), 174 sidecars identical apart from the run commit |
| 2: experiments, ResNet-50 | `make release-unpack`, `make download-pathorob`, `make reproduce-experiments ENCODERS=resnet50` | unpack 1.5 min; rerun ~70 min, CPU | release 1.50 GB; PathoROB 1.9 GB | **PASS 704/704** files over 10 steps (Stages 1–3, v2.2-split and tile checks, 4×4 design, M7 dev/eval, vault, M5 Track M); largest absolute difference **0** |
| 2: statistics | `make reproduce-statistics` (Stage 1 summary, M7 decision, vault decision rerun from the committed per-query files) | 3.4 min, CPU | none | **PASS 11/11**, largest absolute difference 0 |
| 2: gated encoder, one level | `make reproduce-experiments ENCODERS=conch_v15 LEVELS=far STEPS="stage1 stage2 stage3 m7_dev m7_eval"` | 8.7 min, CPU | weights + re-extraction (here: the local CONCHv1.5 embeddings, mounted read-only into the clone) | **PASS 146/146**, largest absolute difference 0 |
| 3: feature check | `make check-sample ENCODER=resnet50` / `ENCODER=conch_v15` (300 random tiles, seed 0) | 17 s / 7.0 min, laptop GPU | weights (here: the local Hugging Face cache, offline) | **passed**: min cosine 0.99999988 (ResNet-50 vs the released embeddings) / 0.99999976 (CONCHv1.5 vs the original embeddings) |
| 3: TITAN | the M5 "Track T code check" | ~10 min, CPU | TITAN weights and demo features | documented, not rerun in M6 (M5: min cosine 0.9999993) |

## What was done

**Step 0 (pending tasks).**
- `figures/fig_method.py` (five schematics) and `figures/fig_presentation.py` (six talk figures) reviewed and added to
  `make_all.py` before `paper_numbers.py`. Fixes:
  - the design schematic hard-coded "1,243 new patients, 94 hospitals" (data numbers in a schematic): removed;
  - the RQ2 x-labels used a no-op `.replace('r', 'r')` instead of the score names, and the RQ1 title typed "r₁":
    both now come from `SCORE_NAMES`;
  - the M5 talk figure's TITAN layer bar is labelled "pre-specified extension, not a confirmation" (as in the paper).
- Every quantity in `fig_presentation.py` was checked against the paper output it simplifies: RQ1 points and the
  "answer everything" risk against the Stage 1 summary; the pooled guarantee uses `table_rq1_guarantee`'s own
  function; RQ2 ΔAUROC and cluster CIs equal `stage2_main_rq2_sensitivity` (e.g. CONCHv1.5 far −0.018 [−0.109,
  0.057]); the RQ3 verdict counts equal `m3_rq3` under the same patient/cluster policy as `tables_stage3`; the
  coverage bars read the same `scores.csv` columns as `table_vault` / `table_m5`. Schematic statements were checked
  against methodology §3–§6, §9, §10, §15c.
- Guard tests: the presentation decimals are layout only (listed); the schematics read no data and contain no counts.
- The two stray git-ignored files in `data/` were deleted.

**Step 1 (release package, not uploaded).**
- `make release` (`scripts/make_release.py`) writes four deterministic tars to the git-ignored `release/` (rebuilding
  gives the same SHA-256s):

  | Archive | Files | Size |
  |---|---|---|
  | `pathorob_resnet50_tiles.tar` | 62 | 257.5 MB |
  | `pathorob_resnet50_reinhard.tar` | 115 | 429.9 MB |
  | `pathorob_resnet50_layers.tar` | 4 | 341.8 MB |
  | `m5_resnet50_mosaics.tar` | 5 | 475.7 MB |
  | total | 186 | 1.50 GB |

  plus `MANIFEST.sha256`, `CONTENTS.sha256` (every member), `SIZES.md`, `README.md` and `zenodo_metadata.md` (sources
  committed in `docs/release/`). An assertion refuses any CONCHv1.5 / UNI2-h / Virchow2 / TITAN path.
- `make release-unpack` verifies both checksum lists and extracts into `features/`.
- Not released: Camelyon ResNet-50 embeddings (the Camelyon check was never run in the study) and every gated-model
  embedding. `docs/release/README.md` gives the access requests and the re-extraction commands, times and costs.

**Step 2 (quick start).** The top of `REPRODUCE.md` now has a one-page quick start: per level the prerequisites,
commands, measured runtimes, downloads and expected PASS lines with tolerances. New `make` targets (thin wrappers over
scripts): `reproduce-figures`, `verify-figures`, `reproduce-experiments`, `release`, `release-unpack`,
`figures-journal`, `anonymous-copy`, `check-sample`. `docs/replication_index.md` (generated from the sidecars) maps
every figure and table to its script, inputs and the level 2 step that regenerates them.

**Step 3 (fresh clone).** See the table above and "Fresh-clone findings".

**Step 4 (journal figures).** `make figures-journal` writes EPS (TrueType embedded, no timestamps) and 600-dpi RGB
TIFF (LZW) for the eight starting figures to `figures/out/journal/`:

| Fig. | Source figure | Size (mm) | Text raised to 7 pt | Text darkened for 4.5:1 |
|---|---|---|---|---|
| 1 | `schematic_design` | 173.7 × 72.2 | 6 | 1 |
| 2 | `risk_coverage_patient_v23_conch_v15` | 173.6 × 89.2 | 0 | 0 |
| 3 | `pres_rq1_guarantee` (pooled guarantee; no paper figure existed) | 173.7 × 84.7 | 0 | 0 |
| 4 | `m3_h6` (RQ2 ΔAUROC, hospital-cluster CIs) | 173.7 × 75.7 | 0 | 0 |
| 5 | `stage3_gap_closed` (RQ3) | 169.6 × 233.1 (page height limits the width) | 52 | 0 |
| 6 | `vault_certified` | 173.8 × 64.1 | 24 | 0 |
| 7 | `m5_fig_cross_track` | 173.6 × 119.3 | 18 | 6 |
| 8 | `m5_fig_coverage` | 173.6 × 115.5 | 30 | 0 |

- Lettering: Liberation Sans (metric-compatible with Arial; `fonts-liberation 1:1.07.4-11`, added to the image),
  DejaVu Sans as per-glyph fallback for the subscripts r₁–r₃ that Liberation Sans lacks.
- Each journal figure is drawn by its source script, unchanged, with the style, `save_figure` and `save_table`
  swapped; the sidecar's input hashes are asserted equal to the normal figure's. Figure-level titles are dropped (the
  caption carries them); draft captions ("Fig. N. …", no result numbers) are in `figures/journal_figures.yaml` and
  next to each figure (`.txt`). Reruns are byte-identical.

**Step 5 (anonymised copy).** `make anonymous-copy` builds `release/anonymous/` (311 MB, 5,953 files) from `git
archive HEAD` without `.claude/`, replacing the author, supervisor, course and institution names, every git author /
committer name and email (read from git at run time, so no email is written into the repository), the GitHub owner and
URL, and removing commit author lines. It prints each replacement (emails masked) and then searches every file —
text, binary and decompressed gzip — for every string: PASS, 0 left. Not pushed or uploaded.

**Step 6 (statements).** `docs/paper_statements.md` (data and code availability, use of AI tools, ethics, competing
interests, funding; items to confirm are marked) and `docs/claim_checklist.md` (all 44 CLAIM 2024 items with answer,
manuscript section and source; item titles taken from the published update, Tejani et al., Radiol Artif Intell
2024;6(4):e240300).

## Fresh-clone findings (things that worked only because of local state, and the fixes)

1. **CRLF checkout of `configs/m5.yaml` on the original machine.** The repository's `eol=lf` rule postdates that
   checkout, so 23 working files had CRLF endings (git shows them unmodified). One of them is an input of two figure
   sidecars (`m5_closed_set`, `m5_fig_closed_set`), which therefore recorded a hash nobody else could reproduce. Fixed:
   the 23 files were re-checked out (no content change), and the two sidecars now record the committed file's hash.
   No figure or table content changed.
2. **An unpinned transitive dependency.** A no-cache rebuild of image 0.3.0 installed `cloudpickle 3.1.3` (via
   joblib) instead of the locked 3.1.2. Fixed in image **0.3.1**: `pip install … -c requirements.lock.txt`; the
   installed packages now equal the lock exactly. All figures and numbers are byte-identical on 0.3.1.
3. **The vault rerun is refused at HEAD.** `run_vault.py` refuses to run when its frozen code changed since the
   pre-registered `code_commit` (`d9e7547`). M5 later changed `src/refusal/splits.py` (the v2.19 option, off by
   default, asserted not to change any earlier split) and added `src/refusal/wsi.py`. This blocks any rerun of the
   vault, even on the original machine. For the replication rerun only, the derived config in `repro/configs/` points
   the check at HEAD and records the changed files; the outputs equal the committed vault run (64/64 files for
   ResNet-50). The study config and the guard itself are unchanged. (Open question 3.)
4. **The oracle centring script writes only under `results/`.** It cannot be redirected to `repro/`, so it is not a
   level 2 step; the quick start says to rerun it with `make oracle-centring` in a clean clone and compare with
   `git diff`.
5. **`make figures` clears `figures/out/`, journal folder included:** `reproduce-figures` now also rebuilds the
   journal figures before verifying.
6. **No level reran the statistics** (reviewer finding B1): level 1 reads the committed bootstrap / test / decision
   files, and level 2 compared only per-query files. Fixed for the Stage 1 summary, the M7 decision and the vault
   decision (`make reproduce-statistics`, PASS 11/11 in the fresh clone). The other statistics scripts (RQ2, RQ2 post
   hoc, RQ3, H6, cluster-pooled, M5 statistics) write only into `results/`; the quick start says to rerun their make
   targets in a clean clone and compare with `git diff`. Not run in M6 (M5 statistics alone take ~2 h).
7. **The level 2 ResNet-50 run was not one uninterrupted command**: it ran in three pieces (stopped by the removed
   oracle step, then by the vault guard, item 3). No study code changed between the pieces, and a final compare-only
   run at `af8a19c` gives 704/704. The "~70 min" is the sum of the pieces.
8. **Recorded, not fixed:** the level 2 runs mounted the local PathoROB copy (checksums re-verified by
   `download-pathorob --verify-only`), and the gated-encoder and level 3 runs mounted the local CONCHv1.5 embeddings
   (read-only) and the local weight cache (offline). A replicator downloads or re-extracts these instead.
   The image was built from the clone with Docker's layer cache; the no-cache rebuild is item 2.

## Key numbers

| Item | Value |
|---|---|
| Results changed | none (`paper_numbers.json`, every table, figure and per-query file byte-identical) |
| Level 1, fresh clone | PASS 649/649 (475 byte-identical, 174 sidecars), 7.7 min |
| Level 2, ResNet-50, all steps | PASS 704/704, largest absolute difference 0, ~70 min |
| Level 2, CONCHv1.5 far | PASS 146/146, largest absolute difference 0, 8.7 min |
| Level 3 (300 tiles) | ResNet-50 min cosine 0.99999988 (17 s); CONCHv1.5 0.99999976 (7.0 min) |
| Release archive | 1.50 GB, 4 tars, 186 files, deterministic |
| Anonymised copy | 311 MB, 5,953 files, 0 identifying strings left |
| Journal figures | 8, 174 mm (Fig. 5: 169.6 × 233.1 mm), EPS + 600-dpi TIFF |
| Level 2 statistics | PASS 11/11, largest absolute difference 0, 3.4 min |
| Tests | 219 passed (main repo); 213 in the fresh clone before the review fixes |

## Checks
- `pytest`: 219 passed in the main repo; 213 passed in the fresh clone before the review fixes. New tests:
  - guard tests for the schematics and the presentation figures;
  - the journal contrast and minimum-size rule;
  - `tests/test_m6.py`: the release allow-list refuses gated embeddings, the comparison functions (tolerance, NaN,
    columns, rows), a partial rerun cannot PASS, the anonymiser's replacement and leftover search, and the
    replication index is current.
- Evidence committed: `results/m6_level2/` (comparison tables of the three level 2 runs) and
  `results/m6_check_{resnet50,conch_v15}_n300/` (level 3).
- **Reviewer subagent** (replication items 16–20 and 22 in full):
  - Verdict: no result changed (`results/` identical; only sidecar commits and the two m5 sidecars' CRLF hash, whose
    new value equals the committed blob's SHA-256); level 1 PASS 649/649 and level 2 PASS 704/704 rerun by the
    reviewer in the fresh clone; release, journal figures and anonymised copy pass; the vault replication rerun at
    HEAD is acceptable and honestly documented.
  - Blocking findings, fixed: B1, no level reran the statistics (item 6 above); B2, the AI-use statement called the
    reviewer agent "read-only", but it has a shell (reworded).
  - Other findings fixed:
    - the methodology statement now says some amendments followed earlier-stage results;
    - "1,260 selected, 1,243 analysed";
    - licence reason for the M5 archive (from GDC directly, not PathoROB; PI to confirm);
    - "earlier layers" in the layer-consensus schematic and the Zenodo text (for ResNet-50 one consensus layer,
      layer4, is deeper than the search layer, layer3);
    - a partial rerun can no longer PASS (committed files not regenerated fail, as does a step with nothing compared);
    - the vault rerun's frozen-code record also goes into `repro/comparison.json`;
    - release: allow-list instead of a deny-list, and `MANIFEST.sha256` also covers the README, sizes and contents
      files;
    - `fonts-liberation` pinned to `1:1.07.4-11`;
    - anonymiser: no email local part shorter than 4 characters as a replacement key; docstring corrected;
    - quick start: release marked "DOI pending" with what level 2 needs until then; vault equality limited to
      ResNet-50; the evidence files listed;
    - a staleness test for `docs/replication_index.md`.
  - Not changed: `pres_rq2` (talk figure) shows hospital-cluster CIs for all four encoders, also for CONCHv1.5 and
    ResNet-50 whose pre-registered RQ3 primary is the patient bootstrap; the figure title says so (open question 7).

## Deviations (and why)
- Fig. 3 (pooled guarantee) uses the presentation figure `pres_rq1_guarantee`: the paper had no figure of the pooled
  check, and this one plots `table_rq1_guarantee`'s own computation. A dedicated paper figure can replace it.
- Image tag 0.3.1 (was 0.3.0) because the image content changed (fonts, lock constraint). Older REPRODUCE sections keep
  their historical tags; `explore/` stays on 0.3.0 (frozen sandbox).

## Open questions for the PI
1. **Code licence:** MIT is proposed in `docs/paper_statements.md`; no `LICENSE` file was added yet.
2. **Final journal figure list and captions** (`figures/journal_figures.yaml`), in particular Fig. 3 and whether
   Fig. 5 (a full-page figure) should be split.
3. **Vault guard:** accept the replication rerun at HEAD with the recorded frozen-code diff, or should the guard
   accept a declared list of later, result-neutral changes?
4. **Commit hashes in the anonymised copy:** sidecars and run records contain git commit hashes that identify the
   public repository if looked up. Strip them for review, or keep them (the copy's file contents are otherwise
   anonymous)?
5. **CLAIM item 36 (demographics):** add age/sex per partition from TCGA clinical data, or answer "partly"?
6. Ethics exemption, competing interests and funding statements are marked **[to confirm]**; also the model name in
   the AI-use statement ("Claude Opus 5.5", as in every co-author line).
7. **Talk figure `pres_rq2`:** hospital-cluster CIs for all encoders (labelled). Keep, or show the patient bootstrap
   for CONCHv1.5 and ResNet-50?
8. **Remaining statistics:** should RQ2 / RQ3 / H6 / cluster-pooled / M5 statistics get a `repro/` rerun too (needs
   an output option in those study scripts), or is the documented in-place rerun enough?
9. **Licence of the M5 archive** (`m5_resnet50_mosaics.tar`, from GDC slides directly): CC-BY-NC-SA-4.0 for
   consistency, or another licence?
10. **Release upload:** the archive is built and checksummed in `release/` (1.50 GB); the Zenodo upload and DOI are
    yours. Until then level 2 for ResNet-50 needs re-extraction (quick start).

## Files changed
- **Figures:** `figures/fig_method.py`, `figures/fig_presentation.py`, `figures/make_all.py`, `figures/make_journal.py`,
  `figures/journal_figures.yaml`, `figures/style_journal.mplstyle`; outputs in `figures/out/` (new schematics,
  presentation figures, `journal/`).
- **Results (evidence):** `results/m6_level2/`, `results/m6_check_{resnet50,conch_v15}_n300/`.
- **Scripts:** `scripts/make_release.py`, `scripts/verify_figures.py`, `scripts/reproduce_experiments.py`,
  `scripts/make_anonymous_copy.py`, `scripts/replication_index.py`.
- **Environment:** `Dockerfile` (0.3.1), `Makefile`, `.gitignore` (`/release/`, `/repro/`).
- **Docs:** `REPRODUCE.md` (quick start), `docs/release/`, `docs/replication_index.md`, `docs/paper_statements.md`,
  `docs/claim_checklist.md`, `data/MANIFEST.yaml` (release archives, font).
- **Tests:** `tests/test_figures.py`, `tests/test_m6.py`.
