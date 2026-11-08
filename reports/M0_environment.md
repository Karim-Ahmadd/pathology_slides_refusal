# M0 — Environment

**Date:** 2026-11-08 · **Commit:** see `git log` (the commit "M0: environment, Docker image, metric module and tests") · **Machine:** laptop (RTX 3050 Ti 4 GB, Windows 10, Docker Desktop with WSL2 backend)

## What was done
- Repo skeleton: `src/refusal/` (package), `scripts/`, `configs/`, `tests/`, `results/.gitkeep`; `data/`, `weights/`, `features/` git-ignored (except `data/MANIFEST.yaml`).
- `Dockerfile`: `pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime` pinned by digest (Python 3.11.10, PyTorch 2.5.1+cu124, cuDNN 9), system OpenSlide 3.4.1, pinned Python packages (`requirements.txt`), and the full `name==version` list in `requirements.lock.txt`. `.dockerignore` keeps `.env`, data, weights, features and results out of the image. The commit hash goes into the image as `GIT_COMMIT` (env var + OCI label).
- `Makefile`: `build`, `shell`, `test`, `gpu-check`, `lock`. Data folders are mounted as volumes, and the GPU targets add `--gpus all --ipc=host`, `--env-file .env` (if the file exists) and `-e HF_TOKEN`. The same file works from Linux, WSL2 and Git Bash: it handles Windows paths and sets `MSYS_NO_PATHCONV`.
- `src/refusal/metrics.py`: `clopper_pearson_upper`, `min_n_certifiable`, `auroc`, `risk_coverage` (curve + AURC), `fnir_at_fpir`, `select_threshold_risk_controlled`, `select_threshold_from_counts`, `select_threshold_handset`.
- `tests/test_metrics.py`: 23 hand-computed tests.
- `REPRODUCE.md` (prerequisites, three levels, M0 section) and the `data/MANIFEST.yaml` schema.

**Conventions (stated in `metrics.py`):**
- A score is a confidence, and a query is answered iff score ≥ τ.
- `errors[i]` = "would be an error if answered": a match query with a wrong vote, or any no-match query.
- "Nothing passes" returns τ = +∞, meaning refuse everything.

## Commands run
```
docker build -t pathorefusal:0.1.0 .
MSYS_NO_PATHCONV=1 docker run --rm -v "$(pwd -W):/workspace" -w /workspace pathorefusal:0.1.0 python -m pytest -q
MSYS_NO_PATHCONV=1 docker run --rm -v "$(pwd -W):/workspace" -w /workspace --gpus all --ipc=host --env-file .env -e HF_TOKEN pathorefusal:0.1.0 bash -c "nvidia-smi ...; python -c 'import torch; ...'"
```
These are the exact commands behind the `test` and `gpu-check` targets. `make` itself is not installed on this machine (see Deviations).

## Key numbers
| Item | Value |
|---|---|
| Tests | 23 passed (about 2 s) |
| GPU inside container | NVIDIA GeForce RTX 3050 Ti Laptop GPU, driver 576.02, 4096 MiB; `torch.cuda.is_available()` True; fp16 matmul OK |
| `HF_TOKEN` in container | set (checked with `[ -n "$HF_TOKEN" ]` only) |
| CP bound 0/50, 8/200, 1/120 (δ = 0.05) | 0.0582, 0.0710, 0.0389 |
| AUROC reference | 8/9 |
| concepts §4 table, α = 0.10 | risk-controlled τ = 0.85, hand-set τ = 0.80 |
| Image size | about 9 GB uncompressed; base download about 3.5 GB |
| Network during build | about 0.3 MB/s (base pull took about 1.5 h) |

## Checks
- **Tests:** 23 passed / 0 failed, inside the container. They also passed in a clean copy of the tracked files, run by the reviewer.
- **Reviewer subagent:**
  - The metric code matches §4, §6 and §12 and concepts §3–§5, §16 and §17. The reviewer brute-force checked it: AUROC against sklearn, AURC against a direct mean, FNIR@FPIR against an exhaustive threshold search.
  - Fixed after review:
    - Non-finite scores now raise an error.
    - The "nothing passes" sentinel is consistent (bound = 1.0).
    - Threshold counting is O(N log N) instead of O(K·N), with a brute-force test.
    - New test that the hand-set rule continues past a failing τ.
    - The commit hash is baked into the image.
    - `requirements.lock.txt` is pip-installable.
    - REPRODUCE.md wording fixed.
  - Still open: the methodology question Q1 below, which the reviewer marked blocking for M2.
- **Acceptance checks (`docs/milestones.md`):**
  - `docker build` works ✅
  - `nvidia-smi` is visible inside the container ✅
  - `pytest` passes the CLAUDE.md values ✅
  - `make test` in a fresh clone ⚠️ The equivalent docker command passed in a clean copy, but `make` itself has not been run (no make on this machine).
  - `REPRODUCE.md` started ✅

## Deviations from the methodology (and why)
1. **Uncertifiable thresholds are skipped in the risk-controlled scan (§6 step 5).** Thresholds that answer fewer than `min_n_certifiable(α, δ′)` queries are skipped; they are not counted as the "first failure".
   - Why: such a threshold can never pass, even with 0 errors.
   - Taken literally, the strictest candidate (n ≈ 1, U ≈ 1) always fails, so no threshold would ever be chosen.
   - `skip_uncertifiable=False` restores the literal rule. Tests cover both behaviours.
2. **δ′ = δ / K (Bonferroni)**, where K is the number of candidate thresholds. The default is all unique calibration scores, so K ≈ N. The other option is `correction="none"`.
3. **The hand-set rule checks all candidates without stopping early.** That is literally "loosest τ whose observed risk ≤ α" (§6). So the hand-set and risk-controlled rules differ in two ways: the bound, and the early stop.
4. **`make` targets not executed.** Only the docker commands they wrap were run. To fix this, install make on the laptop: `wsl --install -d Ubuntu-24.04` + `sudo apt install make`, or `winget install ezwinports.make`.

## Open questions for review
- **Q1 (blocking before M2): the risk-controlled rule as written in §6 is near-degenerate.**
  - "δ′ adjusted for the number of thresholds" combined with "stop at the first failure" is doubly conservative.
  - The reviewer simulated 300 calibration queries (1/3 no-match, 5% wrong votes among matches). Mean coverage of the chosen τ at α = 10% was 0.2–0.3% with Bonferroni over all scores, even at AUROC ≈ 0.99. At α = 20% it was 5–7%. The hand-set rule gave 60–80%. The first certifiable candidate needs zero errors among the top 79 answers (δ′ = δ/200), and one early error ends the scan.
  - Fixed-sequence testing (strict → loose, stop at the first failure) already controls error at full δ (Learn-then-Test), and Bonferroni alone already makes any passing τ valid.
  - Options:
    - (i) A small fixed grid of 10–20 τ values or coverage levels set before seeing labels, with δ/K and no early stop.
    - (ii) Fixed-sequence at full δ, strict → loose with early stop, starting from a pre-registered minimum n or coverage.
    - (iii) SGR binary search with δ/⌈log₂ N⌉ (Geifman & El-Yaniv 2017).
    - (iv) Keep the literal rule and report its conservativeness as a finding.
  - I lean towards (ii) or (iii): both are standard and give the same guarantee. The default is unchanged until you decide.
- **Q2:** Should the hand-set rule also stop at the first failure, so the two rules differ only in observed risk vs bound?
- **Q3:** Is skipping uncertifiable candidates (Deviation 1) accepted as the reading of §6 step 5?
- **Q4:** If α is below the irreducible wrong-vote rate (e.g. α = 5% with about 5% wrong top-5 votes), should we report "not certifiable by design", as §9 does for recalibration?
- Still to implement for M2 (not part of M0):
  - r₁/r₂/r₃ and split assertions, with their CLAUDE.md tests.
  - FPR@95%TPR, selective macro-F1 at 80% coverage, and operating-point metrics at a frozen τ.
  - Bootstrap CIs and paired Wilcoxon.

## Files changed
- New: `Dockerfile`, `.dockerignore`, `Makefile`, `requirements.txt`, `requirements.lock.txt`, `pyproject.toml`, `REPRODUCE.md`, `configs/README.md`, `src/refusal/__init__.py`, `src/refusal/metrics.py`, `tests/test_metrics.py`, `scripts/.gitkeep`, `results/.gitkeep`, `reports/M0_environment.md`
- Changed: `data/MANIFEST.yaml` (schema documented, no sources yet)
