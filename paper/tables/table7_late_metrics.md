Table 7. Late metrics (M6e; planned in §12, computed after all other results were known), PathoROB study, primary score per encoder; ranges over the three difficulty levels of the mean over 10 splits. Macro-F1 of the top-5 vote on match queries with no refusal and at 80% coverage; FPIR / FNIR at the frozen risk-controlled threshold, α = 20% (an uncertified split refuses everything: FPIR 0, FNIR 100%).

| Encoder | Score | Macro-F1, seen: no refusal → 80% coverage | Macro-F1, unseen: no refusal → 80% coverage | FPIR (%), seen, α = 20% | FNIR (%), seen, α = 20% | FPIR (%), unseen, α = 20% | FNIR (%), unseen, α = 20% |
|---|---|---|---|---|---|---|---|
| CONCHv1.5 | r₁ | 0.730–0.783 → 0.741–0.792 | 0.695–0.772 → 0.711–0.792 | 2.2–4.3 | 57.1–83.8 | 3.4–6.2 | 62.8–84.0 |
| ResNet-50 | r₃ | 0.501–0.562 → 0.526–0.596 | 0.380–0.437 → 0.399–0.463 | 0.0–0.7 | 94.8–100.0 | 0.0–0.2 | 98.8–100.0 |
| UNI2-h | r₁ | 0.741–0.834 → 0.742–0.840 | 0.704–0.791 → 0.717–0.800 | 3.1–6.9 | 43.6–75.2 | 0.7–4.7 | 54.9–81.3 |
| Virchow2 | r₃ | 0.710–0.802 → 0.739–0.829 | 0.695–0.754 → 0.738–0.799 | 3.9–5.5 | 49.1–82.4 | 6.0–7.5 | 53.2–86.1 |
