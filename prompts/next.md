# Next instructions: exploration round X2 (sandbox only), then STOP for the promotion decision

First commit `docs/methodology.md` (v2.12 + v2.13: §15c, single-encoder methods first) and this file on their own: "Docs: methodology v2.12–v2.13 (§15c), X2 instructions".

## Decisions on the X1 questions
- **D1:** CMC is promoted, but as a **secondary, multi-model** analysis (§15c v2.13). LRJ is not promoted.
- **D2:** ctrl_r1r3 is promoted as the **primary single-encoder** candidate (it may be joined or replaced by a single-encoder winner of X2).
- **D3:** yes, use `MahmoodLab/CONCH` (CONCH v1; access already granted; pin the revision and SHA-256; never redistribute) to test ITC fairly.
- **Why the change:** a method that needs four encoders per query can't be used by a study or hospital that runs one model, so single-encoder methods come first.

## X2 — exploration track, sandbox seeds 300–309 only, same rules as X1 (`docs/exploration.md`)
Continue numbering in `explore/LOG.md`. Same yardstick as X1. Compare every idea with the primary score, ctrl_r1r3 and CMC, and mark each as **single-encoder** or **multi-model**.

1. **ITC with CONCH v1:** image tower for tiles, text tower for the diagnosis prompts.
   - It needs CONCH v1 next to the base encoder, so it is multi-model, except when CONCH v1 itself is the base encoder. In that case, also report CONCH v1 as a fifth retrieval encoder (primary score by the §5 rule on the sandbox).
2. **Single-encoder consensus ideas** (the point of X2):
   - **Layer consensus:** extract features from 2–3 intermediate layers of the same encoder (one GPU pass per encoder, storing several layers). Score = agreement of each layer's top-5 vote with the final-layer vote, alone and rank-averaged with the primary score. GPU time for X2 up to about 4 h in total is approved; start with CONCHv1.5 and UNI2-h.
   - **Tile-split consensus:** split the query patient's tiles into random halves (fixed seed, several splits), retrieve with each half, and measure how often the vote stays d̂. CPU only.
   - **Aggregation consensus:** agreement of the vote across patient-similarity aggregations (median of best matches, mean, upper quartile, tile voting). CPU only.
   - **Single-encoder combinations:** rank averages of r₁, r₃, tile consensus and the best of the above (e.g. r₁+r₃+TC), and a single-encoder learned judge using only these signals.
3. **Write `explore/X2_summary.md`:**
   - a table of every X1 + X2 idea with: single-encoder or multi-model; ΔAURC vs primary and vs ctrl_r1r3; certified seeds and coverage at α = 10%; cost.
   - For the best **single-encoder** idea (if it beats ctrl_r1r3), draft `explore/PROMOTION_<idea>.md` with a frozen definition.
   - Same for ITC if it is clearly promising.

**Stop after X2.** Do not create the vault pre-registration or draw seeds 400–409. I decide the final promoted set first. Commit ("X2: …"), push, stop.
