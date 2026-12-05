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

---

## PI decisions after Phase 1 (Dec 2026) — then continue with Phase 2
Methodology **v2.17** amends §17 before any data exist (see the "Amendment (v2.17)" block at the end of §17). Commit it on its own first, together with the matching `configs/m5.yaml` changes and my review note `docs/m5_phase1_review.md` (add it to the README docs list): "M5 pre-data amendment (methodology v2.17)". Then:

1. **Track T coverage: option (b), with an equivalence check.**
   - **First fix the coverage check.** It matched exact paths only. Match by the slide's ID across all folders of the release: 20 of the 83 "missing" KICH slides are in `TCGA/TCGA-RCC/`. My count: 20 present elsewhere, 31 where the release has a different DX slide of the same patient, 32 with no slide of the patient (23 GBM), so **63** need our own extraction. Confirm these numbers, update `trident_coverage.csv` and `configs/m5.yaml`, and add a test.
   - Keep the selected slide (first DX by file name) for both tracks; do not swap it for the slide that happens to be in the release.
   - Note in the report whether the release documents why slides are absent (e.g. quality control); if it excluded slides for quality, say so.
   - Pin the TRIDENT version and the settings the release used (patch size, magnification, segmentation) in `configs/m5.yaml`; if the release's settings cannot be confirmed, stop and ask.
   - In the smoke test, also run our TRIDENT extraction on ≥ 5 slides that are in the release; pass if median patch-feature cosine ≥ 0.99 over matched coordinates and TITAN slide-embedding cosine ≥ 0.99. If it fails, stop and show me; do not mix sources.
   - Record `feature_source` (release / own) per slide, and add the release-only sensitivity analysis to Phase 4 (and to figure/table outputs as a supplementary table).
2. **Hospital mapping:** keep A2, plus the v2.17 rule: any hospital with at least one network-routed patient ("Washington University – X", "BLN – X") is ineligible for Group B. Report how many hospitals and patients this removes from the Group B pool and confirm Group B is still feasible.
3. **SKCM:** no change; report the share of metastatic (06) slides per diagnosis in the M5 report.
4. **Track M details in `configs/m5.yaml`:** approved as written.
5. **Rental rule: approved with one addition** — on-demand (non-interruptible) machines only; add it to `cloud/rule.yaml` and to the create check. Set `approved: true` with `approved_note: "PI OK in chat 2026-12-01: rule as in rule.yaml (+ on-demand only)"`. Limits as proposed (smoke 4 h / $3; full 40 h / $30; credit floor $3).
   - Add the Track T own-extraction time (63 slides + ≥ 5 check slides) to the estimate when you recompute it after the smoke test.
6. **Keys:** I will put `vast_api_key`, `vast_ssh` and `hf_token_m5` in `.secrets/` and top up the account myself. Check only that the files exist and that the CLI can read the credit balance; never print them.
7. **Docker on Git Bash (non-blocking):** put the Docker path handling in one place used by every `make` target (not only `cloud/`), and note it in `REPRODUCE.md` for Windows users.

Then run **Phase 2 (smoke test)** and stop with the measured projection, the TITAN check against `TCGA_TITAN_features.pkl`, the TRIDENT equivalence check, and the recomputed balance table, as before.

---

## PI decisions after Phase 2 (smoke test) — Dec 2026
Smoke test reviewed: Track M 10/10 ok; own TRIDENT = release (6 slides, exact); Group B pool after the network rule 68 hospitals / 816 patients (fine); measured full-run estimate $9.51 expected / $18.22 high. Good work.

**TITAN validity check (methodology v2.18).** The 0.932–0.997 agreement with `TCGA_TITAN_features.pkl` does not by itself show a bug: our own extraction reproduces the release exactly, so the difference is in the input patches, not in our code. But "different patch grid" must be shown, not assumed. Commit methodology v2.18 on its own first ("M5: methodology v2.18 (Track T validity check split)"), then, **locally on CPU (no rental)**:
1. **Code check:** find official TITAN-author patch features for a TCGA slide that is in `TCGA_TITAN_features.pkl` (the TITAN model card / GitHub demo features at the pinned revision). Run our Track T code on exactly those features (same `patch_size_lv0` handling) and compare with the pkl entry: pass if cosine ≥ 0.99. If no official patch features exist anywhere, stop and tell me; do not substitute another check.
2. **Evidence for the input difference:** for that demo slide (and any smoke slide where possible), compare the official patch set with the release's (patch count, coordinates / grid offset, patch size at level 0, magnification). Write what differs in one short table.
3. Report the agreement as descriptive (median and range over all slides in both) in the M5 report; it is not a pass/fail criterion any more.
4. If the code check passes: go on to Phase 3. If it fails: stop and show me.

**Phase 3 (full extraction) is approved**, within the approved rule and limits (full: 40 h / $30; credit floor $3), once the code check passes and I confirm the top-up in the chat. Keep everything else in this file unchanged (streaming batches, manifest with SHA-256, feature counts and failures; slides and weights never copied home). Before renting, confirm the smoke-test instance is gone and no storage is still billed (`vast.sh show`), since destroy failed silently the first time.

---

## Small extra task (any time after the current phase; do not interrupt a running job)
`figures/fig_data.py` (written by the PI's reviewer, uncommitted) draws the Data-section figures from `results/splits_v23/` and `results/m5/selection/selected.csv`: `data_cohort`, `data_hospital_diagnosis`, `data_levels`, `data_splits`, `data_m5_cohort`. Review it against the figures rule, add it to `figures/make_all.py` (before `paper_numbers.py`), run `make figures` in the Docker image and check the five outputs regenerate byte-identically, then commit: "Figures: data-section figures (fig_data.py)".

---

## PI decisions after Phase 3 (Dec 2026) — then run Phase 4
Phase 3 reviewed: 20.1 h, about $5.9; instance 63685005 destroyed and verified; Track T code check passed (v2.18, cosine ≥ 0.9999993) with the input-difference table. Good work on the incident handling (OOM, GDC outages, guard fix); list every incident and fix in the report.

1. **Analysis set: the 1,243 patients with features in BOTH tracks** (Track M 1,245 ok; Track T 1,257 ok; intersection 1,243). Use this one set for Track M and Track T, so both tracks are compared on the same patients (§17 cross-track comparison). Do not replace excluded patients (the selection list is pre-registered).
   - Report the 17 exclusions per diagnosis, hospital and reason (15 Track M: no `mpp` and no objective power in the slide metadata, all from tissue brokers (Indivumed 13, Asterand 2); 3 Track T: missing features (one pyramid-less slide skipped, one TRIDENT failure, one release gap); check the overlap so the total is 17).
   - Sensitivity (supplement only): Track M on its 1,245 and Track T on its 1,257 slides, Stage 1 and the confirmatory results; state whether any conclusion changes.
   - Re-check the §8 / v2.17 Group B rules on the 1,243 (≥ 60 no-match per Group B set; network rule); if a seed cannot be drawn, stop and ask.
2. **Track T agreement (descriptive, v2.18):** report median and range by feature source (release / own) and list the slides below 0.90 (24) with their patch counts; most have small tissue areas. No exclusion based on agreement.
3. **Everything else as §17 / v2.17 / v2.18.** Phase 4 runs on the laptop CPU from the copied features; no further rental. Then the figures (`fig_m5.py`, `table_m5.py`), the report `reports/M5_tcga_slides.md` (with the compute record) and the reviewer subagent, as already instructed.

---

## PI decisions after the M5 split stop (Dec 2026) — methodology v2.19
Good stop: the feasibility diagnostic is exactly what I needed. Decisions (methodology v2.19, §17 "Amendment (v2.19)"):

1. Commit methodology v2.19 on its own first: "M5: methodology v2.19 (split rules for the M5 cohort)".
2. **Seen-site rule:** drop the "every Group A hospital keeps a non-held-out patient" condition. Per split, a calibration / seen-site test patient is kept only if its hospital has ≥ 1 archive patient in that split; others are left out of calibration and seen-site test. Report how many patients per split and level. Make it an option of `refusal.splits` (off by default) and assert that the v2.3 PathoROB splits still regenerate byte-identically.
3. **Group B share:** with (2) on, run the feasibility diagnostic for shares 0.15, 0.20, 0.25, 0.30 (≥ 60 Group B no-match kept; network rule kept; same seeds and attempt limits). Take the **first** share for which all 30 seed × level splits are drawable, use it for all levels, and commit `split_feasibility` for every share tried plus the chosen value in `configs/m5_run.yaml` **before** drawing the final splits. If 0.30 fails, stop and ask.
4. Then draw the splits (seeds 500–509), commit them on their own ("M5 splits drawn (v2.19)"), and continue Phase 4 exactly as instructed. No score, threshold or result before the splits are committed.
5. In the report: the infeasibility finding, the two rule changes, the share chosen, and per split the numbers of archive, calibration, seen-site test, Group B and Group B no-match patients and the left-out patients from (2).

---

## PI review of the M5 report (Dec 2026) — methodology v2.20
Very good report: clear stops, honest incidents, pre-registration order intact. Answers to the open questions:

1. **TITAN layer consensus:** blocks 1, 2, 3 (Python `round`, half to even; keeps all three below the final block); pooling exactly as the vault ViT layers: final norm, then concat(CLS, mean of tissue tokens). Commit methodology v2.20 on its own first, then run the extension, figure (g) and its table row, labelled "pre-specified extension, not a confirmation". No other pooling or block 4.
2. **Left-out patients:** add the supplement sensitivity in v2.20 (the study's diagnosis-standardised ΔAUROC and prevalence-standardised risk on M5, per level), and one sentence on whether any RQ2 / confirmatory conclusion changes.
3. **Alfasly 2025:** our literature notes record ≈ 44% as **top-1 macro-F1** (Yottixel-UNI, 117 subtypes, 23 organs). Add it to figure (h) and the table as "reported value, 117 subtypes (different setting)", next to Lei 2026. I will check the number against the paper's table before the paper is written; keep a `# verify` note in the config, not in the figure.
4. **Guard override:** accepted this time (within the caps, documented, and it saved a re-download), but it must not happen again without asking me. Add to CLAUDE.md under Cost control: "Never edit the guard's state, limits or status files to keep a machine alive; if the guard would destroy a machine you want to keep, stop and ask the PI first." Also: the 19:27 "running normally" message was wrong — in future, check the stall alarm before reporting status.
5. **ResNet-50:** a sentence in the main text plus its rows in the supplement is enough. It is the non-pathology baseline; PathoROB showed the same pattern.

Then: regenerate figures/tables (`make figures`), add the extension and sensitivity to the report as an addendum (do not rewrite the earlier sections), run the reviewer subagent, commit, push, stop.

---

## PI answers to the M5 addendum questions (Dec 2026) — closes M5
1. **Stage 1 target:** yes, the pre-rule seen-test no-match share with the committed thresholds is the intended reading. Supplement only, labelled post hoc; the primary RQ1 result stays 20 met cells, with "17 under the pre-rule case mix" next to it.
2. **Stage 2 target:** no change; keep the existing v2.5 estimators (observed mix). No further variants.
3. **Confirmatory family:** "not re-evaluated" is enough, with the one-line reason (both arms are scored on the same queries, so a case-mix shift enters both). No standardised AURC.
4. **Weighted pooled guarantee check:** no; that would be a new method. One sentence in the limitations.
5. **Generator tie-breaking:** yes, one sentence in the supplement methods (calibration takes the extra patient of odd (hospital, diagnosis) strata, so the M5 seen-site test is smaller than its design share); the realised sizes are already in `m5_splits`. No change to frozen splits.
6. **Alfasly 2025:** I will verify the 0.44 against the paper. In the main closed-set section of the report, add a one-line pointer "superseded by the addendum table" next to the old "≈ 44%" row (do not rewrite the section).
Also in the paper: the four revisions of the left-out sensitivity script are disclosed in the supplement (as in your process note).

Then commit ("M5 closed: PI answers"), push and stop. M5 is complete; do not start anything else.
