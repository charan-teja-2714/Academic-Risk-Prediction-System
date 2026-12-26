# Standalone OULAD Student Performance Prediction Demo

A lightweight **Python Tkinter desktop application** that demonstrates the repository's existing saved **OULAD** machine-learning pipelines without React, Vite, FastAPI, or a database.

> **Research Scope Notice:** These models were trained on the UK Open University Learning Analytics Dataset (OULAD). They are **not** validated for Indian engineering colleges. Online VLE platform engagement is **not** classroom attendance, and model probabilities are **uncalibrated**.

---

## Selected Saved Artifacts & Fixed Internal Horizon

Configured in [standalone_oulad_demo/config.py](standalone_oulad_demo/config.py):

- **Fixed Internal Horizon:** Day `120` (highest CV, holdout, and temporal scores in `backend/models/oulad/evaluation_metadata.json`; **not** shown as a selector in the GUI input form).
- **Binary At-Risk Model:** `backend/models/oulad/binary_day_120_xgboost.joblib`
  - Original mapping: `0` = `Pass or Distinction`, `1` = `Fail or Withdrawn`.
  - Selection CV PR-AUC: `0.8765` (Holdout: `0.8693`, Temporal: `0.8420`).
- **Multiclass Final-Result Model:** `backend/models/oulad/multiclass_day_120_random_forest_balanced.joblib`
  - Original mapping: `0` = `Distinction`, `1` = `Pass`, `2` = `Fail`, `3` = `Withdrawn`.
  - Selection CV Macro-F1: `0.5325` (Holdout: `0.5294`, Temporal: `0.4882`).

---

## Requirements

Tested with the repository's existing Python environment (`3.12.6`):

- `tkinter` (bundled with standard Windows Python)
- `joblib`
- `numpy==1.26.4`
- `pandas==2.1.4`
- `scikit-learn==1.3.2`
- `xgboost==2.0.3`

No packages are installed automatically by `demo.py`.

---

## Run Instructions

Launch the desktop GUI:

```powershell
python demo.py
```

Run a non-GUI self-check (validates dependencies, loads both saved models, runs one sample inference):

```powershell
python demo.py --self-check
```

Run the automated test suite:

```powershell
python -m pytest tests/test_standalone_oulad_demo.py -v
```

---

## Limitations

- All 20 granular `vle_clicks_*` activity-type features cannot reasonably be entered manually. They remain missing (`NaN`) and are handled by each saved pipeline's training-fitted median imputer, disclosed openly in the results panel.
- Full 57-feature mapping table: [docs/standalone_oulad_demo_mapping.md](docs/standalone_oulad_demo_mapping.md).
- Predictions are uncalibrated research estimates and must not be used as the sole basis for academic decisions.

