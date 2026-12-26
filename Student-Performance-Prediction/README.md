# Student Performance Prediction — Standalone OULAD Demonstration

A self-contained **Python Tkinter desktop application** that demonstrates pre-trained **Open University Learning Analytics Dataset (OULAD)** machine-learning models with zero dependency on React, Vite, FastAPI, or a database.

> **Research Scope Notice:** These models were trained on UK Open University online-learning data. They are **not** validated for Indian engineering colleges. Online platform engagement (VLE clicks) is **not** physical classroom attendance, and probability outputs are **uncalibrated**.

---

## Project Objective

Provide an independent, reproducible desktop demonstration allowing instructors or reviewers to enter student academic and online-engagement information manually and inspect predictions from two leakage-safe trained pipelines:

1. **Binary At-Risk Prediction** (`XGBoost Classifier`)
   - `0`: `Pass or Distinction`
   - `1`: `Fail or Withdrawn`
2. **Four-Class Final-Result Prediction** (`Balanced Random Forest Classifier`)
   - `0`: `Distinction`
   - `1`: `Pass`
   - `2`: `Fail`
   - `3`: `Withdrawn`

---

## Dataset (Not Included)

Raw **OULAD** CSV files are intentionally **excluded** from this repository. Review the dataset's official terms and download directly from the Open University:

- Official source: <https://analyse.kmi.open.ac.uk/open_dataset>
- Expected tables for reproducing training/evaluation:
  - `studentInfo.csv`, `studentRegistration.csv`, `courses.csv`, `assessments.csv`, `studentAssessment.csv`, `vle.csv`, `studentVle.csv`
- Place downloaded files locally inside `data/raw/oulad/` (already ignored by `.gitignore`).

---

## Preprocessing, Feature Engineering & Fixed Internal Horizon

- **Schema & Provenance:** `src/oulad_schema.py` is a verbatim, unmodified copy of the original project's pure-Python schema module defining all 33 human-enterable fields, allowed OULAD category values, exact derived identities, and completeness checks.
- **Total Model Features:** `57` (`51` numeric + `6` categorical), assembled in exact training order.
  - **4 derived features** computed automatically: `has_assessment_submission`, `assess_completion_ratio`, `has_vle_activity`, `vle_days_since_last_click`.
  - **20 granular VLE activity-type click columns (`vle_clicks_*`)** cannot realistically be entered manually; they remain `None`/`NaN` (never fabricated as `0`) and are handled transparently by each saved pipeline's training-fitted `SimpleImputer(strategy="median")`.
- **Saved Pipeline Preprocessing (fitted strictly on training splits):**
  - Numeric: `SimpleImputer(strategy="median")`
  - Categorical: `SimpleImputer(strategy="most_frequent")` + `OneHotEncoder(handle_unknown="ignore")`
- **Fixed Internal Prediction Horizon:** Day `120` (configured internally in `standalone_oulad_demo/config.py`). No horizon selector is shown in the GUI input form. This represents an OULAD online-course cutoff, **not** an Indian semester duration.

---

## Model Training, Selection & Evaluation

Selection used 5-fold `GroupKFold` cross-validation (grouped by `id_student`, `active_at_cutoff` cohort) recorded in `artifacts/evaluation_metadata.json`:

| Task | Model Artifact | Cutoff | CV Metric | Holdout | Temporal |
| --- | --- | :---: | :---: | :---: | :---: |
| Binary risk | `artifacts/binary/binary_day_120_xgboost.joblib` | Day 120 | **0.8765** (PR-AUC) | 0.8693 | 0.8420 |
| Multiclass outcome | `artifacts/multiclass/multiclass_day_120_random_forest_balanced.joblib` | Day 120 | **0.5325** (Macro-F1) | 0.5294 | 0.4882 |

Full 57-feature mapping table: [docs/standalone_oulad_demo_mapping.md](docs/standalone_oulad_demo_mapping.md).

### Model Artifact Sizes & GitHub Limits

| File | Size | SHA-256 | GitHub Limit |
| --- | :---: | --- | --- |
| `artifacts/binary/binary_day_120_xgboost.joblib` | 0.30 MB | `D9D709E5FB5B7A0460C311E9CB5DA6A7F70F242C5804EB4F143F40B2BBBC0CBE` | OK (< 50 MB) |
| `artifacts/multiclass/multiclass_day_120_random_forest_balanced.joblib` | 54.34 MB | `2E6518F5FF72241F1B7653EFB4EB7D1FF471F321A106BF88DDB760D539659970` | Under 100 MB hard limit (triggers > 50 MB warning; Git LFS optional) |

To track large artifacts with **Git LFS** (optional):
```bash
git lfs install
git lfs track "*.joblib"
```

---

## Manual GUI Inputs & Missing-Value Handling

- Organized into **4 sections**: Student Information, Course & Registration Information, Assessment Information, and Online Learning Engagement (VLE — NOT classroom attendance).
- `10` primary fields appear by default; `23` optional detailed fields expand via checkbox.
- Blank optional fields stay `None`/`NaN` (imputed inside the saved pipeline); required fields (`Previous Attempts`, `Credits Enrolled`, `Assessments Due`, `Assessments Submitted`) block inference if missing.
- Every prediction reports:
  - Data completeness tier (`partial_core_oulad` or `limited_missing_vle`).
  - Exact count of derived and pipeline-imputed features.
  - Explicit **uncalibrated probability** warning.

---

## Limitations for Indian Engineering-College Use

- OULAD represents UK Open University distance/online courses — **not** campus-based Indian engineering programmes.
- Physical classroom attendance cannot be substituted for OULAD VLE click counts.
- OULAD assessment scores are not automatically equivalent to university internal assessment marks or SGPA/CGPA.
- Do **not** deploy these models for real institutional student decisions without collecting local data, obtaining ethics/institutional approval, retraining, calibrating, and validating independently.

---

## Installation & Execution

Requires **Python 3.12** (tested on `3.12.6`) with `tkinter` (bundled with standard Windows/macOS Python).

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Launch the desktop GUI:

```powershell
python demo.py
```

Run a non-GUI self-check (validates dependencies, loads both models, runs one sample inference):

```powershell
python demo.py --self-check
```

Run the automated test suite (install `pytest` first if not installed):

```powershell
pip install pytest
python -m pytest tests/test_standalone_oulad_demo.py -v
```

