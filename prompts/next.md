# Next instructions: M6 — replication package and journal readiness

All experiments are finished (M5 closed, `94762a6`). M6 changes **no result**: every number in `figures/out/paper_numbers.json` and every per-query file must stay byte-identical (assert it). Target journal: *Journal of Imaging Informatics in Medicine* (Springer; collection "Recent Advances in Digital and Computational Pathology"; double-blind review; Word manuscript; EPS/TIFF figures, Arial/Helvetica lettering, widths 84 or 174 mm; references numbered in citation order; LLM use must be described in Methods). Guidelines: https://rd.springer.com/journal/10278/submission-guidelines

## Step 0: pending small tasks (from the previous prompt)
1. `figures/fig_method.py` (five schematics, no data) and `figures/fig_presentation.py` (six simplified result figures for the recorded talk; previewed outside Docker) are uncommitted. Check every quantity in `fig_presentation.py` against the paper figure/table it simplifies and every statement in `fig_method.py` against the methodology; add both to `figures/make_all.py` (before `paper_numbers.py`); run `make figures` in Docker; check identical regeneration and the hard-coded-number guard; commit: "Figures: method schematics and presentation figures".
2. Delete the stray git-ignored files `data/tmp_pres_bundle.tar.gz` and `data/tmp_next_md_before_M6.md` (ask me if deletion is blocked).

## Step 1: what a replicator gets (release package; prepare, do NOT upload)
Follow the licence rules already in `README.md` (gated-model embeddings are NOT redistributed; TCGA-derived files are CC-BY-NC-SA-4.0).
- **In the repository (already, check completeness):** split files, per-query results, summary tables, thresholds, selection lists, configs, every figure script and its outputs with sidecars.
- **Archive for Zenodo (prepare locally under `release/`, git-ignored):** ResNet-50 embeddings (PathoROB patient track and M5 mosaics), anything else whose licence allows redistribution; a `MANIFEST.sha256` and a `release/README.md` (contents, licences, how each file is used, which replication level needs it). Report sizes. For CONCHv1.5 / UNI2-h / Virchow2 / TITAN state clearly that a replicator requests access on Hugging Face and re-extracts (commands, time, hardware, cost).
- Draft Zenodo metadata (title, description, licence, keywords) in `release/zenodo_metadata.md`. **Stop before any upload; I upload it myself.**

## Step 2: one-page "Quick start" at the top of REPRODUCE.md
Keep the per-milestone sections below as reference. The quick start gives, for each level: prerequisites, exact copy-paste commands (`make` targets that exist), runtime and hardware, what is downloaded, expected outputs, and the numbers to compare with a tolerance:
- **Level 1 — figures and tables (CPU, minutes):** clone → build image → `make reproduce-figures` → byte-identical `figures/out/` and `paper_numbers.json` (or a script that diffs them and prints PASS/FAIL).
- **Level 2 — all experiments from embeddings (CPU, hours):** ResNet-50 from the release archive; gated encoders after access + `make extract-full` (GPU); `make reproduce-experiments` reruns Stages 1–3, M7, vault and M5 Phase 4 from embeddings and compares key numbers (tolerance stated; note any nondeterminism).
- **Level 3 — feature check (GPU):** re-extract a 10–20-slide / few-hundred-tile sample per encoder (and TITAN on a few slides) and compare with the released / original embeddings (cosine ≥ 0.999 or the documented tolerance).
- **M5 from raw slides (optional, ~1.3 TB, rented GPU ~$6, ~20 h):** point to the M5 section and `cloud/README.md`.
- A table **"every paper figure and table → script → input files → replication level"**.
Implement any missing `make` target (`reproduce-figures`, `reproduce-experiments`, `verify-figures`) as thin wrappers over existing scripts.

## Step 3: fresh-clone test (the real check)
In a temporary folder: fresh clone of the pushed repo, build the image, run Level 1 completely and Level 2 for at least ResNet-50 (all stages) and one gated encoder on one level if its embeddings are available locally (pointing the features dir at the existing local copy, documented as such). Run a Level 3 sample on the laptop GPU (ResNet-50 and CONCHv1.5, a few hundred tiles). Record runtimes and every step that only worked because of local state; fix it.

## Step 4: journal figures (no number changes)
- Add `figures/style_journal.mplstyle`: Arial-compatible sans font available in the Docker image (install a metric-compatible font such as Liberation Sans if Arial is absent; record it), widths 84 mm (single) or 174 mm (double), text ≥ 7 pt, contrast ≥ 4.5:1.
- `make figures-journal` writes `figures/out/journal/<name>.eps` and `.tif` (600 dpi, RGB) for the figures that go in the paper (I will confirm the final list; start with: study design schematic, risk–coverage (Stage 1), pooled guarantee, RQ2 ΔAUROC, RQ3 decisions, vault certified coverage, M5 cross-track / coverage). Sidecars as usual; captions start "Fig. N".
- Assert the input hashes in the sidecars equal those of the normal figures.

## Step 5: anonymised copy for double-blind review
A script `scripts/make_anonymous_copy.py` that builds `release/anonymous/` (git-ignored): the repository without names, usernames, emails, institution, supervisor, GitHub URL, commit author lines, and the `.claude/` folder; it prints every replaced string and checks none remains (grep). Do not push or upload it.

## Step 6: statements for the paper (drafts for me to edit)
Write `docs/paper_statements.md`:
- **Data availability** (TCGA via GDC, PathoROB via Hugging Face, what is released where, what needs access requests).
- **Code availability** (repository, licence to be chosen — propose one, e.g. MIT for code; release archive DOI placeholder).
- **Use of AI tools (for Methods, as the journal requires):** the analysis code was written and run by Claude Code (Anthropic) under the author's instructions and review, with every milestone reviewed against a pre-registered methodology, an automated reviewer agent, unit tests and the replication checks; Claude also assisted with planning and drafting text; the author checked all content. Keep it factual; list model/tool names and how outputs were verified.
- **Ethics:** public, de-identified data; no patient contact; (I will check whether the university requires an exemption statement).
- **Competing interests / funding:** none (I will confirm).
- **CLAIM 2024 checklist** draft (`docs/claim_checklist.md`): each item → manuscript section or "not applicable" with a reason, filled from the methodology and reports.

## Finish
Reviewer subagent (replication items 16–20 and 22 in full), `reports/M6_replication.md` (what a replicator does, runtimes, fresh-clone findings, sizes, open questions), commit, push, stop.
