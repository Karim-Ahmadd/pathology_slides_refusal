# Zenodo deposit metadata (the author uploads; nothing is uploaded by the scripts)

- **Upload type:** Dataset
- **Title:** Knowing When There Is No Match: ResNet-50 embeddings for replicating archive-aware refusal in pathology case retrieval
- **Creators:**
  - Ahmad, Karim — Computer Science Department, Lebanese American University (LAU), Beirut, Lebanon; ORCID `[to fill in]`
  - Watfa, Mohamed K. — Computer Science Department, Lebanese American University (LAU), Beirut, Lebanon; ORCID
    `[to fill in]`
- **Description:**
  > Embeddings for replicating the experiments of "Knowing When There Is No Match" (archive-aware refusal and
  > cross-site robustness in pathology case retrieval). The archive holds ResNet-50 (ImageNet) embeddings of the
  > 60,690 PathoROB-TCGA tiles, of their Reinhard-normalised versions used by the stain-normalisation repair, of three
  > further ResNet-50 layers (layer1, layer2, layer4), and of the Yottixel mosaic tiles of 1,245 TCGA diagnostic slides (M5 track), each
  > with SHA-256 checksums. Together with the code repository (split files, per-query results, thresholds and figure
  > scripts) they let a replicator rerun every experiment for ResNet-50 on a CPU. Embeddings of gated foundation
  > models (CONCHv1.5, UNI2-h, Virchow2, TITAN) are not redistributed; the repository documents how to request access
  > and re-extract them. See README.md for contents, usage and replication levels.
- **Version:** `1.0` (code: release tag `[tag]`, to be filled in at release)
- **Licence:** Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International (CC-BY-NC-SA-4.0). The
  PathoROB-derived archives must use it (PathoROB distributes its TCGA tiles under CC-BY-NC-SA-4.0); the M5 archive
  comes from GDC open-access slides directly and is released under the same licence for consistency
  (confirmed by the PI, 2026-12-09). The code (separate repository) is under the MIT licence.
- **DOI:** pending. The author reserves it on Zenodo and keeps the record as a **draft until the paper is
  accepted**; it is published on acceptance, and the DOI is then added to the paper and the repository. During double-blind review,
  reviewers get the anonymised code copy only (`make anonymous-copy`), not this record.
- **Keywords:** computational pathology; content-based image retrieval; selective prediction; risk control;
  conformal risk control; domain shift; foundation models; TCGA; PathoROB; reproducibility
- **Related identifiers:**
  - is supplement to: https://github.com/Karim-Ahmadd/pathology_slides_refusal (GitHub; MIT licence)
  - is supplement to: `<article DOI, when published>`
  - is derived from: PathoROB-TCGA, Hugging Face `bifold-pathomics/PathoROB-tcga` (revision `6e1dbd43…`)
  - is derived from: NCI Genomic Data Commons, TCGA diagnostic slides (GDC Data Release 46.0)
- **References:** Kömen et al. 2026 (PathoROB), Nat. Commun., doi:10.1038/s41467-026-73923-2; The Cancer Genome Atlas
  Research Network.
- **Access:** open (the licence restricts commercial use)
- **Files:** every file of `release/` (the four archives, `MANIFEST.sha256`, `CONTENTS.sha256`, `SIZES.md`, `README.md`,
  `zenodo_metadata.md`; `MANIFEST.sha256` lists them all, so `make release-unpack` checks every one).
  Do not upload `release/anonymous/` (the double-blind review copy).
