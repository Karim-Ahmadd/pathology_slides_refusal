"""PathoROB tile datasets (Kömen 2026): tile metadata and image streaming (methodology §2).

Each tile gets:
- ``tile_id``     "<dataset>/<slide_id>/<patch_id>" (unique within PathoROB)
- ``dataset``     tcga | camelyon | tolkach_esca
- ``centre``      medical centre (= hospital; Group A/B are assigned per split in M2)
- ``label``       biological class (diagnosis / tissue class)
- ``slide_id``, ``patch_id``
- ``patient_id``  see ``patient_id_from_slide``; ``patient_id_source`` says how it was derived
- ``pathorob_subset``  ID / OOD from the benchmark metadata CSVs where available

Parquet files are read row group by row group, so only one group of images is in memory.

Known hazards for splits (M2; found in the M1 review, see reports/M1_pathorob_subset.md):
- TCGA ``centre`` names include aliases of one institution (MSKCC / Memorial Sloan Kettering,
  UCSF / University of California San Francisco, UNC / University of North Carolina) and tissue
  brokers (Asterand, ILSBio, Cureline, International Genomics Consortium). Group A/B must use a
  canonical hospital, not the raw name.
- TCGA patient TCGA-50-5066 has two slides; every TCGA slide has exactly 30 tiles, so
  leave-one-patient-out must drop all tiles of the query's patient.
- Camelyon17 patients 022, 034, 036, 099 have both a tumour and a normal node: assign whole
  patients, not (patient, label) pairs.
- Tolkach ESCA centre VALSET3_TCGA is TCGA oesophageal tissue and very likely overlaps PathoROB-tcga
  Esophageal_carcinoma patients; its case IDs cannot be linked to barcodes. Never combine it with
  a TCGA archive. Tolkach labels are tissue classes (up to 6 per case), not diagnoses.
"""

from __future__ import annotations

import io
import re
from collections.abc import Iterator
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
from PIL import Image

DATASETS = ("tcga", "camelyon", "tolkach_esca")
META_COLUMNS = ["slide_id", "patch_id", "biological_class", "medical_center"]
# benchmark metadata CSV holding the ID/OOD subset for each dataset (tcga_2x2 uses pair names instead)
SUBSET_CSV = {"tcga": "tcga_4x4.csv", "camelyon": "camelyon.csv", "tolkach_esca": "tolkach_esca.csv"}

_TCGA_BARCODE = re.compile(r"^(TCGA-[A-Z0-9]{2}-[A-Z0-9]{4})")
_CAMELYON17 = re.compile(r"^(patient_\d{3})_node_\d$")
_CAMELYON16 = re.compile(r"^(tumor|normal|test)_\d{3}$")


def patient_id_from_slide(dataset: str, slide_id: str) -> tuple[str, str]:
    """(patient_id, source) for a slide; leakage control needs patient-level grouping (CLAUDE.md rule 1).

    - TCGA: barcode TCGA-<TSS>-<participant> (first 12 characters)            -> "tcga_barcode"
    - Camelyon17: patient_XXX_node_Y -> patient_XXX                           -> "camelyon17_name"
    - Camelyon16: one slide per patient (tumor_/normal_/test_XXX; Ehteshami Bejnordi et al.
      2017, JAMA, doi:10.1001/jama.2017.14585)                                 -> "camelyon16_one_slide_per_patient"
    - Tolkach ESCA: case_XXX; PathoROB releases case IDs only, no patient IDs -> "tolkach_case_as_patient"
    """
    if dataset == "tcga":
        m = _TCGA_BARCODE.match(slide_id)
        if not m:
            raise ValueError(f"not a TCGA barcode: {slide_id}")
        return m.group(1), "tcga_barcode"
    if dataset == "camelyon":
        if m := _CAMELYON17.match(slide_id):
            return f"camelyon17_{m.group(1)}", "camelyon17_name"
        if _CAMELYON16.match(slide_id):
            return f"camelyon16_{slide_id}", "camelyon16_one_slide_per_patient"
        raise ValueError(f"unknown Camelyon slide name: {slide_id}")
    if dataset == "tolkach_esca":
        return f"tolkach_{slide_id}", "tolkach_case_as_patient"
    raise ValueError(f"unknown dataset {dataset}")


def make_tile_id(dataset: str, slide_id: str, patch_id: str) -> str:
    return f"{dataset}/{slide_id}/{patch_id}"


def parquet_files(root: str | Path, dataset: str) -> list[Path]:
    files = sorted((Path(root) / dataset / "data").glob("*.parquet"))
    if not files:
        raise FileNotFoundError(f"no parquet files for {dataset} under {root} (run scripts/download_pathorob.py)")
    return files


def load_tile_metadata(root: str | Path, dataset: str) -> pd.DataFrame:
    """All tiles of one dataset with metadata (no images), in file/row order."""
    frames = []
    for f in parquet_files(root, dataset):
        t = pq.read_table(f, columns=META_COLUMNS).to_pandas()
        t["file"] = f.name
        t["row"] = range(len(t))
        frames.append(t)
    df = pd.concat(frames, ignore_index=True).astype({"slide_id": str, "patch_id": str})
    df = df.rename(columns={"biological_class": "label", "medical_center": "centre"})
    df.insert(0, "dataset", dataset)
    df.insert(0, "tile_id", [make_tile_id(dataset, s, p) for s, p in zip(df.slide_id, df.patch_id)])
    pid = [patient_id_from_slide(dataset, s) for s in df.slide_id]
    df["patient_id"] = [p for p, _ in pid]
    df["patient_id_source"] = [src for _, src in pid]

    csv = Path(root) / "metadata" / SUBSET_CSV[dataset]
    if csv.is_file():
        sub = pd.read_csv(csv, dtype=str)[["slide_id", "patch_id", "subset"]]
        sub = sub.drop_duplicates(["slide_id", "patch_id"]).rename(columns={"subset": "pathorob_subset"})
        df = df.merge(sub, on=["slide_id", "patch_id"], how="left")
    else:
        df["pathorob_subset"] = pd.NA

    if df.tile_id.duplicated().any():
        raise ValueError(f"duplicate tile ids in {dataset}")
    return df


def iter_tiles(
    root: str | Path, dataset: str, wanted: set[str] | None = None, worker: int = 0, n_workers: int = 1
) -> Iterator[tuple[str, Image.Image]]:
    """Yield (tile_id, RGB image) in file/row-group order, optionally only ``wanted`` tile ids.

    Row groups are split round-robin over ``n_workers`` (torch DataLoader workers).
    """
    k = 0
    for f in parquet_files(root, dataset):
        pf = pq.ParquetFile(f)
        for g in range(pf.num_row_groups):
            k += 1
            if (k - 1) % n_workers != worker:
                continue
            ids = pf.read_row_group(g, columns=["slide_id", "patch_id"]).to_pydict()
            tile_ids = [make_tile_id(dataset, str(s), str(p)) for s, p in zip(ids["slide_id"], ids["patch_id"])]
            keep = [i for i, t in enumerate(tile_ids) if wanted is None or t in wanted]
            if not keep:
                continue
            images = pf.read_row_group(g, columns=["image"]).column("image").to_pylist()
            for i in keep:
                yield tile_ids[i], Image.open(io.BytesIO(images[i]["bytes"])).convert("RGB")
