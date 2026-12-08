# CLAIM 2024 checklist (draft)

Checklist for Artificial Intelligence in Medical Imaging, 2024 update (Tejani et al., *Radiol Artif Intell*
2024;6(4):e240300). The item titles follow the published update; check the numbering and wording against the official
form before submission. For each item: the answer (Yes / No / Not applicable), where the manuscript reports it, and the
source in this repository. Section names refer to the planned manuscript and must be updated when it is written.

This study does not train a model: frozen, publicly available encoders retrieve similar cases, and the contribution is
the refusal rule (scores and thresholds with a statistical risk guarantee) and its cross-site behaviour. Items about
training are answered with that in mind.

| # | Item | Answer | Manuscript section | Source / note |
|---|---|---|---|---|
| 1 | Identification as a study of AI methodology, specifying the category of technology | Yes | Title, Abstract | content-based retrieval with frozen foundation-model embeddings + selective prediction (risk-controlled refusal) |
| 2 | Summary of study design, methods, results, and conclusions | Yes | Abstract | structured abstract |
| 3 | Scientific and/or clinical background, intended use and role of the AI approach | Yes | Introduction | case retrieval as decision support; refusal when the archive holds no adequate match (methodology §0–§1) |
| 4 | Study aims, objectives, and hypotheses | Yes | Introduction | RQ1–RQ3 and the decision rules (methodology §1, §13) |
| 5 | Prospective or retrospective study | Yes | Methods: Study design | retrospective analysis of public archives |
| 6 | Study goal | Yes | Methods: Study design | evaluation of refusal rules; pre-registered stages, post-study addition and independent confirmation (M5) (methodology §10, §15c, §17) |
| 7 | Data sources | Yes | Methods: Data | PathoROB-TCGA (Hugging Face, pinned revision); TCGA diagnostic slides from the GDC (Data Release 46.0) (methodology §2, §17; `data/MANIFEST.yaml`) |
| 8 | Inclusion and exclusion criteria | Yes | Methods: Data | PathoROB as published (Tolkach ESCA excluded); M5: patients not in PathoROB, one DX slide per patient, up to 60 per diagnosis stratified by site; analysis set = patients with features in both tracks (methodology §2, §17; M5 report) |
| 9 | Data preprocessing | Yes | Methods: Pipeline | tiles at the published resolution; Yottixel mosaics and TRIDENT patches for M5; encoders' own normalisation (configs/encoders, configs/m5.yaml) |
| 10 | Selection of data subsets | Yes | Methods: Data / Splits | leave-diagnosis-out no-match queries, difficulty levels far / near / very near, Group B hospitals (methodology §7–§8) |
| 11 | De-identification | Yes | Methods: Data; Ethics | public, de-identified TCGA data; no further processing needed |
| 12 | Missing data | Yes | Methods: Data; Results | M5 slides without resolution metadata or features are excluded and not replaced, listed per reason (M5 report, "Cohort, exclusions and hospitals") |
| 13 | Image acquisition protocol | Yes (as available) | Methods: Data | TCGA H&E diagnostic slides from many sites; acquisition not controlled; magnification / mpp from slide metadata |
| 14 | Definition of method(s) used to obtain the reference standard | Yes | Methods: Reference standard | TCGA project diagnosis (PathoROB class labels; M5 GDC diagnosis mapping, configs/diagnoses_tcga.yaml) |
| 15 | Rationale for choosing the reference standard | Yes | Methods: Reference standard | the retrieval vote is judged against the archive's diagnostic labels, as in PathoROB |
| 16 | Source of reference standard annotations | Yes | Methods: Reference standard | TCGA clinical / project annotations; no new annotation |
| 17 | Annotation of test set | Yes | Methods: Reference standard | same source as the archive and calibration sets |
| 18 | Measures of inter- and intrarater variability | Not applicable | — | no new human annotation; TCGA label noise discussed as a limitation |
| 19 | How data were assigned to partitions | Yes | Methods: Splits | archive / calibration / test by patient, stratified by hospital and diagnosis; Group B hospitals held out; 10 seeds per level (methodology §6, §8; `results/splits_v23`, `results/m5/splits`) |
| 20 | Level at which partitions are disjoint | Yes | Methods: Splits | patient (all sets); hospital (unseen-site test vs archive and calibration); asserted in code |
| 21 | Intended sample size | Yes | Methods: Data / Statistics | PathoROB fixed by the benchmark; M5 up to 60 patients per diagnosis, ≥ 60 Group B no-match patients per split (methodology §8, §17); no formal power calculation |
| 22 | Detailed description of model | Yes | Methods: Pipeline | encoders (CONCHv1.5, UNI2-h, Virchow2, ResNet-50, TITAN) with pinned revisions; patient similarity, top-5 vote, refusal scores r1–r3 and combinations (methodology §3, §5, §15c) |
| 23 | Software libraries, frameworks, and packages | Yes | Methods: Implementation | Docker image with pinned base image and `requirements.lock.txt` |
| 24 | Initialization of model parameters | Yes | Methods: Pipeline | published pretrained weights, frozen (no training or fine-tuning) |
| 25 | Details of training approach | Not applicable | — | no training; thresholds are selected on a calibration set (methodology §6) |
| 26 | Method of selecting the final model | Yes | Methods: Thresholds; Primary score | primary score per encoder by a pre-registered rule (lowest Stage 1 AURC, methodology §5); thresholds by fixed-sequence risk control |
| 27 | Ensembling technique | Yes | Methods: Post-study scores | cross-model consensus (CMC) as a secondary multi-model score (methodology §15c) |
| 28 | Metrics of model performance | Yes | Methods: Metrics | risk, coverage, AUROC, AURC, FNIR at fixed FPIR, certified seeds, closed-set macro-F1 (methodology §12) |
| 29 | Statistical measures of significance and uncertainty | Yes | Methods: Statistics | patient and hospital-cluster bootstrap CIs, Wilcoxon over seeds, Holm correction, Clopper–Pearson bounds (methodology §13) |
| 30 | Robustness or sensitivity analysis | Yes | Results; Supplement | scan-start variants, leave-one-hospital-out, diagnosis-standardised ΔAUROC, left-out-patient sensitivity, feature-source sensitivity (M4a, M5 reports) |
| 31 | Methods for explainability or interpretability | Not applicable | — | the refusal scores are themselves interpretable summaries of the retrieved list (closeness, margin, agreement); no saliency methods |
| 32 | Evaluation on internal data | Yes | Results: Stage 1 | seen-hospital test sets |
| 33 | Testing on external data | Yes | Results: Stage 2, M5 | unseen hospitals (Group B) and independent TCGA patients (M5) |
| 34 | Clinical trial registration | Not applicable | — | not a clinical trial; the analysis plan was pre-registered in the repository's methodology (commit-dated amendments) |
| 35 | Numbers of patients or examinations included and excluded | Yes | Results: Data; Fig. (cohort) | `figures/out/data_*`, `m5_cohort`, M5 exclusions table |
| 36 | Demographic and clinical characteristics of cases in each partition | Yes | Results: Data | `figures/out/table_demographics` (from `results/demographics/paper_partitions.csv`; every seed in `partitions_long.csv`): n patients, age median [IQR], % female, missing age / sex, hospitals and diagnoses per partition (cohort; archive / calibration / seen-site / unseen-site test per level; vault; M5 analysis set), TCGA clinical data from the GDC (Data Release 46.0), descriptive only; also `data_hospital_diagnosis`, `m5_splits` |
| 37 | Performance metrics and measures of statistical uncertainty | Yes | Results | every table with 95% CIs (`figures/out/`) |
| 38 | Estimates of diagnostic performance and their precision | Yes | Results | AUROC with CIs; certified risk with Clopper–Pearson bounds |
| 39 | Failure analysis of incorrect results | Yes | Results; Supplement | guarantee failures (pooled check), unseen-site degradation, repairs that fail (RQ3) |
| 40 | Study limitations | Yes | Discussion | methodology §16; vault reuses PathoROB patients; known source hospital assumed |
| 41 | Implications for practice, including intended use and/or clinical role | Yes | Discussion | refusal as a safety layer for retrieval; local recalibration per site |
| 42 | Reference to the full study protocol or additional technical details | Yes | Methods; Data availability | `docs/methodology.md` (versioned), `REPRODUCE.md` |
| 43 | Availability of software, trained model, and/or data | Yes | Code and data availability | `docs/paper_statements.md` |
| 44 | Sources of funding and other support; role of funders | Yes | Funding | `docs/paper_statements.md` **[to confirm]** |
