# Knowing When There Is No Match

Archive-aware refusal and cross-site robustness in pathology case retrieval.

- **Methodology:** `docs/methodology.md` (single source of truth)
- **Concepts explained with examples:** `docs/concepts.md`
- **Milestones:** `docs/milestones.md`
- **Rules for Claude Code:** `CLAUDE.md`
- **Current instructions:** `prompts/next.md`
- **Milestone reports:** `reports/`
- **How to replicate:** `REPRODUCE.md` (updated every milestone) · data sources and checksums: `data/MANIFEST.yaml`

## Workflow
1. Claude Code reads `prompts/next.md`, implements the milestone, runs tests and the reviewer subagent, writes a report, commits and stops.
2. The milestone is reviewed against the methodology; the next instructions are written to `prompts/next.md`.

## Replication levels (details in `REPRODUCE.md`)
- Level 1: figures and tables from per-query result files.
- Level 2: all experiments on CPU from released embeddings.
- Level 3: feature extraction check on a 10–20-slide sample.

## Licences and attribution
- Code in this repository: see `LICENSE` (to be chosen before release).
- **PathoROB** (Kömen et al. 2026, Nat. Commun.; https://github.com/bifold-pathomics/PathoROB, BSD-3-Clause): tiles under their own licences: TCGA **CC-BY-NC-SA-4.0**, Camelyon CC0-1.0, Tolkach ESCA CC-BY-SA-4.0 (granted by the author for PathoROB). Files derived from TCGA tiles (e.g. `results/m1_pathorob_subset/subset_tiles.csv`, released embeddings) are shared under **CC-BY-NC-SA-4.0** with attribution to PathoROB and TCGA.
- **TRIDENT** (Mahmood Lab, https://github.com/mahmoodlab/TRIDENT, **CC-BY-NC-ND-4.0**): the CONCHv1.5 model code is used unmodified from commit `bdeeb74`, installed in the Docker image, and is not part of this repository. Non-commercial use only.
- **Model weights** (CONCHv1.5, UNI, Virchow2, TITAN; CC-BY-NC-ND-4.0, gated) are never redistributed; each user must request access on Hugging Face. ResNet-50 ImageNet weights: BSD-3-Clause.
