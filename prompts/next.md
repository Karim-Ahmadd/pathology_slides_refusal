# Next instructions: V1 — vault pre-registration and one vault evaluation (§15c v2.14)

First commit `docs/methodology.md` (v2.14) and this file on their own: "Docs: methodology v2.14 (final promoted set), V1 instructions".

## Decisions on the X2 questions
- **E1:** the single-encoder candidates are **ctrl_r1r3** and **c_r1r3_lcs** (frozen as in `explore/PROMOTION_LCS.md`), with Holm over these two. `c_r1r3_tsc` is not promoted: it sits between the two and would add a Holm penalty. It stays in the exploration log.
- **E2:** agreed, ITC is not promoted.
- **E3:** agreed, CMC stays secondary (multi-model).
- **The exploration track is closed for this study.** No more sandbox rounds before the vault.

## V1 tasks (study side; this is a pre-registered evaluation)
1. **Pre-registration commit, on its own, before any vault split is drawn.** Contents: `configs/vault_scores.yaml` and `configs/vault_splits.yaml`, recording:
   - the candidates and their frozen definitions: ctrl_r1r3, c_r1r3_lcs with its exact layers per encoder, and CMC;
   - seeds 400–409, all three levels;
   - α ∈ {5, 10, 20%}, the §6 rules, and the decision rule of §15c (C1 at unseen sites);
   - the primary comparisons (both single-encoder candidates vs the primary score, Holm over 2) and the three secondary comparisons (a)–(c);
   - the bootstraps (patient at seen sites, hospital-cluster at unseen sites) and the guarantee check per candidate.

   Commit message: "Vault pre-registration".
2. **Code:** move the code the candidates need from `explore/` into `src/refusal/` (study code, with unit tests), unchanged in behaviour. Assert that the study implementation reproduces the sandbox values of all three candidates on 2 sandbox splits (bit-identical or ≤ 1e-9). Reuse the existing layer embeddings only if their fingerprint matches the pinned encoders and tile set; otherwise re-extract.
3. **Evaluation, once:**
   - draw seeds 400–409 and assert they differ from every earlier seed (0–9, 100–109, 200–209, 300–309); refuse to run on a dirty tree;
   - run seen and unseen sites for all four encoders: the candidates, each encoder's primary score, and tile consensus for reference;
   - apply the primary and secondary decisions and the guarantee check.
4. **Outputs:** `results/vault/`; tables and figures from `figures/`, labelled "post-study addition (§15c)"; `paper_numbers.json` keys `vault.*`.
5. **Report** `reports/V1_vault.md`. It must include:
   - the pre-registration hash;
   - the primary decision per encoder × level × site;
   - the secondary comparisons (a)–(c);
   - the guarantee check and coverage at α = 10% and 20%;
   - the caveats of §15c;
   - the exploration counts (45 attempts / 50 scores, from `explore/LOG.md`).

Reviewer subagent; REPRODUCE.md section; commit, push, stop. Do not start M5.
