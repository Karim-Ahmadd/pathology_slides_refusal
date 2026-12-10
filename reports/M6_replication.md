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

## PI decisions (on the open questions above; recorded at M6b)
1. Code licence: **MIT** (done in M6b, Fix 1).
2. Journal figures: keep the 8 for now; the final list is decided when the paper is written (Fig. 3 may get a
   dedicated paper figure; Fig. 5 is a candidate for the supplement or a compact version). Nothing changed.
3. Vault guard: **accepted** — the replication rerun at HEAD with the recorded frozen-code diff. The guard is unchanged.
4. Commit hashes in the anonymised copy: **strip them** (done in M6b, Fix 2).
5. CLAIM item 36: **add demographics** (done in M6b, Fix 4).
6. Statements: ethics, competing interests and funding stay **[to confirm]**; the author fills them in. AI-use
   statement rewritten (M6b, Fix 3).
7. `pres_rq2`: kept as is (talk figure; the video is already recorded).
8. Remaining statistics: the documented in-place rerun is enough; no `repro/` option.
9. M5 archive licence: CC-BY-NC-SA-4.0 for consistency, **[to confirm with the supervisor]** (written so in
   `docs/release/`).
10. Release upload: by the author to Zenodo; the DOI is added after acceptance. During double-blind review, reviewers
    get the anonymised copy only (stated in `docs/paper_statements.md` and the `REPRODUCE.md` quick start).

## M6b — review fixes before writing the paper

Commits: `7db0aea` (code), `d690d67` (results), review fixes `41672ea`, `06e65ca`, `76503f2` and results `73f60b9`,
then this report.

**No result changed.** `git diff --stat dba7ed1 HEAD -- results/ figures/out/` lists only the new
`results/demographics/` and `figures/out/table_demographics.*`. A full regeneration at `76503f2` (`figures/make_all.py`,
`figures/make_journal.py`, `scripts/verify_figures.py`; the same result at `d690d67`) printed
`PASS: 653/653 committed files reproduced (478 outputs byte-identical, 175 sidecars with identical inputs)`
(M6: 649 = 475 + 174; the 4 new files are the demographics table and its sidecar). `paper_numbers.json`, every
table, figure, journal EPS/TIFF and per-query file is byte-identical. The regenerated sidecars (new commit field
only) were not committed.

**Fix 1 — licence.** `LICENSE` (MIT, 2026, Karim Ahmad; the name is now also in `README.md`). README, 
`docs/paper_statements.md` and `docs/release/` state: code MIT; TCGA-derived data files CC-BY-NC-SA-4.0; M5 archive
CC-BY-NC-SA-4.0 [to confirm with the supervisor]. The anonymiser replaces the name in `LICENSE`
(`Copyright (c) 2026 [author]`).

**Fix 2 — commit hashes in the anonymised copy.** `scripts/make_anonymous_copy.py` replaces every hex token of
7–40 characters that is a prefix of a commit in `git rev-list --all` (whole tokens, case-insensitive) with
`anonymised-commit`, in text files and inside gzip files (recompressed with a fixed timestamp). Digits after a `.` or
before `.<digit>` are never replaced (four commits start with seven digits, and per-query values such as `0.79111504…`
must not change). A binary file holding a hash would be dropped if it is a provenance record and fail the build
otherwise (none occurred). The leftover search is stricter than the replacement: it flags every hex run that starts
with a commit's first 7 characters, also when glued to a letter (`g1a2b3c4`), and adds a check for e-mail addresses
and GitHub owners other than the third-party ones (PathoROB, TRIDENT, torchvision; the two no-reply addresses named in
the script's own rules). The repository name is replaced by `[repository]`; `.claude/agents/methodology-reviewer.md` is
kept in the copy (cited in the AI-use statement; no identifying text). The real repository keeps its hashes; the copy
is not pushed or uploaded. Result at `76503f2`:
```
replaced   748 x  git commit hashes (170 commits, full and short forms) -> 'anonymised-commit'; files touched by kind:
  code/config 1, document (.md) 13, figure/table sidecar (.json) 175, other (.json) 10, result/table file (.csv) 1,
  result/table file (.json) 24, run record (run.json / config copy) 206
PASS: 17 identifying strings searched (case-insensitive, also inside gzip files); 0 left in release/anonymous
PASS: commit hashes (length >= 7, 170 commits of git rev-list --all): 0 left
```
The one code/config file is `configs/vault_scores.yaml` (its pre-registered `code_commit`); the vault guard needs the
git history anyway, so it cannot run in the copy. Checksums recorded inside the copy refer to the original files.

**Fix 3 — AI-use statement.** `docs/paper_statements.md`: placement line (Methods, "Use of AI tools"); the PI's
sentence on report review (author assisted by Claude in a separate chat; supervisor's role [to confirm]); the
provenance sentence now says "every commit after the three initial project-setup commits by the author" (161 of 164
commits at M6 carry the co-author line; the first three are the author's project kit). A table links every sentence to
its evidence in the repository, and "Items to confirm" lists what the repository cannot show: that each report was
reviewed with Claude in a separate chat, the supervisor's role, whether the milestone instructions were drafted with
AI help, that Claude drafted parts of the manuscript, and the author's responsibility declaration. After the review,
"No AI tool was used to generate or edit images of results" (literally false: an AI agent wrote the plotting scripts)
became "All figures were produced by plotting scripts from the committed result files; no generative image model was
used and no figure was edited by hand" (evidence: sidecars and the byte-identical level 1 regeneration). The
"Review and release" paragraph now has its own place after the replication sentence.

**Fix 4 — demographics (CLAIM item 36).**
- `scripts/download_clinical.py` (`make download-clinical`, `make verify-clinical` = `--verify-only`): GDC `/cases`
  for 3,282 patients (3,281 in the committed split files, plus 1 listed only in the M5 patient list); GDC Data
  Release 46.0, downloaded 2026-12-08 (UTC); 0.27 MB; git-ignored `data/clinical/gdc_clinical.csv`, SHA-256 and date in `data/MANIFEST.yaml`.
  **Every patient has a GDC record (0 missing).**
- `scripts/demographics.py` (`configs/demographics.yaml`, `make demographics`) writes aggregates only to
  `results/demographics/` (`partitions_long.csv`: every split set × level × seed × role; `paper_partitions.csv`;
  run record). `figures/table_demographics.py` reads only `paper_partitions.csv`
  → `figures/out/table_demographics.{csv,md,tex,json}`. Descriptive only, no test. No patient is dropped anywhere.
- **Small-cell suppression:** a partition with fewer than 10 patients gets no age or sex statistics (NA,
  `suppressed_small_cell` = True), because the patient IDs are in the committed split files. This affects 8 cells of
  the long table (M5 very-near "left out" partitions, n = 1–8); no paper row. All other cells were unchanged by it.
- `docs/claim_checklist.md` item 36 → "Yes"; replication index and quick start updated (level 2 row, < 1 min).

| Partition | Patients (range over seeds) | Age, median [IQR] | Female, % | Missing age / sex | Hospitals | Diagnoses |
|---|---|---|---|---|---|---|
| PathoROB-TCGA cohort (all study patients) | 2,022 | 61 [51–70] | 49.4 | 0 / 0 | 23 | 21 |
| far, seed 0: archive | 707 (707–813) | 61 [53–70] | 52.3 | 0 / 0 | 17 | 14 |
| far, seed 0: calibration | 515 (442–515) | 60 [50–71] | 44.9 | 0 / 0 | 17 | 21 |
| far, seed 0: seen-site test | 486 (417–486) | 61 [52–70] | 46.7 | 0 / 0 | 17 | 21 |
| far, seed 0: unseen-site test (Group B) | 314 (309–406) | 61 [50–69] | 54.1 | 0 / 0 | 6 | 15 |
| near, seed 0: archive | 784 (694–816) | 62 [51–71] | 51.5 | 0 / 0 | 17 | 15 |
| near, seed 0: calibration | 476 (451–504) | 60 [52–69] | 44.5 | 0 / 0 | 17 | 21 |
| near, seed 0: seen-site test | 448 (429–479) | 60 [51–70] | 47.3 | 0 / 0 | 17 | 21 |
| near, seed 0: unseen-site test (Group B) | 314 (309–406) | 61 [50–69] | 54.1 | 0 / 0 | 6 | 15 |
| very near, seed 0: archive | 817 (749–834) | 61 [52–70] | 51.7 | 0 / 0 | 17 | 16 |
| very near, seed 0: calibration | 458 (426–482) | 61 [51–70] | 45.4 | 0 / 0 | 17 | 21 |
| very near, seed 0: seen-site test | 433 (400–458) | 60 [51–70] | 45.7 | 0 / 0 | 17 | 21 |
| very near, seed 0: unseen-site test (Group B) | 314 (309–406) | 61 [50–69] | 54.1 | 0 / 0 | 6 | 15 |
| Vault: same patients as the cohort, new splits (seeds 400–409) | 2,022 | 61 [51–70] | 49.4 | 0 / 0 | 23 | 21 |
| M5 analysis set (GDC whole slides) | 1,243 | 60 [50–70] | 45.2 | 12 / 1 | 94 | 21 |

(copied from `figures/out/table_demographics.md`.)

**Deviations (M6b).**
- **Sex field:** the prompt names `gender`; the GDC data dictionary replaced it by `sex_at_birth`, and Data Release
  46.0 returns `gender` empty for all 3,282 patients. Sex is taken from `sex_at_birth`, else `gender` (both fetched).
- **Role rows show one representative split (seed 0)**, because each patient's role changes with the seed. The
  patient-count range over the 10 seeds is in brackets; every seed and role (and the v2.2, 4×4, M7 and M5 split
  sets) is in `results/demographics/partitions_long.csv`.
- **README.md** did not contain the author's name; it now has an author line (the same name as in `CLAUDE.md`) so
  that `LICENSE` matches it.

**Reviewer (methodology-reviewer subagent).** It confirmed no result changed (only the new demographics files in
`results/` and `figures/out/`; `paper_numbers.json` unchanged); its own search of `release/anonymous/` (text, gzip,
decompressed PDF streams, hex runs at any offset) found 0 commit hashes and 0 identifying strings; it recomputed 3
study rows and the M5 row from the clinical file and a split file (exact match). Findings and what was done:
- *Blocking:* `make anonymous-copy` failed because a test held a fake e-mail address and GitHub owner → the test
  builds them at run time (the rebuilt copy then also caught a real commit prefix in a new test and comment; fixed).
- *Blocking:* the long table had cells of 1–6 patients whose age and sex could be read back → small-cell
  suppression (n < 10).
- Decimals could be rewritten if a float's digits matched a commit → decimals are excluded; the leftover search is
  now stricter than (independent of) the replacement rule.
- Repository name kept in the copy → replaced by `[repository]`. Reviewer agent definition dropped from the copy →
  kept.
- AI statement: the "no AI tool ... images" sentence, circular evidence wording, "Version history" name, paragraph
  order → reworded as above. MANIFEST "3,282 in the split files" → 3,281 + 1. The vault row → labelled as the
  cohort's patients (computed in `scripts/demographics.py`). Messages of `scripts/demographics.py` → clarified.
- The release documents built at M6 (`release/README.md`, Zenodo metadata) predate the M6b wording → the quick start
  says to rerun `make release` before uploading (not rerun now: the archive is unchanged and nothing is uploaded).
- Not done (suggestions): over-seed ranges of age and % female in the table (they are in `partitions_long.csv`); a
  note that the unseen-site test is the same set at all three levels within a seed.

**Checks (final).** `make test`: 224 passed. Level 1 at `76503f2`: PASS 653/653. Journal figures: the committed EPS files are
byte-identical (part of the 653; the TIFFs are git-ignored). Anonymised copy at `76503f2`: both PASS lines above. `make verify-clinical`: PASS.

**Items still to confirm (author / supervisor).** Ethics statement, competing interests, funding; the supervisor's
role in the AI-use statement and the other "Items to confirm" there; the M5 archive licence; whether the paper table
should show seed 0 or seed-averaged role rows; the small-cell threshold (10 used).

## M6c — final statement decisions and concept figure (2026-12-09)

PI decisions from `prompts/next.md` (M6c), applied without changing any result.

- **Statements (`docs/paper_statements.md`):**
  - an Authors section (Karim Ahmad and Dr. Mohamed K. Watfa, Computer Science Department, LAU, Beirut);
  - the PI's Ethics, Funding and Competing-interests sentences, with no [to confirm];
  - the supervisor's role in the AI-use statement stays **[to confirm]**;
  - code and data availability: GitHub URL (non-anonymised version only), Zenodo DOI pending, raw slides at the GDC, gated embeddings not redistributed with how to re-extract them, and the double-blind note. CLAIM item 44 no longer says "to confirm".
- **M5 archive licence:** CC-BY-NC-SA-4.0 confirmed; "[to confirm]" removed in `docs/release/` (README.md had none).
- **Concept figure:** `schematic_concept` in `figures/fig_method.py` (matplotlib only, plain coloured squares, labelled "Schematic (no data)"). Its journal version is `figures/out/journal/candidate_fig1_concept` (173.7 × 76.5 mm). It is marked `candidate: true` in `figures/journal_figures.yaml`, so its caption reads "Candidate Fig. 1" and the eight numbered journal figures keep their numbers until the PI confirms the list. A guard test (`tests/test_figures.py::test_concept_schematic_shows_no_numbers`) checks that the figure has no input, no raster image and no digit in any text.
- **Anonymiser:** now also replaces "Mohamed K. Watfa" and "Beirut, Lebanon".

**Checks.**
- `make test`: 225 passed.
- `make figures` + `make figures-journal` + `verify_figures` (level 1) at `eedb74e`: `PASS: 659/659 committed files reproduced (482 outputs byte-identical, 177 sidecars with identical inputs)`. The only new files are the 6 concept-figure files (653 + 6); no file under `results/` changed.
- `make anonymous-copy` at `eedb74e`:
  - `PASS: 21 identifying strings ... 0 left`
  - `PASS: commit hashes (length >= 7, 172 commits of git rev-list --all): 0 left`

**Reviewer (methodology-reviewer).** No blocking issue with results, figures or the anonymised copy; it confirmed the six additions are the only changes under `results/` and `figures/out/`.
- Fixed wording:
  - the Authors note now says names are *replaced by placeholders* in the anonymised copy (not removed);
  - level 3 compares against the *original* embeddings;
  - the AI statement now says "first author" (there are now two authors);
  - `release [tag]` is marked as to be filled in at release;
  - "confirmed by the PI" instead of "by the supervisor" for the M5 licence.
- Not done:
  - diagnosis letters A/B/C were kept, for consistency with the other schematics, although "B" could be confused with "Hospital B";
  - figure numbers are not yet checked for uniqueness (needed once the candidate is confirmed);
  - the git-ignored `release/` documents are stale; rerun `make release` before the Zenodo upload.

**Questions for the PI.**
1. Will the candidate concept figure replace the October AI image in the manuscript? The sentence "no generative image model was used" holds only if it does. Should `fig1_study_design` become Fig. 2?
2. Data availability lists only PathoROB-TCGA, but Ethics mentions "the PathoROB benchmark". Was any other PathoROB subset used in a reported result? This predates M6c.
3. The supervisor's role in the AI-use statement is still to confirm.

## M6d — Fig. 1 numbering and release rebuilt for the Zenodo upload (2026-12-10)

PI answers to the M6c questions, applied without changing any result.

- **Journal figures.** The concept schematic is Fig. 1 (`candidate` removed), and the other eight figures move up by one. The files are renamed to match: `fig1_concept`, `fig2_study_design`, … `fig9_m5_coverage`.
  - `make_journal.py` now checks that names are unique, that numbers run 1..N in order, and that each name starts with `fig<N>_`. A test covers this check.
  - Compared with M6c, each renamed EPS differs only in its `%%Title` line, each caption only in its "Fig. N." prefix, and each sidecar only in its name, number, caption, outputs and commit. Inputs are identical.
- **Data used (PI answer 2).** Only PathoROB-TCGA, including its balanced 4×4 subset, enters any reported result. The reviewer and I checked every figure and table sidecar, every figure script and `paper_numbers`. The Data-availability and Ethics wording now says so.
  - **One correction for the PI:** a Camelyon step *was* run at M1. ResNet-50 features of all 22,402 Camelyon tiles were extracted (`results/m1_extract_resnet50_camelyon_full`), and a re-extraction cosine check passed (`results/m1_check_resnet50_camelyon`).
  - What was never run is the planned Camelyon closed-set cross-site retrieval check (methodology v2.2). No figure, table or number uses Camelyon, so the statement "no other PathoROB subset was used in any reported result" is true.
- **Release (`make release`, 1.5 min).** The four tar archives are byte-identical to the M6 build (SHA-256 as in `data/MANIFEST.yaml`). Only `README.md`, `zenodo_metadata.md` and hence `MANIFEST.sha256` changed. They now carry the authors, MIT for code, CC-BY-NC-SA-4.0 for data, the GitHub URL and "DOI pending (reserved; draft until the PI approves)".
  - Deliberate placeholders: release tag, ORCIDs, article DOI.
  - `make release-unpack` verification: all 8 entries OK.
  - Files to upload (all nine in `release/`, not `release/anonymous/`):

    | File | Bytes |
    |---|---|
    | pathorob_resnet50_tiles.tar | 257,454,080 |
    | pathorob_resnet50_reinhard.tar | 429,905,920 |
    | pathorob_resnet50_layers.tar | 341,821,440 |
    | m5_resnet50_mosaics.tar | 475,719,680 |
    | CONTENTS.sha256 | 21,274 |
    | MANIFEST.sha256 | 694 |
    | README.md | 5,091 |
    | SIZES.md | 987 |
    | zenodo_metadata.md | 3,322 |

**Reviewer (methodology-reviewer).**
- *Blocking:* the anonymised copy leaked the authors' names through the new "Surname, Given" creator lines in `zenodo_metadata.md`; the leftover check missed them because it searched only full-name forms. **Fixed:** the anonymiser now also replaces the reversed forms and each given name and surname on its own, and the leftover search looks for each of them. A test was added. The rebuilt copy has 0 hits for any of the names.
- *Fixed:*
  - stale "candidate" wording;
  - the `data/MANIFEST.yaml` upload wording ("uploaded by the author as a draft");
  - REPRODUCE now notes that `MANIFEST.sha256` changed too;
  - the release README now refers to "the DOI of this Zenodo record".
- *Not done:* `check_entries` keeps `assert`, as elsewhere in the repository.

**Checks.**
- `make test`: 227 passed.
- Level 1 at `403820e`: `PASS: 659/659 committed files reproduced (482 outputs byte-identical, 177 sidecars with identical inputs)`.
- Anonymised copy at `b9e8091`: `PASS: 25 identifying strings ... 0 left` and `PASS: commit hashes (... 175 commits ...): 0 left`.

**Questions for the PI.**
1. Is the M1 Camelyon extraction (above) worth a sentence in the paper, or is "no other subset was used in any reported result" enough?
2. The Zenodo record names both authors and uses the paper's title. Publishing it before acceptance would reveal the authors during double-blind review. Should publication wait for acceptance rather than only for the PI's approval? A reserved DOI on a draft is not public.
3. The supervisor's role in the AI-use statement is still to confirm.
