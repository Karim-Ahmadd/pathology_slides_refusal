# Next instructions: M6f — PI answers to M6e and the supervisor's name (small; no result changes)

M6e is accepted. The PI's answers to the M6e questions:
1. **Selective-F1 ties:** keep the expected-value rule (fractional tie group, exactly 80% coverage). Record this decision in `docs/deviations.md` (A1) and in the M6e report.
2. **r₄ and CN on M5 (A12):** record them as **not done**, with the reason: both failed in M7, and they were descriptive only. Do not compute them.
3. **Certified-seeds-only breakdown:** not needed. The score-rank column is the informative one.
4. **Paper:** the rarity result and the Mahalanobis far-gate result (B5) go in the main text. Note this in the register.

**The supervisor's name is "Mohamed K. Watfa"** (with an e, as in his publications). Replace every "Mohamad" in the repository outside `.git/` and `release/`:
- `docs/paper_statements.md`, `README.md`, `docs/release/`, `data/MANIFEST.yaml`, `CLAUDE.md`, reports, and any other file;
- the anonymiser's replacement list and its leftover search must cover **both** spellings ("Mohamed" and "Mohamad", plus the reversed "Watfa, Mohamed K." forms).
Do not rewrite history in old milestone reports beyond the name spelling.

Then:
- Run `make release`. The four tar archives must be byte-identical (same SHA-256). Print which of the small files changed; the author will replace them in the Zenodo draft.
- `make test`; `make figures` (all committed files byte-identical); `make anonymous-copy` (both PASS lines, with 0 hits for either spelling).
- Append a short "M6f" note to `reports/M6e_completeness.md`. Commit with the message "M6f: PI answers to M6e; supervisor's name spelling". Push, then stop.
