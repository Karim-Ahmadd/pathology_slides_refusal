# Next instructions: M6b — review fixes before writing the paper

M6 is accepted (`dba7ed1`). The PI's answers to the M6 open questions are below. M6b again changes **no result**: assert that `figures/out/paper_numbers.json`, every table, figure and per-query file stays byte-identical, except the new demographics outputs in Fix 4.

## PI decisions on the M6 open questions (record them in `reports/M6_replication.md`, under a new heading "PI decisions")
1. Code licence: **MIT**. Do Fix 1.
2. Journal figures: keep the 8 for now. The final list will be decided when the paper is written. Fig. 3 may later get a dedicated paper figure. Fig. 5 is a candidate for the supplement or a compact version. Change nothing now.
3. Vault guard: **accept** the replication rerun at HEAD with the recorded frozen-code diff. Do **not** change the guard.
4. Commit hashes in the anonymised copy: **strip them**. Do Fix 2.
5. CLAIM item 36: **add demographics**. Do Fix 4.
6. Statements: see Fix 3. Ethics, competing interests and funding stay **[to confirm]**; the author fills them in.
7. `pres_rq2`: keep as is (talk figure; the video is already recorded).
8. Remaining statistics: the documented in-place rerun is enough. No `repro/` option is needed.
9. M5 archive licence: CC-BY-NC-SA-4.0 for consistency, **[to confirm with the supervisor]**. Write it that way in `docs/release/`.
10. Release upload: the author uploads to Zenodo; the DOI is added after acceptance. During double-blind review, reviewers get the anonymised copy only. State this in `docs/paper_statements.md` (data/code availability) and in the quick start.

## Fix 1: LICENSE
- Add `LICENSE` (MIT; copyright holder: the repository author's name as it appears in `README.md`; year 2026).
- Make sure README.md / `docs/paper_statements.md` / `docs/release/` say: **code** under MIT; **TCGA-derived data files** under CC-BY-NC-SA-4.0 (as before).
- The anonymiser must replace the name in `LICENSE` as well. Its leftover search must still PASS.

## Fix 2: no commit hashes in the anonymised copy
- In `scripts/make_anonymous_copy.py`, replace every git commit hash in the copy with the placeholder `anonymised-commit`. Use the full and short forms of every hash in `git rev-list --all`, matched as whole tokens, in text files and in decompressed gzip. Also remove `.git`-derived run records that only carry provenance, if a hash cannot be replaced cleanly. Report each kind of file touched.
- Extend the leftover search: 0 commit hashes (any length ≥ 7 from `git rev-list --all`) may remain. Print PASS/FAIL. Add a test in `tests/test_m6.py`.
- The real repository keeps its hashes; only the copy under `release/anonymous/` changes. Do **not** push or upload the copy.
- Also check that no GitHub URL, username or email remains in the copy (it already passes; keep the check).

## Fix 3: AI-use statement in `docs/paper_statements.md`
- Replace "the author (with the supervisor) reviewed the report before the next milestone" with:
  "the author reviewed each report, assisted by Claude (Anthropic) in a separate chat session, before the next milestone. The supervisor was consulted on key decisions **[to confirm: the supervisor's actual role]**."
- Every sentence in that statement must be literally true and checkable from the repository (reports, commit co-author lines, methodology amendments). List any sentence you cannot verify under "items to confirm".
- Add one line at the top of the section: "Place: Materials and Methods, subsection 'Use of AI tools' (JIIM requires LLM use to be described in Methods; copy-editing is exempt)."

## Fix 4: demographics table (CLAIM item 36)
- Data source: TCGA clinical data from the GDC (public, open access, small; a few MB). Write `scripts/download_clinical.py`. It fetches `case_id`/`submitter_id`, sex (`gender`), age at diagnosis (`age_at_index`, or `days_to_birth` / −365.25 as fallback) and project for exactly the patients in the committed split files.
  - Save the result git-ignored under `data/clinical/`.
  - Record the SHA-256 and the download date in `data/MANIFEST.yaml`.
  - Add a `--verify-only` option.
- The aggregated table is a **result**: write it under `results/demographics/`. Make a table script in `figures/` that reads only that committed result, following the figures rule and sidecars. Output a paper table: one row per partition used in the paper (PathoROB patient track archive / calibration / test per level as defined in the split files; vault; M5 analysis set 1,243). Columns:
  - n patients;
  - age median [IQR];
  - % female;
  - n missing age / sex;
  - number of hospitals;
  - number of diagnoses.
- No significance tests. This is descriptive only.
- Update `docs/claim_checklist.md` item 36 to "yes", pointing to the table.
- Update the replication index and quick start (the new download is ~MB and part of level 2; level 1 reads the committed result).
- If any patient has no GDC clinical record, report the count. Never drop patients from any analysis.

## Finish
- `make test`, `make figures` (identical regeneration, apart from the new table and sidecars), `make anonymous-copy` (PASS including the hash check). Also run `make figures-journal` and check that the journal figures are unchanged.
- Reviewer subagent: check Fixes 1–4, check that no result changed, and check the anonymised copy for any identifying string or hash.
- Append a short "M6b" section to `reports/M6_replication.md` (what changed, PASS lines, the demographics table, items still to confirm).
- Commit with the message "M6b: licence, anonymised hashes, AI statement, demographics". Push, then stop.
