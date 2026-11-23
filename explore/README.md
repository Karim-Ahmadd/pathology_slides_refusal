# explore/ — EXPLORATION track (NOT part of the study)

Everything here is a sandbox, defined by [`docs/exploration.md`](../docs/exploration.md); read it first. Nothing in
this folder is a study result or may appear in the paper unless it is promoted and then evaluated once on the vault
seeds 400–409 (which are never drawn here; `explore/sandbox.py` asserts it).

- `sandbox.py` — seed guards, base scoring (the study's `src/refusal/` code, read-only), the shared yardstick.
- `report.py` — tables and quick figures for any idea (all titled "EXPLORATION — not a study result").
- `make_splits.py`, `configs/sandbox_splits.yaml` — sandbox splits, seeds 300–309 (same v2.3 generator).
- `base.py` — per encoder, every role of every sandbox split scored once, plus the archive-internal simulation rows
  (`results/base/`, git-ignored, rebuilt in a few minutes).
- `ideas/` — one script per idea (X1: CMC, ITC, LRJ, SST) and `yardstick_refs.py`.
- `Dockerfile` — the study image plus pinned `open_clip_torch` (ITC only).
- `LOG.md` — every attempt, failures included. `X1_summary.md` — the round's summary.
- `results/`, `figures/` — exploration outputs only.

Commands (Git Bash; `R=$(pwd -W)`, `export MSYS_NO_PATHCONV=1`):
```bash
docker run --rm -v "$R:/workspace" -w /workspace pathorefusal:0.3.0 python explore/make_splits.py
for e in conch_v15 resnet50 uni2_h virchow2; do
  docker run --rm -v "$R:/workspace" -w /workspace pathorefusal:0.3.0 python explore/base.py --encoder $e; done
docker run --rm -v "$R:/workspace" -w /workspace pathorefusal:0.3.0 python explore/ideas/yardstick_refs.py
```
The idea scripts list their own commands in their docstrings.

X1 (all CPU unless noted; GPU steps need `--gpus all --ipc=host`; CONCHv1.5 also `--env-file .env -e HF_TOKEN`):
```bash
docker run --rm -v "$R:/workspace" -w /workspace pathorefusal:0.3.0 python explore/ideas/cmc.py
docker run --rm -v "$R:/workspace" -w /workspace pathorefusal:0.3.0 python explore/ideas/lrj.py          # ~5 min
docker build -f explore/Dockerfile -t pathorefusal-explore:x1 .
docker run --rm --gpus all --ipc=host -v "$R:/workspace" -w /workspace pathorefusal-explore:x1 python explore/ideas/itc_encode.py  # GPU ~2 min
docker run --rm -v "$R:/workspace" -w /workspace pathorefusal:0.3.0 python explore/ideas/itc.py
docker run --rm --gpus all --ipc=host --env-file .env -e HF_TOKEN -v "$R:/workspace" -w /workspace pathorefusal:0.3.0 \
    python explore/ideas/sst_encode.py                                                                      # GPU ~67 min
docker run --rm -v "$R:/workspace" -w /workspace pathorefusal:0.3.0 python explore/ideas/sst.py
docker run --rm -v "$R:/workspace" -w /workspace pathorefusal:0.3.0 python explore/overview.py
docker run --rm -v "$R:/workspace" -w /workspace pathorefusal:0.3.0 python -m pytest explore/tests -q
```
