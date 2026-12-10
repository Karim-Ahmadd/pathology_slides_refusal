# Statements for the paper (drafts for the author to edit)

Target journal: *Journal of Imaging Informatics in Medicine* (Springer; double-blind review). In the anonymised
submission, replace the repository URL and DOI with "[anonymised for review]" (`scripts/make_anonymous_copy.py`
produces the anonymised code copy). Items marked **[to confirm]** need the author's or the university's input.

## Authors

Karim Ahmad and Dr. Mohamed K. Watfa (supervisor, co-author),
Computer Science Department, Lebanese American University (LAU), Beirut, Lebanon.
(Names, institution and location are replaced by placeholders in the anonymised copy.)

## Data availability

All images used in this study are public and de-identified.
- **PathoROB-TCGA** tiles (Kömen et al. 2026; Hugging Face `bifold-pathomics/PathoROB-tcga`, revision `6e1dbd43`,
  CC-BY-NC-SA-4.0) were used for the main study (Stages 1–3, including the confound-free check on PathoROB's balanced
  TCGA 4×4 subset), the post-study score evaluation and the vault splits. No other PathoROB subset (Camelyon,
  Tolkach ESCA) was used in any reported result.
- **TCGA diagnostic whole-slide images** of further patients (1,260 selected, 1,243 analysed) were obtained from
  the NCI Genomic Data Commons (GDC Data Release 46.0; open access) for the independent M5 confirmation; the
  raw slides remain publicly available at the GDC (https://portal.gdc.cancer.gov), and the selection list with GDC
  file identifiers is part of the code repository.
- **TITAN slide-level inputs:** the publicly released TRIDENT CONCHv1.5 patch features of TCGA (Mahmood Lab) were used
  where available; the remaining slides were processed with the same pinned TRIDENT version.

Released with this paper:
- in the code repository: every split file, per-query result file, threshold, summary table, the M5 selection list,
  all configuration files, and every figure and table together with the script that generated it;
- in a data archive on Zenodo (https://doi.org/10.5281/zenodo.25027591 (reserved; published on acceptance); uploaded by the author; CC-BY-NC-SA-4.0, the licence of the
  TCGA-derived data it comes from, for the PathoROB-derived and the M5 files alike): the ResNet-50 embeddings needed
  to rerun all experiments for ResNet-50 on a CPU.

Embeddings of the gated foundation models (CONCHv1.5, UNI2-h, Virchow2, TITAN; CC-BY-NC-ND-4.0) are not
redistributed, because their licences do not allow it. Readers can request access to the model weights on Hugging
Face (each model's gated page) and re-extract the embeddings with the provided commands (`make extract-*` targets
for the tiles; the `cloud/` scripts for the M5 whole slides); `REPRODUCE.md` gives the time, hardware and cost of
each step, and level 3 checks re-extracted embeddings against the original embeddings (the released ones for ResNet-50).

## Code availability

The code is available on GitHub at https://github.com/Karim-Ahmadd/pathology_slides_refusal (release `[tag]` **[to fill in at release]**;
this URL appears only in the non-anonymised version) under the **MIT licence**
(`LICENSE`). The MIT licence covers the code only; the data, the third-party model code and the weights keep their
own terms — TCGA-derived data files (split files, per-query results, embeddings) CC-BY-NC-SA-4.0; TRIDENT and the
gated weights CC-BY-NC-ND-4.0.

Everything runs in a Docker image with pinned
versions (base image by digest, every Python package pinned). `REPRODUCE.md` describes three replication levels:
(1) regenerating every figure and table from the released result files, (2) rerunning the experiments from
embeddings, and (3) re-extracting a feature sample to check the embeddings.

**Review and release:** in the double-blind JIIM submission, the GitHub and Zenodo links are replaced by the
anonymised copy until acceptance (`make anonymous-copy`: names, institution, repository name and URL, and git commit
hashes removed). The author uploaded the data archive to Zenodo as a draft: https://doi.org/10.5281/zenodo.25027591 (reserved; published on acceptance).

## Use of AI tools (for the Methods section)

Place: Materials and Methods, subsection 'Use of AI tools' (JIIM requires LLM use to be described in Methods;
copy-editing is exempt).

The analysis code of this study was written and run by an AI coding agent, Claude Code (Anthropic; model Claude Opus
5.5), working under the first author's written instructions and review. The study was organised in milestones. For each
milestone the first author gave written instructions; the agent implemented them, ran the unit tests and acceptance checks,
wrote a milestone report and stopped; the first author reviewed each report, assisted by Claude (Anthropic) in a separate
chat session, before the next milestone. The supervisor was consulted on key decisions **[to confirm: the
supervisor's actual role; the author will ask him]**.
The following safeguards applied to all AI-generated code and results:
- **Pre-registered methodology:** a written methodology (`docs/methodology.md`) fixed the data splits, scores,
  threshold rules, metrics, statistical tests and decision rules before the corresponding results existed; every
  change was recorded as a dated, versioned amendment. Some amendments followed results of an earlier stage (for
  example, the switch from tile to patient queries after the first Stage 1 results); each says so, and post hoc
  analyses are labelled as such.
- **Automated reviewer:** after every milestone a separate reviewer agent (a Claude Code subagent instructed to find
  problems and not to change code; tools: file reading, search and a shell) checked the code, splits and results
  against the methodology (data leakage, use of test data, frozen thresholds, statistics); its findings were fixed or
  reported to the first author.
- **Unit tests:** every metric and selection rule is tested on small hand-computed examples (for instance
  Clopper–Pearson bounds, AUROC, and the threshold scan); split independence is enforced by assertions in the code.
- **Replication checks:** every figure, table and number in the paper is generated by a script from the committed
  result files; a fresh clone of the repository regenerates them byte-identically; the experiments rerun from
  embeddings reproduce the committed per-query results, and the Stage 1, M7 and vault statistics rerun from those
  files reproduce the committed ones (`REPRODUCE.md`; the remaining statistics scripts are rerun in place).
- **Provenance:** every run records its configuration and git commit; every commit after the three initial
  project-setup commits by the first author is marked as co-authored by the agent.

Claude also assisted with planning and with drafting text (reports, documentation and parts of this manuscript). The
authors checked all content and take responsibility for it. All figures were produced by plotting scripts from the
committed result files; no generative image model was used and no figure was edited by hand.

### Checked against the repository (M6b)
| Sentence | Evidence in the repository |
|---|---|
| Code written and run by Claude Code, model Claude Opus 5.5 | all commits except the first three end with `Co-Authored-By: Claude Opus 5.5` (161 of 164 at M6; `git log`) |
| Organised in milestones; instructions; implement, test, report, stop | `docs/milestones.md`; `prompts/next.md` and its git history; `reports/M0`–`M7`, `V1` |
| Pre-registered methodology with dated, versioned amendments; post hoc labelled | `docs/methodology.md` "Version history" (v1, v2, v2.1 … v2.20) and its "Amendment" blocks |
| Reviewer agent after every milestone (tools: reading, search, shell) | `.claude/agents/methodology-reviewer.md` (kept in the anonymised copy); a reviewer section in all 12 milestone reports |
| Unit tests on hand-computed examples; split assertions | `tests/` (`make test`); `src/refusal/splits.py` |
| Replication checks | `REPRODUCE.md`; `reports/M6_replication.md`; `results/m6_level2/` |
| Every run records config and commit | `results/<run_id>/run.json` and `config_*.yaml` |
| Agent commits marked as co-authored | `git log`: only the first three commits (author's project kit) lack the line |
| Figures produced by plotting scripts; no generative image model; no hand editing | every figure has a sidecar (`figures/out/*.json`) naming its script and input checksums; level 1 regenerates all of them byte-identically (`PASS 687/687`, `REPRODUCE.md`); the concept figure (Fig. 1 candidate, `schematic_concept`) is drawn by matplotlib from `figures/fig_method.py`, replacing the October draft's AI-generated image (M6c) |

### Items to confirm (cannot be verified from the repository)
- that the first author reviewed **each** report before the next milestone, assisted by Claude in a separate chat (the
  chat sessions are not in the repository);
- the supervisor's actual role (wording above is a placeholder; the author will ask him);
- whether the milestone instructions in `prompts/next.md` were drafted with AI assistance (the repository shows only
  that they were committed);
- that Claude drafted **parts of this manuscript** (the manuscript is not in the repository yet);
- "The authors checked all content and take responsibility for it" (an author declaration).

## Ethics

This study used only publicly available, de-identified data from The Cancer Genome Atlas (TCGA), directly from the
GDC and through the TCGA subset of the PathoROB benchmark. No new data were collected from human participants. Ethics approval and informed consent were therefore
not required.

## Competing interests

The authors declare no competing interests.

## Funding

This research received no external funding. The cloud GPU rental was paid by the first author.
