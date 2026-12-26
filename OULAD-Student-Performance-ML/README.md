# OULAD Student Performance ML

Standalone, research-only machine learning project for **Open University Learning Analytics Dataset (OULAD)** preprocessing, model training, and held-out evaluation.

This project contains **no GUI, web application, API server, or database code**. All paths are resolved relative to this directory via [`config.py`](config.py).

## Scope and Domain Note

- Models are trained and evaluated exclusively on OULAD (online distance-learning records from The Open University, UK).
- VLE clicks measure online platform interactions, **not** physical classroom attendance.
- These research artifacts are **not** validated for Indian engineering-college academic prediction.

## Dataset

Official source: https://analyse.kmi.open.ac.uk/open_dataset

Expected raw CSV files under `datasets/raw/`:

| File | Description |
|---|---|
| `courses.csv` | Module-presentation lengths |
| `assessments.csv` | TMA, CMA, and Exam assessment definitions |
| `vle.csv` | Virtual Learning Environment resource metadata |
| `studentInfo.csv` | Enrollment demographics and 4-class `final_result` |
| `studentRegistration.csv` | Registration and unregistration dates |
| `studentAssessment.csv` | Student assessment submissions and scores |
| `studentVle.csv` | Chunk-streamed student VLE clickstream log (~432.81 MB) |
| `OULAD.names` | Original dataset documentation |

> Note: `datasets/raw/studentVle.csv` is **432.81 MB**, exceeding GitHub's 100 MB single-file limit. Consult OULAD's original CC-BY 4.0 licensing and repository redistribution rules before pushing raw datasets publicly.

## Folder Structure

```text
OULAD-Student-Performance-ML/
├── datasets/
│   ├── raw/                  # Read-only copy of raw OULAD CSVs + OULAD.names
│   └── processed/            # Leakage-safe cutoff feature tables (Days 28, 60, 90, 120)
├── preprocessing/
│   ├── data_loader.py        # Schema-checked loaders + chunked studentVle.csv reader
│   ├── data_cleaning.py      # imd_band normalization, strict joins, cohort filtering, group splits
│   ├── feature_engineering.py# Cutoff-scoped VLE & non-exam assessment aggregations
│   └── preprocess.py         # Full preprocessing runner
├── models/
│   ├── model_config.py       # Verified hyperparameters & ColumnTransformer pipelines
│   ├── train_binary.py       # Binary XGBoost training (5-fold GroupKFold CV + holdout train fit)
│   ├── train_multiclass.py   # 4-class Balanced Random Forest training
│   └── saved_models/         # Copied Day 28/60/90/120 .joblib artifacts & metadata JSONs
├── evaluation/
│   ├── metrics.py            # Accuracy, precision, recall, F1, macro/weighted F1, ROC-AUC, PR-AUC, reports
│   ├── visualizations.py     # Confusion matrix, ROC, PR, and top-20 feature importance PNG plots
│   ├── evaluate_binary.py    # Held-out test evaluation for binary XGBoost
│   └── evaluate_multiclass.py# Held-out test evaluation for 4-class Balanced Random Forest
├── outputs/
│   ├── metrics/              # JSON/CSV metrics and feature importance tables
│   ├── confusion_matrices/   # CSV confusion matrices
│   ├── classification_reports/ # JSON/TXT sklearn classification reports
│   └── plots/                # PNG visualizations
├── utils/
│   └── reproducibility.py    # Global seed control, SHA-256 hashing, JSON/text persistence
├── config.py                 # Centralized paths, schema constants, and 57-feature allowlist
├── main.py                   # CLI entry point
├── requirements.txt          # Python dependencies
└── README.md
```

## Leakage-Safe Preprocessing & Split Design

- **Composite enrollment key:** `(code_module, code_presentation, id_student)`.
- **Formatting fix (in memory only):** `studentInfo.imd_band == "10-20"` normalized to `"10-20%"`.
- **Missing tokens:** `"?"` and `""`.
- **Target encoding:**
  - **Binary:** `0` = `Pass` or `Distinction`, `1` = `Fail` or `Withdrawn`.
  - **Multiclass:** `0` = `Distinction`, `1` = `Pass`, `2` = `Fail`, `3` = `Withdrawn`.
- **57 reviewed predictor features:** `51` numeric + `6` categorical (`gender`, `region`, `highest_education`, `imd_band`, `age_band`, `disability`).
- **Strict leakage controls:**
  - `Exam` assessments excluded from features (`exclude_exam_assessments=True`).
  - Events strictly filtered to `date <= cutoff_day` and `date_submitted <= cutoff_day`.
  - `date_unregistration` is strictly removed from feature matrices and used solely to filter Cohort B (`active_at_cutoff`: keep iff `date_unregistration` is missing or `> cutoff_day`).
  - Preprocessor (`SimpleImputer` + `OneHotEncoder`) is fitted strictly inside the training pipeline.
- **Student-grouped splits (zero student overlap):**
  - `split_group_holdout`: `GroupShuffleSplit(test_size=0.2, random_state=42)` on `id_student`.
  - `split_group_kfold_5`: `GroupKFold(n_splits=5)` on `id_student`.
  - `split_temporal_strict`: Train on `2013B`/`2013J`, test on unseen students in `2014B`/`2014J`.

## Installation

```bash
pip install -r requirements.txt
```

## Usage

Evaluate existing copied saved models on the held-out test split (fast, no retraining):

```bash
python main.py --step evaluate --cutoff 120
python main.py --step evaluate --task binary --cutoff 120
python main.py --step evaluate --task multiclass --cutoff 120
```

Rebuild processed cutoff datasets from raw CSVs (streams 432.81 MB `studentVle.csv` in chunks):

```bash
python main.py --step preprocess
```

Train models explicitly (writes `*_retrained.joblib` unless `--overwrite-models` is supplied):

```bash
python main.py --step train --task both --cutoff 120
python main.py --step train --task binary --cutoff 120
python main.py --step train --task multiclass --cutoff 120 --no-cv
```

Run the full pipeline end-to-end:

```bash
python main.py --step all --cutoff 120
```

