# Next instructions: Exploration round X1 (sandbox — NOT part of the study)

First commit `docs/methodology.md` (my v2.11 entry, already in the working tree), `docs/exploration.md` (new) and this file: "Docs: v2.11 entry; exploration track protocol; X1 instructions".

Read `docs/exploration.md` fully. It defines a separate exploration track with its own rules; the study (`docs/methodology.md`) is closed for now and must not change. Also add to CLAUDE.md a short section "Exploration track" that points to `docs/exploration.md` and repeats its rules 1, 2 and 4 (separation, vault seeds 400–409 never drawn, log everything).

## X1 tasks
1. Create `explore/` (README pointing to `docs/exploration.md`, `LOG.md`, `results/`, `figures/`), and sandbox splits for seeds 300–309 (all levels, same v2.3 generator) with an assertion that no seed 400–409 is ever drawn.
2. Build a small sandbox harness that, for any candidate score, computes the shared yardstick:
   - AUROC and AURC;
   - certified seeds and coverage at α = 10% and 20%;
   - seen and unseen sites, for all four encoders;
   - compared with each encoder's primary score and tile consensus.
   Output tables and quick figures, all titled "EXPLORATION — not a study result".
3. Run all four ideas of `docs/exploration.md` (CMC, ITC, LRJ, SST), iterating freely within the rules:
   - **ITC:** feasibility check first. Report which text encoder is usable. If it needs a new gated access or more than 5 GB, stop that idea and tell me which access is needed; continue with the others.
   - **SST:** CONCHv1.5 first (GPU time up to about 3 h in total is approved).
   - **LRJ:** may use the other ideas' scores as inputs, but is trained only on archive-internal simulations within each split.
4. Log every attempt in `explore/LOG.md`.
5. Write `explore/X1_summary.md`:
   - per idea: best variant, sandbox numbers vs yardstick, cost, verdict (promising / not / blocked);
   - for any promising idea, a draft `explore/PROMOTION_<idea>.md` with a frozen definition.
   Do not touch the vault seeds and do not run anything on the study's seeds.

Commit the exploration work separately from study files ("X1: …"), push, stop.
