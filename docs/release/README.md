# Release archive: ResNet-50 embeddings for "Knowing When There Is No Match"

This archive holds the embeddings a replicator needs for **replication level 2** (rerunning the experiments on CPU) with
the one encoder whose embeddings may be redistributed, ResNet-50. The code, split files, per-query results, thresholds,
selection lists, configs and every figure / table script live in the code repository (see "Code" below); this archive
holds only what is too large for git.

**Authors:** Karim Ahmad and Dr. Mohamed K. Watfa (supervisor), Computer Science Department, Lebanese American University (LAU), Beirut, Lebanon.

## Contents

The sizes and file counts are in `SIZES.md`, written by the build script. Every archive is a plain (uncompressed) tar
whose member paths are repository paths (`features/...`).

| Archive | What | Used by |
|---|---|---|
| `pathorob_resnet50_tiles.tar` | ResNet-50 embeddings (truncated after layer3 + average pool, 1024-d, float16) of all 60,690 PathoROB-TCGA tiles, with the store's `fingerprint.json` | Stages 1–3, M7, vault |
| `pathorob_resnet50_reinhard.tar` | ResNet-50 embeddings of the Reinhard-normalised Group B tiles, one store per split seed 0–9 | Stage 3 (Reinhard repair) |
| `pathorob_resnet50_layers.tar` | ResNet-50 layer embeddings (`layer1`, `layer2`, `layer4`: the vault's fixed layers) of all PathoROB-TCGA tiles | vault score `c_r1r3_lcs` |
| `m5_resnet50_mosaics.tar` | M5 Track M: ResNet-50 study and layer embeddings of the Yottixel mosaic tiles of 1,245 TCGA slides, and the tile table | M5 Phase 4, Track M |
| `MANIFEST.sha256` | SHA-256 of every archive | `make release-unpack` checks it |
| `CONTENTS.sha256` | SHA-256 of every file inside the archives | checked after unpacking |
| `zenodo_metadata.md` | draft deposit metadata | — |

## How to use it

```bash
git clone https://github.com/Karim-Ahmadd/pathology_slides_refusal && cd pathology_slides_refusal
make build
# download every file of this record into release/ (git-ignored), then:
make release-unpack                    # verifies MANIFEST.sha256, extracts into features/, verifies CONTENTS.sha256
make download-pathorob                 # PathoROB tiles + metadata from Hugging Face (public; ~1.9 GB, checksums pinned)
make reproduce-experiments ENCODERS=resnet50
```

`REPRODUCE.md` ("Quick start") gives runtimes, expected outputs and tolerances for each replication level.

| Level | Needs this archive? |
|---|---|
| 1: figures and tables from the committed result files | no |
| 2: experiments from embeddings (CPU) | yes, for ResNet-50; the other encoders are re-extracted (below) |
| 3: feature-extraction check (GPU) | optional: the re-extracted sample is compared with these embeddings |

## What is not here, and how to get it

Embeddings of the gated foundation models — **CONCHv1.5, UNI2-h, Virchow2 and TITAN** (CC-BY-NC-ND-4.0) — are not
redistributed. A replicator:

1. requests access on Hugging Face (`MahmoodLab/conchv1_5`, `MahmoodLab/UNI2-h`, `paige-ai/Virchow2`,
   `MahmoodLab/TITAN`) and creates a read-only token;
2. puts `HF_TOKEN=<token>` in a git-ignored `.env` file at the repository root;
3. re-extracts with the pinned weights (revisions and SHA-256 in `configs/encoders/*.yaml`):

| What | Command | Hardware and time (measured) |
|---|---|---|
| PathoROB-TCGA tile embeddings | `make extract-full ENCODER=<conch_v15 \| uni2_h \| virchow2>` | laptop RTX 3050 Ti (4 GB): about 45–50 min per encoder, plus the weight download (5.25 GB for UNI2-h + Virchow2) |
| Reinhard re-encoding (Stage 3) | `make reinhard-encode REINHARD_ENCODERS=<encoder>` | same laptop: CONCHv1.5 about 85 min, UNI2-h 59 min, Virchow2 79 min |
| Layer embeddings (vault) | `make vault-layers` | same laptop: about 2 h 20 min for the four encoders |
| M5 whole slides (Track M mosaics and TITAN) | `cloud/` scripts; see `REPRODUCE.md` (M5) and `cloud/README.md` | rented GPU: 20.1 h, about $6 (V100 32 GB, 2026); about 1.3 TB of slides streamed from the GDC, never stored |

GPU extraction runs in fp16, so re-extracted embeddings match the original ones to cosine ≥ 0.999, not bit for bit;
the experiment results then agree within the tolerances in `REPRODUCE.md`.

## Licence and attribution

All files in this archive are derived from TCGA images (through PathoROB, Kömen et al. 2026, and the GDC) and are shared
under **CC-BY-NC-SA-4.0**. Please cite PathoROB and acknowledge The Cancer Genome Atlas. The ResNet-50 ImageNet weights
are BSD-3-Clause (torchvision). The M5 archive comes from GDC open-access slides directly (not through PathoROB) and
is released under CC-BY-NC-SA-4.0 as well, for consistency (confirmed by the PI, 2026-12-09).

The **code** repository is under the **MIT licence** (its `LICENSE` file); the MIT licence covers the code only, not
these TCGA-derived data files.

## Code

Repository: https://github.com/Karim-Ahmadd/pathology_slides_refusal (MIT licence; release tag `[tag]`, to be filled in at release). This archive's DOI: the DOI of this Zenodo record
(reserved on Zenodo; the record stays a draft and is published on acceptance of the paper).
