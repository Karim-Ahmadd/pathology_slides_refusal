# Next instructions: P3 — make README.md the replication landing page (docs only, no result changes)

`README.md` is the first page a replicator sees on GitHub (https://github.com/Karim-Ahmadd/pathology_slides_refusal). Today it opens with the development workflow (Claude Code, prompts, milestones) and only points to `REPRODUCE.md` in one line. Rewrite it so that a reader who has only the paper can replicate the work from the README alone, with `REPRODUCE.md` as the detailed reference. Do not change any code, config, result, figure or table. Do not touch `docs/release/` or `release/`.

## 0. First: tag the submitted state
Before any change, tag the current commit (`ee16661`, the state submitted to the course on 2026-12-10) as an annotated tag `course-submission-2026-12-10` with the message "State of the repository at the CSC689 course submission", and push the tag. Never move or delete this tag.

## 1. New structure of README.md (in this order)
1. **Title and one-paragraph summary.** Paper title; the question (can pathology case search refuse when the diagnosis is not in the archive, and does that survive a change of hospital); data (PathoROB-TCGA, 2,022 patients / 23 hospitals; independent TCGA whole-slide set, 1,243 patients / 94 hospitals); encoders (CONCHv1.5, UNI2-h, Virchow2, ResNet-50; TITAN in M5). Take every number from the committed outputs, not from memory.
2. **Paper and citation.** Authors: Karim Ahmad and Mohamed K. Watfa. Status: "manuscript under review". A BibTeX block for this repository/software (no journal name, no DOI of the paper), plus the data DOI "https://doi.org/10.5281/zenodo.25027591 (reserved; published on acceptance)".
3. **Replicate in three levels (quick start).** Setup (`git clone`, `make build`, `make test`), then a compact table with one row per level: what it checks, the command(s), runtime and hardware, downloads, expected PASS line. Copy commands, runtimes and expected outputs exactly from the "Quick start (M6)" section of `REPRODUCE.md`; keep the README table shorter (main rows only: Level 1, Level 2 ResNet-50, Level 2 statistics, Level 3 ResNet-50 / CONCHv1.5). End with "Full details, gated encoders, M5 from raw slides and Windows notes: `REPRODUCE.md`."
4. **Requirements.** Docker; NVIDIA GPU only for level 3 / extraction; GNU make (Windows: WSL2 or Git Bash, see `REPRODUCE.md`); Hugging Face access for gated encoders with `HF_TOKEN` in a git-ignored `.env` (never committed).
5. **Data and model access.** PathoROB (Hugging Face, checksums pinned in `data/MANIFEST.yaml`); TCGA clinical data (GDC open access); release archive with ResNet-50 embeddings (Zenodo DOI above; until publication, re-extract with the commands in `REPRODUCE.md`); gated weights are never redistributed (request access: `MahmoodLab/conchv1_5`, `MahmoodLab/UNI2-h`, `paige-ai/Virchow2`, TITAN).
6. **Where things are.** Short table: `docs/methodology.md` (single source of truth, versioned), `docs/deviations.md` (all changes to the plan), `docs/replication_index.md` (every figure/table → script → inputs), `results/`, `figures/`, `paper/` (assets for the manuscript), `configs/`, `src/`, `scripts/`, `tests/`, `cloud/` (M5 GPU rental tooling), `reports/` (one report per milestone), `docs/claim_checklist.md` (CLAIM).
7. **Licences and attribution.** Keep the current section as it is (MIT for code; CC-BY-NC-SA-4.0 for TCGA-derived data; PathoROB, TRIDENT, model weights, Tolkach ESCA), only tidy the wording.
8. **How this project was developed (last section).** Move the development material here, rewritten as a transparency note, not as instructions: the code, tests and figure scripts were written by an AI coding agent (Claude Code) under the author's supervision; the agent followed fixed rules in `CLAUDE.md` (no leakage, nothing fitted on test data, figures and numbers only from committed results) and the milestone instructions in `prompts/` (current: `prompts/next.md`); each milestone was checked by a reviewer subagent (`.claude/agents/methodology-reviewer.md`) and by the author, and is documented in `reports/`; `docs/milestones.md` lists the milestones. Match the AI-use wording in `docs/paper_statements.md`; do not claim more or less than it says.

## 2. Rules
- Every command in the README must exist as a `make` target (check against the `Makefile`) and every path must exist in the repository. Every number must equal the value in `REPRODUCE.md` or the committed outputs.
- No new claims about results beyond the one-paragraph summary; no hype words.
- Keep it under about 150 lines.
- `make anonymous-copy` must still end with its two PASS lines (the README goes into the anonymised copy; the anonymiser must still remove names, the institution, the repository URL and the DOI). Do not push or upload the anonymised copy.
- `make test` must pass.

## 3. Report, commit, push
Write `reports/P3_readme.md` (what moved where; the command/path/number checks with their results; anonymiser output). Commit as "P3: README as the replication landing page" and push. Then stop.
