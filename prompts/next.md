# Next instructions: M6c — final statement decisions (small; no result changes)

The PI's decisions (2026-12-09). Apply them, then stop. Do **not** change any result, figure or table.

1. **`docs/paper_statements.md`:**
   - **Authors:** Karim Ahmad and Dr. Mohamad K. Watfa (supervisor, co-author), Computer Science Department, Lebanese American University (LAU), Beirut, Lebanon. Add an "Authors" section. Add both names to the anonymiser's replacement list, so the leftover search still PASSes.
   - **Ethics:** "This study used only publicly available, de-identified data from The Cancer Genome Atlas (TCGA) and the PathoROB benchmark. No new data were collected from human participants. Ethics approval and informed consent were therefore not required." Remove [to confirm].
   - **Funding:** "This research received no external funding. The cloud GPU rental was paid by the first author." Remove [to confirm].
   - **Competing interests:** "The authors declare no competing interests." Remove [to confirm].
   - **Figures:** the supervisor accepted figures produced by the plotting scripts, written by the AI agent and run on the committed results. Keep the existing sentence, with no hand editing and no generative image model.
   - **Supervisor's role in the AI-use statement:** stays **[to confirm]**. The author will ask him.
   - **Code and data availability:**
     - The code is on GitHub (MIT): give the public repository URL; it is shown only in the non-anonymised version.
     - The ResNet-50 feature archive goes on Zenodo (DOI pending; uploaded by the author).
     - The raw slides are public at the NCI GDC.
     - The gated-model embeddings are not redistributed (licence); state how to re-extract them.
     - Note: "In the double-blind JIIM submission, the GitHub and Zenodo links are replaced by the anonymised copy until acceptance."
2. **Licence of the M5 archive:** CC-BY-NC-SA-4.0 is **confirmed**. Remove [to confirm] in `docs/release/`, `docs/paper_statements.md` and README.
3. **New Fig. 1 concept figure (the paper's first figure).** The October draft's concept image was made with an AI image generator; the supervisor requires every figure to come from a non-AI tool. Add `schematic_concept` to `figures/fig_method.py`, labelled "Schematic (no data)", and use matplotlib only. It shows:
   - left: a query patient with a rare diagnosis;
   - middle: an archive with only other diagnoses;
   - top right: a standard engine that still returns its top-5 cases, all wrong, with no warning;
   - bottom right: an archive-aware engine that answers "no adequate match".
   Draw the tiles as plain coloured squares, or as a few real PathoROB/TCGA tiles from the local data (CC-BY-NC-SA, with credit in the caption). Never use generated images. Add it to `figures/journal_figures.yaml` as a candidate figure, and make a journal version (174 mm). Guard test: no numbers in the image. Run `make figures` and confirm the result is unchanged otherwise.

4. Rebuild `make anonymous-copy` and confirm both PASS lines (identifying strings, now including the supervisor's name, and commit hashes). Run `make test`. Run `make figures` and confirm the result is unchanged.
5. Append a short "M6c" note to `reports/M6_replication.md`. Commit with the message "M6c: final statements and concept figure". Push, then stop.
