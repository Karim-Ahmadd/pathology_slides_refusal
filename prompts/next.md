# Next instructions: M6d — rebuild the release for the Zenodo upload (small; no result changes)

The PI's answers to the M6c questions:
1. **Yes:** the matplotlib concept figure replaces the October AI image. In the manuscript it is Fig. 1. Remove `candidate: true` and number it Fig. 1 in `figures/journal_figures.yaml`; the other journal figures move up by one (study design becomes Fig. 2, …). Keep the file names stable, or rename them consistently and check that the numbers are unique. Rebuild `make figures-journal` and check that the result is otherwise unchanged.
2. Only PathoROB-TCGA, including its balanced 4×4 subset, was used in reported results (the Camelyon check was never run). Make the Ethics and Data-availability wording consistent with that. If the repository shows otherwise, stop and tell me.
3. The supervisor's role stays [to confirm].

Then:
4. **Run `make release`** so that `release/README.md`, `zenodo_metadata.md` and `MANIFEST.sha256` use the final M6b/M6c wording: authors, MIT for code, CC-BY-NC-SA-4.0 for data, and "DOI pending". Check that the four tar archives are byte-identical to the M6 build (same SHA-256); only the documentation files may change. Print the exact list of files to upload, with their sizes.
5. Print short **upload steps for Zenodo**. The author uploads; do NOT upload anything. Steps: create a new upload, fill in the metadata from `zenodo_metadata.md`, **reserve the DOI**, upload the files, and **save as a draft without publishing**. Publishing waits for the PI.
6. `make test`. Append a short "M6d" note to `reports/M6_replication.md`. Commit with the message "M6d: Fig. 1 numbering, release rebuilt for upload". Push, then stop.
