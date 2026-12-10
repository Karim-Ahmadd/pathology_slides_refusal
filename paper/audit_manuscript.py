"""P2: number audit of the manuscript (paper/word/*.docx is read, never edited).

1. Tables 2, 4, 5, 7, 8 of the manuscript: every cell is compared with paper/tables/*.csv (which paper/check_assets.py
   checks against the committed outputs).
2. Every other quantitative claim in the text, captions and Table 6 is listed in CLAIMS below with its class and source
   (each verified against the committed files during P2; see reports/P2_number_audit.md).
Writes paper/audit_claims.csv and reports/P2_number_audit.md.

    python -I paper/audit_manuscript.py      # standard library + pandas only; needs paper/word/<manuscript>.docx
"""

from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path

import pandas as pd

PAPER = Path(__file__).resolve().parent
ROOT = PAPER.parent
DOCX = PAPER / "word" / "Ahmad_Watfa_Manuscript_Elsevier.docx"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
CLASSES = ["MISMATCH", "WORDING", "NOT FOUND", "MATCH", "RANGE CHECK", "DERIVED"]
PRIORITY = {"MISMATCH", "WORDING", "NOT FOUND"}

# (section, quoted sentence (short), manuscript value, class, correct value / check, source, suggested correction)
CLAIMS: list[tuple[str, str, str, str, str, str, str]] = [
    # ---------------- abstract
    ("Abstract", "Using 2,022 TCGA patients from the PathoROB benchmark", "2,022", "MATCH", "2,022",
     "figures/out/table_demographics.csv, row 'PathoROB-TCGA cohort', Patients", ""),
    ("Abstract", "at three levels of difficulty", "3", "MATCH", "far / near / very near", "docs/methodology.md §7", ""),
    ("Abstract", "four frozen encoders", "4", "MATCH", "CONCHv1.5, UNI2-h, Virchow2, ResNet-50", "docs/methodology.md §3", ""),
    ("Abstract", "Without refusal, 50–55% of the answers were incorrect", "50–55%", "WORDING",
     "49.7–54.7% for the three pathology encoders; ResNet-50 66.3–67.4%",
     "figures/out/stage1_patient_baselines.csv, No-refusal risk (%), all rows",
     "\"Without refusal, 50–55% of the answers of the pathology encoders (66–67% for ResNet-50) were incorrect\""),
    ("Abstract", "a hand-set threshold exceeded it in a third to a half of the runs", "a third to a half", "WORDING",
     "33.8–60.0% of certified runs (pathology encoders, α = 10% and 20%)",
     "figures/out/rq1_rule_pooled.csv, patient (v2.3 splits), HS column",
     "\"in a third to 60% of the runs\" (as Section 6.3: 34–60%)"),
    ("Abstract", "from 1–6% to approximately 14–25%", "1–6% → 14–25%", "RANGE CHECK",
     "primary score 1–6% (pathology encoders; seen 3/4/1, unseen 6/6/1); r₁+r₃+layers 14–25% (seen 19/23/14, unseen 22/25/17); ResNet-50 0 excluded",
     "results/vault/eval/decision/scores.csv, coverage_0.1, mean over levels (= figures/out/pres_vault)", ""),
    ("Abstract", "On 1,243 independent patients from 94 hospitals", "1,243; 94", "MATCH", "1,243; 94",
     "figures/out/table_demographics.csv, row 'M5 analysis set'", ""),
    ("Abstract", "the guarantee held", "qualitative", "MATCH",
     "risk-controlled pooled risk ≤ α or CI including α in every M5 cell; never 'above α'",
     "figures/out/m5_guarantee.csv, Rule RC, 'Pooled vs α (patient-cluster CI)'", ""),
    ("Abstract", "the gain was confirmed at the far and near levels", "qualitative", "MATCH",
     "Track M: ctrl_r1r3 5/12 and c_r1r3_lcs 5/12 cells better, all at far / near; none at very near",
     "figures/out/m5_decisions.csv (family confirmatory)", ""),
    # ---------------- introduction and related work (literature values)
    ("1", "top-1 accuracy in oral pathology from 46.5% to 58.5% ... 28 pathologists", "46.5%; 58.5%; 28", "NOT FOUND",
     "literature value (Herdiantoputri et al., 2025); not in the repository", "—", "check against the cited paper"),
    ("1", "top-1 macro-F1 of 0.689 on 60 diagnoses (Lei et al., 2026)", "0.689; 60", "MATCH", "0.689; 60",
     "configs/m5.yaml line 129 (closed_set_sanity.lei_2026)", ""),
    ("1", "excludes all diagnoses with fewer than four patients (Lei et al., 2026)", "four", "NOT FOUND",
     "literature value; not in the repository", "—", "check against the cited paper"),
    ("1", "identified ... with 88–98% accuracy (Kömen et al., 2026)", "88–98%", "NOT FOUND",
     "literature value; not in the repository", "—", "check against the cited paper"),
    ("1", "five training-free repair methods", "5", "MATCH", "Reinhard, centring, ComBat, Z-norm, local recalibration",
     "docs/methodology.md §9", ""),
    ("1", "1,243 independent patients from 94 hospitals", "1,243; 94", "MATCH", "1,243; 94", "figures/out/table_demographics.csv", ""),
    ("2.1", "identify the hospital with 99.95% accuracy (Zech et al., 2018)", "99.95%", "NOT FOUND",
     "literature value; not in the repository", "—", "check against the cited paper"),
    ("2.1", "internal AUC of 0.99 to 0.70–0.76 (DeGrave et al., 2021)", "0.99; 0.70–0.76", "NOT FOUND",
     "literature value; not in the repository", "—", "check against the cited paper"),
    ("2.1", "overestimate generalisation by about 20% (Ong Ly et al., 2024)", "20%", "NOT FOUND",
     "literature value; not in the repository", "—", "check against the cited paper"),
    ("2.2", "four retrieval systems on seven datasets with 2,476 patients (Lahr et al., 2025)", "4; 7; 2,476", "NOT FOUND",
     "literature value; not in the repository", "—", "check against the cited paper"),
    ("2.2", "Fleiss’ κ = 0.131 (Shang et al., 2023)", "0.131", "NOT FOUND",
     "literature value; not in the repository (0.131 elsewhere in the repo is unrelated)", "—", "check against the cited paper"),
    ("2.2", "about 44% top-1 macro-F1 on 117 TCGA subtypes (Alfasly et al., 2025)", "44%; 117", "WORDING",
     "44% and '117 subtypes, 23 organs' are in the repository (mosaic + UNI); its metric is not confirmed to be macro-F1",
     "configs/m5_run.yaml line 92; figures/out/m5_closed_set.md; docs/concepts.md line 67; docs/deviations.md A10 (reviewer correction)",
     "\"about 44% (top-1; the metric is reported as accuracy / F1 depending on the source)\" after checking the cited paper"),
    ("2.2", "among ten pipelines on 9,387 TCGA slides, TITAN achieved 0.689", "10; 9,387; 0.689", "NOT FOUND",
     "0.689 matches configs/m5.yaml; 'ten pipelines' and 9,387 slides are not in the repository", "configs/m5.yaml line 129",
     "check 10 / 9,387 against Lei et al. (2026)"),
    ("2.3", "only one of ten models (De Jong et al., 2025)", "1 of 10", "NOT FOUND", "literature value", "—",
     "check against the cited paper"),
    ("2.3", "weaker models dropped by 6–8% (Kömen et al., 2026)", "6–8%", "NOT FOUND", "literature value", "—",
     "check against the cited paper"),
    ("2.3", "five scanners from 81.8% down to 25.8% (Thiringer et al., 2026)", "5; 81.8%; 25.8%", "NOT FOUND",
     "literature value (81.8 / 25.8 elsewhere in the repo are unrelated)", "—", "check against the cited paper"),
    ("2.4", "from 71.4% to 97.7% (Bhatta et al., 2025)", "71.4%; 97.7%", "MATCH", "71.4% → 97.7%",
     "docs/concepts.md line 203", ""),
    ("2.4", "from 85.3% to 97.5% (Dolezal et al., 2022)", "85.3%; 97.5%", "NOT FOUND", "literature value", "—",
     "check against the cited paper"),
    ("2.5", "by about 28%, against about 19% for stain normalisation (Kömen et al., 2026)", "28%; 19%", "MATCH",
     "ComBat +28%, Reinhard +19%", "docs/methodology.md §9 table", ""),
    # ---------------- method
    ("Table 3", "Wilcoxon p < 0.05; 1 − δ; at least 50%; at most 2 points", "0.05; 50%; 2", "MATCH", "as stated",
     "docs/methodology.md §13 decision rules", ""),
    ("4.1", "30 PathoROB tiles ... up to 50 tiles in a Yottixel style mosaic", "30; 50", "MATCH", "30; max_tiles 50",
     "docs/methodology.md §3a; configs/m5.yaml line 57", ""),
    ("4.4", "100 quantiles of leave-one-patient-out scores ... and −∞", "100", "MATCH", "100 quantiles + −∞",
     "docs/methodology.md §6 step 2", ""),
    ("4.4", "the first one answering at least 10% of calibration queries", "10%", "MATCH", "10% (v2.3)",
     "docs/methodology.md §6 step 4", ""),
    ("4.4", "δ = 0.05 and α ∈ {5, 10, 20}%", "0.05; 5/10/20%", "MATCH", "as stated", "docs/methodology.md §6 step 1", ""),
    ("4.4", "a simulation of 300 synthetic calibration and test samples for each configuration", "300", "MATCH",
     "runs: 300", "results/m2_threshold_simulation/config_simulation.yaml", ""),
    ("4.4", "proportion of experiments with test risk higher than α was smaller than δ", "< 0.05", "MATCH",
     "risk-controlled rules: at most 0.040 (hand-set up to 0.48)", "results/m2_threshold_simulation/simulation.csv", ""),
    ("4.4", "The 10% start finally used lies in between these starts", "10%", "MATCH",
     "simulated: 30% start and n_min start", "docs/deviations.md A8", ""),
    ("4.5", "30 labelled patients ... at least 60 patients in a split", "30; 60", "MATCH", "as stated", "docs/methodology.md §9", ""),
    ("4.5", "by at least half without decreasing closed set accuracy by more than two points", "50%; 2", "MATCH",
     "as stated", "docs/methodology.md §13 (RQ3)", ""),
    # ---------------- data and design
    ("5.1", "60,690 tiles of size 256 x 256 pixels (30 tiles per slide) from 2,023 diagnostic slides of 2,022 patients",
     "60,690; 256; 30; 2,023; 2,022", "MATCH", "as stated", "docs/methodology.md §2 table", ""),
    ("5.1", "21 cancer types ... 26 source centres", "21; 26", "MATCH", "as stated", "docs/methodology.md §2 table", ""),
    ("5.1", "19 hospitals and 4 commercial tissue brokers", "19; 4", "MATCH", "23 canonical sites, 4 brokers",
     "results/splits_v23/*.csv (hospital, broker); configs/hospitals_tcga.yaml", ""),
    ("5.1", "ranging from 23 to 270 patients", "23–270", "MATCH", "READ 23 … BRCA 270",
     "results/m6e_late_metrics/rarity_terciles.csv (dataset study)", ""),
    ("5.1", "four hospitals provided the same four diagnoses", "4 × 4", "MATCH", "TCGA 4×4 design",
     "docs/methodology.md §8; configs/m4a_tcga4x4.yaml", ""),
    ("5.1", "1,260 additional TCGA patients ... (up to 60 per diagnosis)", "1,260; 60", "MATCH", "1,260 selected, 60 per diagnosis",
     "reports/M5_tcga_slides.md (cohort table); docs/paper_statements.md", ""),
    ("5.1", "tiled at 20x", "20x", "MATCH", "read at ≤ 0.5 µm/px (20x equivalent)", "configs/m5.yaml lines 50–51", ""),
    ("5.1", "1,243 patients could be analysed ... 94 hospitals", "1,243; 94", "MATCH", "as stated", "figures/out/table_demographics.csv", ""),
    ("5.1", "we extracted them ourselves ... for the other 62 slides", "62", "MATCH", "62 slides (60 of them in the main set)",
     "reports/M5_tcga_slides.md (Phase 3; 'own' row)", ""),
    ("5.1", "cosine similarity ≥ 0.9999993", "0.9999993", "MATCH", "≥ 0.9999993", "reports/M5_tcga_slides.md (Track T code check)", ""),
    ("5.1", "network intermediary (11 hospitals, 141 patients)", "11; 141", "MATCH", "11 / 141", "figures/out/m5_group_b.md; docs/deviations.md B16", ""),
    ("5.1", "22 of 60 were from metastases", "22 of 60", "MATCH", "22 (37%)", "figures/out/m5_cohort.md (SKCM)", ""),
    ("5.1", "Seventeen patients were removed", "17", "MATCH", "17", "figures/out/m5_exclusions.md", ""),
    ("5.2", "average pooled to 1,024 dimensions ... default resolution of 448 pixels", "1,024; 448", "MATCH", "as stated",
     "configs/encoders/resnet50.yaml; configs/encoders/conch_v15.yaml", ""),
    ("5.3", "For each level there were 10 random splits", "10", "MATCH", "seeds 0–9", "results/splits_v23/", ""),
    ("5.3", "archive, calibration and test set with roughly 60, 20 and 20% respectively", "60 / 20 / 20%", "WORDING",
     "60/20/20 is the split of seen-site MATCH patients (realised 60.0–60.4 / 20.3–20.8 / 19.2–19.4%); no-match patients are split 50/50 into calibration / test, and Group B hospitals are test-only. Of all patients: archive 34–41%, calibration 21–26%, seen-site test 20–24%, Group B 15–20%",
     "results/splits_v23/config_splits.yaml (match_shares, nomatch_shares); results/splits_v23/*_seed*.csv role counts (reviewer correction)",
     "\"Match patients at seen hospitals were split 60/20/20 into archive, calibration and test; no-match patients 50/50 into calibration and test; Group B hospitals provide test queries only\""),
    ("5.3", "Roughly half of the test queries are no-match", "about 50%", "MATCH", "41.4–46.6%",
     "figures/out/stage1_patient_baselines.csv, No-match share (%)", ""),
    ("5.3", "at least 10 patients at the seen hospitals ... at least 60 no-match patients in Group B", "10; 60", "MATCH",
     "as stated", "docs/methodology.md §8", ""),
    ("5.3", "For seed 0 Group B contained 314 patients from 6 hospitals", "314; 6", "MATCH", "314; 6",
     "figures/out/table_demographics.csv, row 'far, seed 0: unseen-site test (Group B)'", ""),
    ("5.5", "seeds 400–409 ... seeds 500–509 ... seeds 200–209 ... seeds 300–309", "seed ranges", "MATCH", "as stated",
     "results/vault/splits, results/m5/splits, results/m7/splits_eval, explore/ (sandbox)", ""),
    ("5.5", "after 45 attempts covering 50 candidate scores", "45; 50", "MATCH", "45 attempts / 50 scores",
     "explore/X2_summary.md line 5; docs/methodology.md v2.14", ""),
    ("5.7", "The method has been updated from v2.0 to v2.20", "v2.0 → v2.20", "MISMATCH",
     "v1 (Oct 2026) → v2.21 (Dec 2026; the M6e late-additions entry)", "docs/methodology.md, Version history",
     "\"The methodology was updated from v1 to v2.21\""),
    ("5.7", "the proportion of Group B was set to 15% (the first possible value in the ordered list 15, 20, 25, 30%)",
     "15%", "MATCH", "0.15 (tried: 0.15)", "figures/out/m5_splits.md; reports/M5_tcga_slides.md", ""),
    ("5.8", "laptop GPU (NVIDIA RTX 3050 Ti, 4 GB) ... about 1.3 TB of whole slide images", "4 GB; 1.3 TB", "MATCH",
     "as stated", "CLAUDE.md (Hardware); docs/release/README.md", ""),
    ("5.8", "Level 1 ... in about 8 minutes", "8 min", "MATCH", "~8 min", "REPRODUCE.md (level 1 row)", ""),
    ("5.8", "able to reproduce 653 of 653 result files byte-identical", "653 of 653", "MISMATCH",
     "687 of 687 (current; 653 was the M6b count)", "REPRODUCE.md level 1 row; reports/P1_paper_assets.md",
     "\"687 of 687 committed files (503 outputs byte-identical; 184 provenance files identical except the commit that ran them)\""),
    ("5.8", "704 of 704 per query result files with zero difference for ResNet-50", "704 of 704", "WORDING",
     "PASS 704/704, max |diff| 0, but the 704 files are all level-2 outputs (per-query tables, thresholds, split metrics), not only per-query files",
     "reports/M6_replication.md line 138", "\"704 of 704 result files (per-query tables, thresholds and split metrics)\" (found by the reviewer)"),
    ("5.8", "minimum cosine similarity 0.9999998", "0.9999998", "MATCH", "0.99999988 (ResNet-50), 0.99999976 (CONCHv1.5)",
     "results/m6_check_resnet50_n300/check.json; results/m6_check_conch_v15_n300/check.json", ""),
    # ---------------- results
    ("6.1", "top-5 macro-F1 ... between 0.71–0.83 ... compared to 0.50–0.56 for ResNet-50", "0.71–0.83; 0.50–0.56",
     "RANGE CHECK", "pathology encoders 0.710–0.834 (9 cells); ResNet-50 0.501–0.562 (3 cells)",
     "figures/out/stage1_patient_baselines.csv, Top-5 macro-F1", ""),
    ("6.1", "53.0% [50.8, 55.3] for CONCHv1.5 at far level", "53.0 [50.8, 55.3]", "MATCH", "53.0 [50.8, 55.3]",
     "figures/out/stage1_patient_baselines.csv, CONCHv1.5 far", ""),
    ("6.1", "50–55% for all pathology encoders and 66–67% for ResNet-50", "50–55%; 66–67%", "RANGE CHECK",
     "49.7–54.7% (9 cells); 66.3–67.4% (3 cells)", "figures/out/stage1_patient_baselines.csv, No-refusal risk (%)", ""),
    ("6.1", "The majority of these incorrect responses corresponded to no-match queries", "> 50%", "DERIVED",
     "no-match share / no-refusal risk = 61–85% of errors (e.g. CONCHv1.5 far 42.6 / 53.0 = 80%; ResNet-50 very near 41.4 / 66.3 = 62%)",
     "figures/out/stage1_patient_baselines.csv", ""),
    ("6.1", "which constitute 41–47% of the test sets", "41–47%", "RANGE CHECK", "41.4–46.6%",
     "figures/out/stage1_patient_baselines.csv, No-match share (%)", ""),
    ("6.1", "from 17.5% ... to 23.4% and 38.4% ... and from 21.3% to 33.0% and 58.0%", "6 values", "MATCH", "as Table 8",
     "paper/tables/table8_rarity.csv (from results/m6e_late_metrics/breakdown_rarity.csv)", ""),
    ("6.1", "CONCHv1.5 at the far level was 41% (seen) and 67% (unseen), compared to 14% and 17%", "41; 67; 14; 17", "MATCH",
     "0.410; 0.672; 0.141; 0.173", "results/m6e_late_metrics/breakdown_rarity.csv (study, primary, conch_v15, far, match)", ""),
    ("6.2", "Both r₂ and r₃ outperform closeness for ResNet-50 at all levels", "6 of 6", "MATCH", "signal met in all 6 ResNet-50 rows",
     "figures/out/rq1_decision.csv (patient v2.3)", ""),
    ("6.2", "Only CONCHv1.5 r₃ at far level and Virchow2 at near level satisfy the condition", "3 rows", "MATCH",
     "CONCHv1.5 far r₃; Virchow2 near r₂ and r₃", "figures/out/rq1_decision.csv", ""),
    ("6.2", "UNI2-h’s r₁ performs better than both at all levels", "6 of 6", "MATCH", "r₂ and r₃ 'worse' on AUROC in all 6 UNI2-h rows",
     "figures/out/rq1_decision.csv", ""),
    ("6.2", "primary scores ... r₁ for CONCHv1.5 and UNI2-h and r₃ for Virchow2 and ResNet-50", "—", "MATCH", "as stated",
     "figures/out/primary_score.json", ""),
    ("6.2", "CONCHv1.5 with r₁ achieves a test risk of 4.3–8.1%", "4.3–8.1%", "RANGE CHECK", "4.32 (far), 5.56 (near), 8.08% (very near)",
     "results/m2b_stage1/summary.csv (conch_v15, r1, risk_controlled, α 0.1, metric risk)", ""),
    ("6.2", "covers only 3.6–11.8% of the queries", "3.6–11.8%", "RANGE CHECK", "3.62, 11.79, 3.66%",
     "results/m2b_stage1/summary.csv (metric coverage, α 0.1)", ""),
    ("6.2", "can be certified in 3 to 7 out of 10 splits for each level", "3–7", "RANGE CHECK", "3 (far), 7 (near), 3 (very near)",
     "results/m2b_stage1/summary.csv (10 − n_not_certifiable)", ""),
    ("6.2", "Coverage increases to 11.0–26.1% for α = 20%", "11.0–26.1%", "RANGE CHECK", "10.97, 26.13, 16.36%",
     "results/m2b_stage1/summary.csv (coverage, α 0.2)", ""),
    ("6.2", "No certification ... ResNet-50 at α = 10% ... Virchow2 at α = 10% and UNI2-h at the very-near level", "0 seeds",
     "MATCH", "n_certified_seeds 0 in those cells (UNI2-h very near: at α = 10%)",
     "results/m6e_late_metrics/operating_point.csv (study, primary, seen)", ""),
    ("6.2", "Mahalanobis ... CONCHv1.5 0.913 vs 0.840, UNI2-h 0.954 vs 0.907, Virchow2 0.940 vs 0.857, ResNet-50 0.744 vs 0.664",
     "8 values", "MATCH", "as stated (far, seen; best of r₁–r₃)", "results/m2b_stage1/summary.csv (metric auroc); docs/deviations.md B5", ""),
    ("6.2", "it was worse than r₁ at the near level for the pathology encoders", "3 cells", "MATCH",
     "0.691 < 0.809; 0.760 < 0.888; 0.733 < 0.747", "results/m2b_stage1/summary.csv (near, auroc)", ""),
    ("6.2", "FPIR remained at or below 0.7% for α = 10% and 7.5% for α = 20%", "0.7%; 7.5%", "MATCH",
     "max 0.7% (α 10%), 7.5% (α 20%, Virchow2 very near unseen)", "results/m6e_late_metrics/operating_point.csv (study, primary)", ""),
    ("6.2", "FNIR was 79–100% for α = 10% and 44–100% for α = 20%", "79–100%; 44–100%", "RANGE CHECK",
     "α 10%: 79.0–100%; α 20%: 43.6–100% (both sites)", "results/m6e_late_metrics/operating_point.csv", ""),
    ("6.2", "(by 0.001–0.044; confidence interval excluding zero in 17 of 24 cells)", "0.001–0.044; 17/24", "RANGE CHECK",
     "diff 0.001–0.044; diff_lo > 0 in 17 of 24", "results/m6e_late_metrics/selective_f1.csv (study, primary)", ""),
    ("6.2", "e.g. from 0.710 to 0.739 for Virchow2 at the far level", "0.710 → 0.739", "MATCH", "0.710 → 0.739 (seen sites)",
     "figures/out/late_selective_f1.csv", "add \"at seen hospitals\""),
    ("6.3", "0 of 18 runs for CONCHv1.5 and 2 of 20 for UNI2-h at α = 10%, and 2 of 56 and 3 of 64 at α = 20%", "4 counts", "MATCH",
     "0/18; 2/20; 2/56; 3/64", "figures/out/rq1_rule_pooled.csv (patient v2.3, RC)", ""),
    ("6.3", "stayed within the allowed δ = 5% in all cases with sufficient runs (e.g. ... 2 of 20 for UNI2-h)", "≤ 5%", "WORDING",
     "UNI2-h α 10%: 2/20 = 10% [CP 1.2, 31.7]: consistent with δ (CI includes 5%), not below it; UNI2-h α 5% (2/5) is not consistent",
     "figures/out/rq1_rule_pooled.csv, 'RC consistent with ≤ δ'",
     "\"was consistent with δ = 5% (Clopper–Pearson CI including 5%) in every cell with at least 9 runs\""),
    ("6.3", "the proportion of runs where the risk was above α was 34–60%", "34–60%", "RANGE CHECK",
     "33.8–60.0% (pathology encoders, α 10% and 20%); ResNet-50: 4/4 = 100% at α 10%, 47.8% at α 20%; the sentence does not name the encoders",
     "figures/out/rq1_rule_pooled.csv, HS column", "add \"for the pathology encoders\""),
    ("6.3", "Fisher exact test ... p ≤ 0.003 at α = 10% for CONCHv1.5, UNI2-h and Virchow2", "≤ 0.003", "MATCH",
     "0.0016, 0.0030, 0.0016", "figures/out/rq1_rule_pooled.csv", ""),
    ("6.3", "above α in 3 of 79, 2 of 236 and 0 of 110 ... 155 of 463", "4 counts", "DERIVED",
     "sums over 'Seeds with risk > α': 30% start 3/79, n_min start 2/236, SGR 0/110, hand-set without early stop 155/463",
     "figures/out/stage1_patient_level2_sensitivity.csv", ""),
    ("6.4", "point estimates between −0.02 and +0.06", "−0.02 to +0.06", "RANGE CHECK",
     "−0.018 to +0.059 (9 pathology-encoder primary cells)", "figures/out/stage2_main_rq2_decision.csv", ""),
    ("6.4", "Using the pre-registered patient bootstrap, a drop was declared for CONCHv1.5 at near ... and very-near", "2 cells", "WORDING",
     "the patient bootstrap also declared drops for UNI2-h near and Virchow2 far, near and very near (and ResNet-50 at all levels)",
     "figures/out/stage2_main_rq2_decision.csv, 'Degradation declared (§13)'",
     "\"With the patient bootstrap (the pre-registered CI for CONCHv1.5 and ResNet-50), a drop was declared for CONCHv1.5 at near (...) and very near (...); for UNI2-h and Virchow2, whose pre-registered CI is the hospital-cluster bootstrap (v2.6), the patient bootstrap (secondary) also flagged UNI2-h near and Virchow2 at all three levels\" (reviewer correction)"),
    ("6.4", "near (0.048 [0.025, 0.073]) and very-near (0.059 [0.032, 0.085])", "2 CIs", "MATCH", "as stated",
     "figures/out/stage2_main_rq2_decision.csv (CONCHv1.5 r₁)", ""),
    ("6.4", "these confidence intervals contained zero ([−0.025, 0.107] and [−0.046, 0.118])", "2 CIs", "MATCH", "as stated",
     "figures/out/stage2_main_rq2_decision.csv, 'ΔAUROC cluster CI'", ""),
    ("6.4", "Virchow2 at very-near level (0.054 [0.001, 0.197]) ... ResNet-50 at far (0.065 [0.024, 0.126]) and near (0.078 [0.032, 0.160])",
     "3 values + CIs", "MATCH", "as stated (cluster CIs)", "figures/out/stage2_main_rq2_decision.csv", ""),
    ("6.4", "The frozen risk controlled thresholds did not go above α ... in any cell with sufficient certified splits", "0 cells",
     "MATCH", "no counted 'above α' (only 'few seeds, not counted')", "figures/out/stage2_main_rq2_decision.csv, 'Unseen risk'", ""),
    ("6.4", "a drop was concluded in 32 ... 12 ... 24 ... 7", "32; 12; 24; 7 of 48", "MATCH", "as stated",
     "figures/out/stage2_main_rq2_sensitivity.csv", ""),
    ("6.4", "Excluding the largest unseen hospital, the sign ... was preserved for 37 of 48", "37 of 48", "WORDING",
     "37/48 = sign kept when ANY one Group B hospital is left out (each in turn), not only the largest",
     "figures/out/stage2_main_loho.csv, last column",
     "\"Leaving out any one unseen hospital in turn, the sign ... was preserved for 37 of 48 combinations\""),
    ("6.4", "For the balanced 4 × 4 subset ... a drop was concluded in 9 of 64", "9 of 64", "MATCH", "9 / 64",
     "figures/out/stage2_tcga4x4_rq2_decision.csv", ""),
    ("6.4", "smallest adjusted p = 0.072, ResNet-50 vs UNI2-h, proportion of margin lost at the far level", "0.072", "MATCH",
     "0.072", "figures/out/m3_h6_pairs.csv", ""),
    ("6.5", "all 86 repair-cell combinations were tested and found to be “does not work”", "86", "MATCH",
     "86 'does not work' of 204 rows (57 no degradation, 54 not computable, 7 no gap)", "figures/out/stage3_rq3_decision.csv", ""),
    ("6.5", "For the cluster bootstrap, all 16 testable combinations were not successful", "16", "MATCH", "16 'does not work'",
     "figures/out/stage3_rq3_decision.csv, 'RQ3 verdict, cluster'", ""),
    ("6.5", "on average only 1.9 (range 1–3) ... and 1.4 (1–2) for 50", "1.9; 1–3; 1.4; 1–2", "MATCH", "as stated",
     "figures/out/stage3_recalibration.csv", ""),
    ("6.5", "at most 10 of 57 hospital-splits with 30 cases and 18 of 42 with 50 cases ... never for ResNet-50", "10/57; 18/42",
     "RANGE CHECK", "30 cases 0–10 of 57; 50 cases 0–18 of 42; ResNet-50 0 everywhere", "figures/out/stage3_recalibration.csv", ""),
    ("6.5", "For α = 10% it was almost never certifiable", "qualitative", "MATCH", "0/57 (30), 0–3/42 (50), 0/30 (pooled)",
     "figures/out/stage3_recalibration.csv", ""),
    ("6.6", "Just 1 of 36 encoder/level/score combinations satisfied the decision rule", "1 of 36", "MATCH", "1/36",
     "figures/out/m7_decisions.csv; reports/M7_new_scores.md", ""),
    ("6.6", "c₁₃ ... in 7 of 12 ... c₁₃ₗ in 9 of 12", "7/12; 9/12", "MATCH", "as stated", "figures/out/vault_decisions.md", ""),
    ("6.6", "outperformed in all cells for CONCHv1.5 and Virchow2 on all three levels", "12 cells", "MATCH",
     "both candidates better in every CONCHv1.5 and Virchow2 cell", "figures/out/vault_primary.csv, 'Better at site'", ""),
    ("6.6", "with AURC improvements of 0.026–0.112", "0.026–0.112", "RANGE CHECK",
     "ΔAURC −0.026 to −0.112 over CONCHv1.5 and Virchow2, both candidates, both sites (24 rows)", "figures/out/vault_primary.csv", ""),
    ("6.6", "from about 1–6% using the best single score to about 14–25% using the combined scores", "1–6% → 14–25%", "WORDING",
     "14–25% is r₁+r₃+layers only; r₁+r₃ gives 9–20% (pathology encoders)", "results/vault/eval/decision/scores.csv, coverage_0.1",
     "\"... to about 9–20% with c₁₃ and 14–25% with c₁₃ₗ\""),
    ("6.6", "For CONCHv1.5 on unseen hospitals it went from 6% to 22%", "6% → 22%", "MATCH", "6 → 22 (c₁₃ₗ)",
     "figures/out/pres_vault (results/vault/eval/decision/scores.csv)", ""),
    ("6.6", "ResNet-50 could still not be certified at α = 10%", "0", "MATCH", "coverage 0 for every ResNet-50 score",
     "results/vault/eval/decision/scores.csv", ""),
    ("6.6", "improved the AURC for seen hospitals in 8 of 12 cells but never for unseen ... failed ... in all cells", "8/12; 0/12",
     "MATCH", "as stated", "figures/out/vault_secondary.csv; reports/V1_vault.md", ""),
    ("6.6", "superior to the primary score in all 12 cells, but to c₁₃ₗ in only 3 cases (all for ResNet-50)", "12/12; 3/12", "MATCH",
     "as stated", "figures/out/vault_secondary.csv", ""),
    ("6.6", "at four times the extraction cost", "4×", "MATCH", "about 4× extraction", "reports/V1_vault.md", ""),
    ("6.7", "7.7% for CONCHv1.5, 2.4% for UNI2-h, 3.4% for Virchow2 and 5.8% for TITAN", "4 values", "MATCH",
     "0.077, 0.024, 0.034, 0.058", "figures/out/m5_guarantee.csv (RC, α 0.10, pooled risk)", ""),
    ("6.7", "The hand-set rule was above α for TITAN for all α values (Figs. 12–13)", "3 cells", "WORDING",
     "correct (HS 'above α' at 5, 10, 20%), but Figs. 12–13 do not show it: the guarantee check is Supplementary item S25",
     "figures/out/m5_guarantee.csv; paper/supplement/CONTENTS.md (S25)", "replace \"(Figs. 12–13)\" by \"(Supplementary Table S25)\""),
    ("6.7", "c₁₃ and c₁₃ₗ each outperformed the primary score in 5 of 12 encoder-level cells, for the three pathology encoders on the far and near levels",
     "5/12 each", "WORDING",
     "counts correct; not every pathology-encoder far / near cell: c₁₃ misses Virchow2 near, c₁₃ₗ misses CONCHv1.5 far",
     "figures/out/m5_decisions.csv (confirmatory)", "\"... in 5 of 12 cells each, all at the far and near levels of the pathology encoders\""),
    ("6.7", "TITAN performed best in distinguishing match and no-match queries among all encoders", "qualitative", "MATCH",
     "TITAN r₁ AUROC 0.986 / 0.956 / 0.749 (seen) vs best Track M score 0.925 / 0.927 / 0.642",
     "results/m5/eval/main/track_{t,m}/seen/summary.csv", ""),
    ("6.7", "the layer consensus extension even reached up to 28% of answered queries on unseen hospitals", "28%", "MISMATCH",
     "TITAN r₁+r₃+layers: 23.7% (mean over levels, unseen; 40.2% at near); 27.6% is TITAN r₁+r₃ without layers",
     "results/m5/eval/main/track_tl/decision/scores.csv, coverage_0.1",
     "\"TITAN with r₁ + r₃ reached about 28% (with layer consensus 24%) of queries answered under the guarantee at unseen hospitals\""),
    ("6.7", "the combined scores did not pass the test for TITAN", "0/3", "MATCH", "ctrl_r1r3 0/3; layer extension 0/3",
     "figures/out/m5_decisions.csv; figures/out/m5_titan_lcs.md", ""),
    ("6.7", "tile consensus ... failed to reproduce (0 of 12 cells)", "0/12", "MATCH", "0/12", "figures/out/m5_decisions.csv", ""),
    ("6.7", "multi-model consensus again outperformed the primary score in 8 of 12 cells, and c₁₃ₗ only for ResNet-50 (2 of 12)",
     "8/12; 2/12", "MATCH", "as stated", "figures/out/m5_secondary.md", ""),
    ("6.7", "r₁ AUROC at seen hospitals 0.986, 0.956 and 0.749 versus 0.892, 0.871 and 0.642", "6 values", "MATCH", "as stated",
     "results/m5/eval/main/track_{t,m}/seen/summary.csv (r1, auroc); docs/deviations.md B19", ""),
    ("6.7", "Top-1 closed-set macro-F1 ... between 0.59 and 0.90", "0.59–0.90", "MATCH", "0.59–0.90", "figures/out/m5_closed_set.md", ""),
    ("6.7", "changed four degradation flags and one confirmatory decision", "4; 1", "MATCH", "as stated",
     "figures/out/m5_sensitivity.md; docs/deviations.md B13", ""),
    # ---------------- discussion, Table 6, conclusions
    ("7.1", "More than half of the responses were incorrect when no query was refused", "> 50%", "WORDING",
     "49.7–54.7% (pathology encoders; UNI2-h very near 49.7%), 66–67% (ResNet-50)", "figures/out/stage1_patient_baselines.csv",
     "\"About half of the responses ...\""),
    ("Table 6", "H1 ... 50–55% wrong answers without refusal (pathology encoders)", "50–55%", "MATCH", "49.7–54.7%",
     "figures/out/stage1_patient_baselines.csv", ""),
    ("Table 6", "H2 ... combined scores better in 7–9 of 12 vault cells", "7–9 of 12", "MATCH", "7/12, 9/12", "figures/out/vault_decisions.md", ""),
    ("Table 6", "H3 ... except Virchow2 very near", "—", "MATCH", "only pathology-encoder cluster drop: Virchow2 very near",
     "figures/out/stage2_main_rq2_decision.csv, cluster", ""),
    ("Table 6", "H4 ... ResNet-50 drop established at far and near; paired encoder test not significant after Holm", "—", "MATCH",
     "as stated", "figures/out/stage2_main_rq2_decision.csv; figures/out/m3_h6_pairs.csv", ""),
    ("Table 6", "H5 ... no repair met the rule in any cell", "0", "MATCH", "0 'works' (patient and cluster)", "figures/out/stage3_rq3_decision.csv", ""),
    ("7.2", "an entirely separate group of 1,243 patients", "1,243", "MATCH", "1,243", "figures/out/table_demographics.csv", ""),
    ("7.2", "the combined scores increased this to about one in five queries", "≈ 20%", "MATCH", "14–25% (c₁₃ₗ)",
     "results/vault/eval/decision/scores.csv", ""),
    ("7.2", "The hand-set rule overshot its target in a third to a half of its runs", "a third to a half", "WORDING",
     "33.8–60.0%", "figures/out/rq1_rule_pooled.csv", "\"in a third to 60% of its runs\""),
    ("7.2", "vote errors were two to three times higher than for common diagnoses", "2–3×", "DERIVED",
     "rare / common: 38.4 / 17.5 = 2.2 (seen), 58.0 / 21.3 = 2.7 (unseen)", "paper/tables/table8_rarity.csv", ""),
    ("7.3", "This repair lost as much as plain centring, but it moved the hospital mean only slightly", "qualitative", "MATCH",
     "as stated", "reports/M4b_stage3_patient.md lines 15, 195 (oracle addendum)", ""),
    ("8.1", "an independent cohort of 1,243 patients from 94 hospitals", "1,243; 94", "MATCH", "as stated", "figures/out/table_demographics.csv", ""),
    ("8.1", "from a few percent to roughly a fifth of all queries at α = 10%", "few % → ≈ 20%", "MATCH", "1–6% → 14–25%",
     "results/vault/eval/decision/scores.csv", ""),
    ("8.2", "Fleiss' κ = 0.131; Shang et al., 2023", "0.131", "NOT FOUND", "literature value", "—", "check against the cited paper"),
    ("8.2", "about a fifth of the queries with the guarantee at α = 10%", "≈ 20%", "MATCH", "14–25%", "results/vault/eval/decision/scores.csv", ""),
    ("8.2", "after 45 attempts on separate exploration splits", "45", "MATCH", "45", "explore/X2_summary.md", ""),
    # ---------------- found by the reviewer (missed in the first pass)
    ("5.7", "Three optional tests were not performed: a closed-set cross-site test on Camelyon ...", "3", "WORDING",
     "counts match (deviations A4–A6, A12), but Camelyon was a planned data role (methodology v2.2 §2), not an optional test; CHIME and CONCHv1.5 at 224 px were optional",
     "docs/methodology.md §2; docs/deviations.md A4–A6",
     "\"A planned closed-set cross-site check on Camelyon (features extracted, not used for any result) and two optional tests (CHIME, not accessible; CONCHv1.5 at 224 pixels) were not performed\""),
    ("5.7", "Two descriptive scores from the pre-registered set (r₄ and class-normalised closeness) were not calculated", "2", "MATCH",
     "r₄ and CN", "docs/deviations.md A12", ""),
    ("5.7", "Three planned metrics were calculated only after all other results were known", "3", "MATCH",
     "selective macro-F1, breakdown, frozen-threshold FNIR", "docs/deviations.md A1–A3", ""),
    ("Abstract / 8.1", "kept the error rate below its target on new test patients", "qualitative", "WORDING",
     "holds at α = 10% and 20% (Fig. 8); at α = 5% UNI2-h (2/5 runs) is not consistent with δ, and α = 5% is rarely certifiable",
     "figures/out/rq1_rule_pooled.csv", "add \"at α = 10% and 20%\""),
    ("6.5", "all 86 repair-cell combinations were tested", "86", "WORDING",
     "86 'does not work' is right; 54 further combinations were not computable (< 3 seeds) and 57 had no declared degradation",
     "figures/out/stage3_rq3_decision.csv", "\"all 86 testable combinations (54 more were not computable)\""),
    ("Fig. 8", "at alpha = 10% and 20% ... patient-cluster bootstrap 95% CI", "10/20%", "MATCH", "as plotted",
     "figures/fig_presentation.py (pres_rq1_guarantee)", ""),
    ("Fig. 10", "(alpha = 20%; Z-norm and local recalibration) ... patient-bootstrap 95% CI", "20%", "MATCH", "α = 0.2",
     "figures/fig_stage3.py line 46", ""),
    ("Fig. 13", "alpha = 10% (top) and 20% (bottom) ... patient-bootstrap 95% CI", "10/20%", "MATCH", "as plotted",
     "figures/fig_m5.py (m5_fig_coverage)", ""),
    # ---------------- captions and references to the supplement
    ("Fig. 7", "the CIs of the operating points are given in Supplementary Table S04", "S04", "MATCH",
     "S04 = Level-2 metrics, main rules, seen sites", "paper/supplement/CONTENTS.md", ""),
    ("Fig. 11", "seeds 400-409 ... The certified-seed counts are in Supplementary item S22", "S22", "MATCH",
     "S22 = vault certified seeds", "paper/supplement/CONTENTS.md", ""),
]

TABLES = {"table16": "table2_demographics", "table17": "table4_closed_set", "table19": "table5_rq1_signal",
          "table20": "table7_late_metrics", "table18": "table8_rarity"}
LABEL_COLS = {"Partition", "Encoder", "Level", "Score", "Score vs r₁", "Rows"}
NAMES = {"table2_demographics": "Table 2", "table4_closed_set": "Table 4", "table5_rq1_signal": "Table 5",
         "table7_late_metrics": "Table 7", "table8_rarity": "Table 8"}


def docx_tables(path: Path) -> dict[str, list[list[str]]]:
    root = ET.fromstring(zipfile.ZipFile(path).read("word/document.xml"))
    out, n = {}, 0
    for el in root.find(W + "body"):
        if el.tag == W + "tbl":
            n += 1
            rows = []
            for tr in el.iter(W + "tr"):
                rows.append([" ".join("".join(t.text or "" for t in p.iter(W + "t")) for p in tc.iter(W + "p")).strip()
                             for tc in tr.findall(W + "tc")])
            out[f"table{n}"] = rows
    return out


def table_claims() -> list[dict]:
    tabs = docx_tables(DOCX)
    rows = []
    for key, name in TABLES.items():
        doc = tabs[key]
        src = pd.read_csv(PAPER / "tables" / f"{name}.csv", dtype=str, keep_default_na=False)
        assert doc[0] == list(src.columns), f"{name}: header differs: {doc[0]} vs {list(src.columns)}"
        assert len(doc) - 1 == len(src), f"{name}: {len(doc) - 1} rows in the manuscript, {len(src)} in the source"
        for i, (drow, (_, srow)) in enumerate(zip(doc[1:], src.iterrows())):
            for c, v in zip(src.columns, drow):
                if c in LABEL_COLS or not any(ch.isdigit() for ch in srow[c] + v):
                    continue                    # row labels (encoder, level, score names) are not numeric claims
                ok = v == srow[c]
                rows.append({"section": NAMES[name], "quote": f"row {i + 1} ({drow[0]}{', ' + drow[1] if len(drow) > 1 else ''}), column '{c}'",
                             "manuscript_value": v, "class": "MATCH" if ok else "MISMATCH",
                             "correct_value": srow[c], "source": f"paper/tables/{name}.csv row {i + 1}, column '{c}' "
                             "(checked against the committed output by paper/check_assets.py)", "suggestion": "" if ok else f"use {srow[c]}"})
    return rows


def md_table(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(str(v).replace("|", "\\|").replace("\n", " ") for v in r) + " |"
              for r in df.itertuples(index=False)]
    return "\n".join(lines)


def main() -> int:
    text = pd.DataFrame(CLAIMS, columns=["section", "quote", "manuscript_value", "class", "correct_value", "source", "suggestion"])
    tab = pd.DataFrame(table_claims())
    allc = pd.concat([text.assign(kind="text"), tab.assign(kind="table cell")], ignore_index=True)
    allc.insert(0, "id", [f"C{i + 1:03d}" for i in range(len(allc))])
    assert set(allc["class"]) <= set(CLASSES), set(allc["class"]) - set(CLASSES)
    allc.to_csv(PAPER / "audit_claims.csv", index=False, lineterminator="\n")
    counts = Counter(allc["class"])
    pri = allc[allc["class"].isin(PRIORITY)].copy()
    pri["order"] = pri["class"].map({"MISMATCH": 0, "WORDING": 1, "NOT FOUND": 2})
    pri = pri.sort_values(["order", "id"]).drop(columns="order")
    lit = pri["class"].eq("NOT FOUND") & pri["correct_value"].str.startswith("literature")
    (PAPER / "audit_summary.txt").write_text(
        "\n".join(f"{c}: {counts.get(c, 0)}" for c in CLASSES) + f"\ntotal: {len(allc)} (text {len(text)}, table cells {len(tab)})\n"
        f"NOT FOUND that are literature values: {int(lit.sum())}\n", encoding="utf-8", newline="\n")
    (PAPER / "audit_tables.md").write_text(
        "## Items to fix first (MISMATCH, WORDING, NOT FOUND)\n\n"
        + md_table(pri[["id", "class", "section", "quote", "manuscript_value", "correct_value", "source", "suggestion"]])
        + "\n\n## All checked claims\n\n"
        + md_table(allc[["id", "kind", "class", "section", "quote", "manuscript_value", "correct_value", "source"]]) + "\n",
        encoding="utf-8", newline="\n")
    print(dict(counts), len(allc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
