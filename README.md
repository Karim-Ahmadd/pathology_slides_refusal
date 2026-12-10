# Knowing When There Is No Match: Archive-Aware Refusal and Cross-Site Robustness in Pathology Case Retrieval

Pathology case search always returns its closest archive cases, even when the archive holds no case of the query's
diagnosis. This repository asks whether a case search engine can refuse ("no adequate match") in that situation, with a
guaranteed error rate among the queries it answers, and whether that ability survives when the query comes from a
hospital the archive has never seen. Main data: the TCGA part of the PathoROB benchmark (2,022 patients; 23 tissue
source sites, i.e. 19 hospitals and 4 tissue brokers). Independent confirmation: TCGA diagnostic whole slides of 1,243
further patients from 94 hospitals. Frozen encoders: CONCHv1.5, UNI2-h, Virchow2 and ResNet-50 (ImageNet); TITAN on
the independent whole-slide set.

## Paper and citation

Karim Ahmad and Mohamed K. Watfa. *Knowing When There Is No Match: Archive-Aware Refusal and Cross-Site Robustness in
Pathology Case Retrieval.* Manuscript under review.

```bibtex
@software{ahmad_watfa_2026_no_match,
  author = {Ahmad, Karim and Watfa, Mohamed K.},
  title  = {Knowing When There Is No Match: Archive-Aware Refusal and Cross-Site Robustness in Pathology Case
            Retrieval (code and results)},
  year   = {2026},
  url    = {https://github.com/Karim-Ahmadd/pathology_slides_refusal},
  note   = {Manuscript under review}
}
```

Data (ResNet-50 embeddings): https://doi.org/10.5281/zenodo.25027591 (reserved; published on acceptance).

## Replicate in three levels (quick start)

Everything runs in the project's Docker image; no local Python is needed. Runtimes were measured in a fresh clone on a
laptop (Intel Core i7-11800H, Docker Desktop VM with 7.6 GB RAM, RTX 3050 Ti 4 GB).

```bash
git clone https://github.com/Karim-Ahmadd/pathology_slides_refusal.git && cd pathology_slides_refusal
make build            # image pathorefusal:0.3.1 (base image by digest, every package pinned)
make test             # all unit tests, < 1 min
```

| Level | What it checks | Command(s) | Runtime and hardware | Downloads | Expected |
|---|---|---|---|---|---|
| **1** Figures and tables | every figure, table and paper number regenerates from the committed result files | `make reproduce-figures` | ~8 min, CPU | none | `PASS: 687/687 committed files reproduced` |
| **2** Experiments, ResNet-50 | every per-query table, threshold and split metric regenerates from the embeddings | `make release-unpack`<br>`make download-pathorob`<br>`make reproduce-experiments ENCODERS=resnet50` | unpack 1.5 min; all 10 steps ~70 min, CPU | release archive 1.5 GB (Zenodo, above); PathoROB 1.9 GB (Hugging Face, checksums pinned) | `PASS: N/N files` (measured 704/704, largest absolute difference 0) |
| **2** Statistics | bootstrap CIs, Wilcoxon / Holm tests and decision rules regenerate from the per-query files | `make reproduce-statistics` | 3.4 min, CPU | none | `PASS: 11/11 files` |
| **3** Feature check | re-extracted embeddings equal the released / original ones | `make check-sample ENCODER=resnet50`<br>`make check-sample ENCODER=conch_v15` | 300 tiles each: ResNet-50 17 s, CONCHv1.5 7 min, RTX 3050 Ti | PathoROB tiles; weights | `passed: true`, min cosine ≥ 0.999 (measured 0.99999988 and 0.99999976) |

Until the Zenodo record is published, level 2 needs the ResNet-50 embeddings re-extracted
(`make extract-full ENCODER=resnet50`, ~1.5 min; see `REPRODUCE.md` for the Reinhard and layer embeddings).

Full details, gated encoders, M5 from raw slides and Windows notes: `REPRODUCE.md`.

## Requirements

- **Docker** (Docker Desktop on Windows/macOS, Docker Engine on Linux); about 10 GB of free disk for the image.
- **NVIDIA GPU** with the NVIDIA Container Toolkit, only for level 3 and feature extraction.
- **GNU make** and a POSIX shell. On Windows use WSL2 or Git Bash with make (see "Prerequisites" in `REPRODUCE.md`,
  which also lists the plain `docker` command behind every target).
- **Hugging Face access** for the gated encoders: put `HF_TOKEN=<token>` in a git-ignored `.env` file at the repository
  root (or export `HF_TOKEN`). Never commit it.

## Data and model access

| Source | Access | Notes |
|---|---|---|
| PathoROB-TCGA tiles | Hugging Face, `make download-pathorob` | revisions and SHA-256 checksums pinned in `data/MANIFEST.yaml` |
| TCGA clinical data (age, sex) | GDC open access, `make download-clinical` | only aggregates are committed (`results/demographics/`) |
| ResNet-50 embeddings (release archive) | Zenodo, https://doi.org/10.5281/zenodo.25027591 (reserved; published on acceptance) | until then, re-extract with the commands in `REPRODUCE.md` |
| TCGA whole slides (M5) | NCI Genomic Data Commons, open access | streamed on a rented GPU, never stored (`cloud/`) |
| Gated weights | request access on Hugging Face: `MahmoodLab/conchv1_5`, `MahmoodLab/UNI2-h`, `paige-ai/Virchow2`, `MahmoodLab/TITAN` | never redistributed; embeddings of these models are not released |

## Where things are

| Path | Contents |
|---|---|
| `docs/methodology.md` | the methodology: single source of truth, versioned with dated amendments |
| `docs/deviations.md` | every gap between the methodology and what was done or reported |
| `docs/replication_index.md` | every figure and table → script → input files → the step that regenerates them |
| `docs/concepts.md` | the concepts explained with small examples |
| `docs/claim_checklist.md` | the CLAIM checklist |
| `results/` | split files, per-query results, thresholds and summaries of every run (with config and commit) |
| `figures/` | the figure and table scripts; outputs in `figures/out/` |
| `paper/` | figures, tables, captions and supplement contents for the manuscript, with their checks |
| `configs/` | the configuration of every run |
| `src/`, `scripts/` | the `refusal` package; command-line entry points |
| `tests/` | unit tests (`make test`) |
| `cloud/` | the tooling for the rented-GPU M5 extraction |
| `reports/` | one report per milestone |
| `REPRODUCE.md`, `data/MANIFEST.yaml` | full replication guide; every external file with its source and checksum |

## Licences and attribution

- **Code:** MIT licence (`LICENSE`). It covers the code only; data files and third-party code and weights keep their
  own licences.
- **TCGA-derived data files** (split files, per-query results, embeddings, the M5 selection list): CC-BY-NC-SA-4.0,
  with attribution to PathoROB and TCGA.
- **TCGA clinical data** (GDC open access) are used only for the descriptive demographics table; only aggregates
  (`results/demographics/`) are committed.
- **PathoROB** (Kömen et al. 2026, Nat. Commun.; https://github.com/bifold-pathomics/PathoROB, BSD-3-Clause): tiles
  under their own licences: TCGA CC-BY-NC-SA-4.0, Camelyon CC0-1.0, Tolkach ESCA CC-BY-SA-4.0 (granted by the author
  for PathoROB). Files derived from TCGA tiles (e.g. `results/m1_pathorob_subset/subset_tiles.csv`) are shared under
  CC-BY-NC-SA-4.0.
- **TRIDENT** (Mahmood Lab, https://github.com/mahmoodlab/TRIDENT, CC-BY-NC-ND-4.0): the CONCHv1.5 model code is used
  unmodified from commit `bdeeb74`, installed in the Docker image and not part of this repository; non-commercial use
  only.
- **Model weights:** CONCHv1.5, UNI2-h, Virchow2 and TITAN (CC-BY-NC-ND-4.0, gated) are never redistributed;
  ResNet-50 ImageNet weights are BSD-3-Clause (torchvision).
- **Tolkach ESCA** is downloaded and listed in the manifest but excluded from every experiment and every release.

## How this project was developed

The analysis code, the tests and the figure scripts were written and run by an AI coding agent, Claude Code
(Anthropic), working under the first author's written instructions and review. The agent followed fixed rules in
`CLAUDE.md` (among them: no leakage between archive, calibration and test patients; nothing fitted on test data; every
figure, table and number generated by a script from committed results) and the milestone instructions in `prompts/`
(the current one is `prompts/next.md`; `docs/milestones.md` lists the milestones). After each milestone a separate
reviewer agent (`.claude/agents/methodology-reviewer.md`) checked the code, splits and results against the methodology,
and the first author reviewed the milestone report (`reports/`) before the next milestone. The full statement on the
use of AI tools, with the evidence for each sentence, is in `docs/paper_statements.md`.
