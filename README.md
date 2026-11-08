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
