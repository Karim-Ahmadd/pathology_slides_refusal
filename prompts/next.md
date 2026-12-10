# Next instructions: P2 — number audit of the manuscript, plus the Zenodo DOI (no result changes)

The manuscript is assembled: `paper/word/Ahmad_Watfa_Manuscript_Elsevier.docx` (Dr. Watfa's Elsevier template; text written by the author, figures and tables from `paper/`). The supplement is `paper/word/Supplementary_Material.docx`. Do not edit either .docx. Only report.

## 1. Zenodo DOI
The reserved DOI is **10.5281/zenodo.25027591** (the record stays a draft until acceptance). Put it in the repository docs that say "DOI pending" or "to be added": `README.md`, `REPRODUCE.md`, `docs/paper_statements.md`, `data/MANIFEST.yaml`, and anything else outside `release/`. Write it as "https://doi.org/10.5281/zenodo.25027591 (reserved; published on acceptance)". Do **not** change `docs/release/` or rebuild `release/`: the uploaded files stay as they are. The anonymiser must replace this DOI in the anonymised copy; add it to its list and to the leftover search.

## 2. Number audit of the manuscript (the main task)
Read the .docx text with the standard library (unzip `word/document.xml`, collect `w:t` per paragraph and per table cell). Do not install packages.
1. Extract **every quantitative claim**: percentages, decimals, counts with a unit or noun (patients, hospitals, splits, cells, runs, slides, attempts), CIs in brackets, p-values, ranges ("1–6%"), α and δ values, and every number in Tables 1–8 and in the figure captions. Skip years in citations, section, figure, table and equation numbers, and seeds and versions that appear only as identifiers (but check that seed ranges like 400–409 are correct).
2. For each claim, find its **source** in the committed outputs (`figures/out/*`, `results/*`, `paper/tables/*`, the reports, `docs/methodology.md` and `docs/deviations.md`), and give its exact file and row/column.
3. Classify each claim:
   - **MATCH:** the same value, or a correct rounding of it.
   - **MISMATCH:** state the correct value.
   - **RANGE CHECK:** for "x–y" summaries, recompute the min and max over the cells the sentence describes, and say which cells you used.
   - **DERIVED:** a value computed from sources; show the calculation.
   - **NOT FOUND:** no source exists. Flag it, and suggest where it might come from.
   - **WORDING:** the number is right but the sentence misdescribes it (wrong encoder, level, site, α, rule or CI type, or "seen" vs "unseen").
4. Also check these qualitative claims against the decision tables: every "supported / partly / not supported" verdict for H1–H5; "no repair worked"; "guarantee held"; "confirmed at far and near only"; "never for ResNet-50"; every "in N of M cells" statement.
5. Check internal consistency: the abstract vs the results, Table 6 vs Section 6, the conclusions vs the results, and the same number quoted in two places.

Write `reports/P2_number_audit.md`, with:
- a summary (counts per class);
- a table of **all MISMATCH / NOT FOUND / WORDING items first**, each with section, quoted sentence (short), manuscript value, correct value, source, and a suggested correction;
- then the full table of every checked claim.

Also write `paper/audit_claims.csv` (one row per claim). **The reviewer subagent must independently re-check every MISMATCH and WORDING item, plus a random 20% of the MATCH items.**

## Finish
`make test` and `make anonymous-copy` (PASS, now including the DOI). Commit with the message "P2: number audit of the manuscript; Zenodo DOI in the docs". Push, then stop.
