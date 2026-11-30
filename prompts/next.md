# Next instructions: M5 — TCGA whole-slide track (methodology §17, v2.16)

First commit `docs/methodology.md` (v2.15 entry + v2.16 with the new §17) and this file on their own: "Docs: methodology v2.16 (§17 M5 design), M5 instructions".

Read §17 fully. Everything in it is fixed. If something in §17 cannot be done as written, stop and ask; do not improvise.

## Phase 0: cloud tooling (local, no rental yet)
I already use this pattern in another project; reproduce it in this repo under `cloud/`:
1. **`cloud/Dockerfile.vast`**: the official `vastai` CLI (pinned version) in its own container. Nothing is installed on Windows.
2. **Keys:**
   - API key in `.secrets/vast_api_key` and the project SSH key in `.secrets/vast_ssh`, in this repo, git-ignored (add `.secrets/` to `.gitignore` and assert it is ignored).
   - I will put the key files there myself; tell me exactly which files you need.
   - Mount them read-only into that one container; never print keys or the machine's key in chat or logs.
3. **Scripts:**
   - `cloud/vast.sh` (search offers, create, show, destroy) and `cloud/ssh.sh` (rsync code and job list in; results out; start jobs detached).
   - Use the machine's direct IP/port, not the vast relay, for long copies.
4. **Guard** `cloud/guard.sh`, run on my PC every 5 min while a machine is up. It:
   - copies results home every hour;
   - destroys the machine when the job finishes or fails, **only after** the copied result counts match;
   - destroys it at the time limit or credit floor I approved.
5. **Gated weights:**
   - On the machine, read `HF_TOKEN` from a separate, read-only, fine-grained token that I will create for this job.
   - Never copy weights, slides or tokens home or into git.
6. **Rental rule:** do not rent anything until I approve a rule. Propose one (e.g. "≥ 24 GB GPU, ≥ 500 GB disk, ≤ $0.60/h, reliability ≥ 0.98, total cap $40, time limit 24 h"), with a cost and time estimate for each phase. After my OK, rent only within it.
7. **Recommended vast.ai balance (I top up myself; you never touch billing).** Give it at the end of Phase 1, when the slide list and sizes are known, together with the rental rule:
   - **Inputs:** current prices from a read-only `vastai search offers` (no rental) for machines matching the proposed rule; the number of selected slides and their total size from the GDC metadata; your time-per-slide estimate.
   - **Cost lines:** GPU hours for the smoke test and for the full extraction; disk/storage charges (they also run while a machine is stopped); the host's inbound and outbound bandwidth price per TB (downloading the slides from GDC can cost money on some hosts); setup time (image pull, weight download, TRIDENT features); retries for failed slides.
   - **Output:** a small table with low / expected / high cost per phase, the **recommended top-up** (high estimate + about 25% margin, rounded up to the next $5), and the **credit floor** the guard will use.
   - After the Phase 2 smoke test, recompute the table with the measured numbers and tell me whether I need to add more before Phase 3.

## Phase 1: selection and pre-registration (local, metadata only)
1. **Selection:** `scripts/m5_select.py` exactly as §17:
   - GDC metadata only;
   - patients not in PathoROB-TCGA (assert);
   - one DX slide per patient;
   - up to 60 per diagnosis, stratified by TSS; seed 5000.
2. **Hospital table:** pin a public TSS → institution table; extend `configs/hospitals_tcga.yaml` (aliases, brokers) for the new sites and list the additions in the report.
3. **Pre-registration commit (on its own):** `configs/m5.yaml` and the committed selection list with GDC file IDs. "M5 pre-registration". No slide or feature is downloaded before this commit.

## Phase 2: smoke test on a rented machine (after my OK on the rule)
- About 10 slides end to end:
  - download → tissue mask → tiling → Yottixel mosaic → features (4 encoders + layers);
  - TRIDENT CONCHv1.5 features → TITAN with layer outputs;
  - the TITAN final-embedding check against `TCGA_TITAN_features.pkl`.
- **Measure:** per-slide time, slide size, throughput and the real cost per 100 slides. Report the projected total vs the cap.
- Destroy the machine at the end. **Stop and show me the projection** before the full run.

## Phase 3: full extraction (after my OK on the projection)
- Process slides in streaming batches: download, encode, delete the raw slide.
- Copy features home only if they are small (mosaic features are about 50 tiles × 4 encoders per slide); otherwise keep them on the machine until Phase 4 finishes, then bring home only results.
- Record a manifest with every slide's SHA-256, feature counts and failures.

## Phase 4: analysis (§17)
1. **Splits and Stages:**
   - splits for seeds 500–509 (same generator and rules), asserted to share no patient with PathoROB-TCGA;
   - Stage 1 and Stage 2 for the four tile encoders (Track M) and TITAN (Track T);
   - TITAN's primary score by the §5 rule, committed before its Stage 2.
2. **Confirmatory family and extension:** the confirmatory family (Holm over TC, ctrl_r1r3, c_r1r3_lcs; Track T: ctrl_r1r3), the secondary CMC comparisons, and the TITAN layer-consensus extension.
3. **Main-study checks:** the RQ1 rule part (including the pooled check), RQ2 with the hospital-cluster bootstrap as primary, and the closed-set sanity check vs Lei 2026 and Alfasly 2025.
4. **Outputs:** `results/m5/` and `paper_numbers.json` keys `m5.*`.
5. **Visualisation code (as in every earlier milestone; CLAUDE.md figures rule):**
   - write `figures/fig_m5.py` and `figures/table_m5.py`, registered in `make figures`, reading only committed result files, with sidecar `.json` files and the hard-coded-number guard test;
   - captions say "M5 (TCGA whole slides, independent patients)".

   Figures:
   - (a) prevalence-standardised risk–coverage curves, seen vs unseen sites, per encoder (Track M) and TITAN (Track T), for the primary score, ctrl_r1r3 and c_r1r3_lcs (TC on Track M);
   - (b) test risk vs α for the frozen risk-controlled thresholds (seen and unseen), against the y = α line;
   - (c) a decision heat map of the confirmatory family: encoder × level × site, one panel per candidate, showing better / not better / not computable;
   - (d) certified coverage at α = 10% and 20% per score and encoder (bars with CIs);
   - (e) the cross-track comparison of the same quantity (r₁ AUROC and certified coverage at α = 10% for the primary score and ctrl_r1r3): PathoROB tile (M2), PathoROB patient mosaic (M2b/vault), TCGA mosaic (M5 Track M), TITAN (M5 Track T);
   - (f) ΔAUROC seen − unseen per encoder with hospital-cluster CIs (RQ2 forest plot);
   - (g) TITAN layer consensus: per-layer vote agreement and the extension's risk–coverage curve;
   - (h) closed-set top-1 / top-5 macro-F1 next to the Lei 2026 and Alfasly 2025 reference values (marked "reported values, different setting").

   Tables: Stage 1 and Stage 2 per track, the confirmatory decisions, the secondary comparisons, the guarantee check, the hospital table additions, and the cost and runtime summary.
6. **Report:** `reports/M5_tcga_slides.md` with the pre-registration hash, costs (time and money), a **compute record for the paper** (provider, GPU model and memory, CPU/RAM/disk, CUDA and driver versions, Docker image digest, GPU-hours per phase and per encoder, total cost), every deviation and the open questions; every table in it is pasted from `figures/out/`.

Reviewer subagent after Phase 1 and at the end; REPRODUCE.md section (incl. how a replicator reruns M5 with their own vast.ai account); commit, push, stop.
