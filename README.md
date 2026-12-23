# Explainable AI-Based Academic Performance and Adaptive Learning System

## Phase 1: Academic Risk Prediction Module

Phase 1 provides an end-to-end faculty analytics workflow: upload student academic records in Excel (`.xlsx`), validate dataset integrity against a configurable academic schema **before** inference, predict final examination scores and 3-class academic risk categories (`Low`, `Moderate`, `High`) using trained versioned ML models, explain individual predictions with genuine **SHAP** attributions, inspect results on an interactive faculty dashboard, and download formatted prediction reports (`.xlsx` and `.csv`).

> **Scope note:** This phase intentionally excludes the chatbot, study planner, recommendation engine, and adaptive quiz system.

---

## Academic Integrity & Dataset Disclosure

> **DEMO / SYNTHETIC MODEL (`v1.0.0`)**
>
> The default pre-trained artifact in `ml_pipeline/artifacts/v1.0.0/` is trained on a **synthetically generated college-style demonstration dataset** (`synthetic_college_demo_v1`, `N = 2,500`, `seed = 42`). It is **NOT** validated on real institutional student outcomes and MUST NOT be used to make real high-stakes academic decisions.
>
> - Demo model usage and demo uploads are explicitly labeled in the **UI**, **API responses**, **model card**, and **downloadable reports**.
> - No prediction probabilities or SHAP values are hardcoded or invented; all values come mathematically from the active trained Scikit-learn / XGBoost pipelines and `shap.LinearExplainer` / `shap.TreeExplainer`.
> - An adapter (`ml_pipeline/uci_adapter.py`) is included for evaluating the real public **UCI Student Performance** dataset (`student-mat.csv` / `student-por.csv`). That dataset contains **Portuguese secondary school** records and is strictly tagged `academic_level = "secondary_school"` so it is never represented as college-level predictive accuracy.

---

## Project Structure

```text
i:/FYP26_27/ABC/
├── config/
│   └── academic_schema.json         # Default configurable Excel data schema
├── ml_pipeline/                     # Standalone ML training & versioning (decoupled from FastAPI)
│   ├── schema.py                    # Feature contract & scale normalization helpers
│   ├── dataset_generator.py         # Reproducible synthetic college demo dataset generator
│   ├── uci_adapter.py               # Optional UCI Student Performance adapter (secondary_school)
│   ├── preprocessing.py             # Leak-free sklearn Pipelines (SimpleImputer + optional StandardScaler)
│   ├── train.py                     # CLI training, 5-fold CV comparison, evaluation & versioning
│   ├── explain.py                   # Real SHAP explainer factory (LinearExplainer / TreeExplainer)
│   ├── registry.py                  # Artifact version registry & active pointer
│   └── artifacts/
│       ├── active_version.json
│       └── v1.0.0/                  # classifier/regressor pipelines, SHAP background, metrics, provenance
├── sample_data/
│   ├── generate_samples.py
│   ├── demo_students_valid.xlsx
│   ├── demo_students_custom_headers.xlsx
│   └── demo_students_with_errors.xlsx
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py                  # FastAPI entrypoint, CORS, startup init, error handling
│   │   ├── config.py                # Paths & runtime settings
│   │   ├── database.py              # SQLite (WAL mode, foreign keys)
│   │   ├── models/schemas.py        # Pydantic API schemas
│   │   ├── services/                # schema_service, excel_validator, model_service, report_service
│   │   └── routers/                 # health, schema, uploads, batches, students
│   └── tests/                       # pytest unit & end-to-end API integration tests
└── frontend/                        # React + Vite + TypeScript + Tailwind CSS + Recharts
    ├── package.json
    ├── vite.config.ts               # Proxies /api -> http://127.0.0.1:8000
    └── src/
        ├── types/api.ts
        ├── api/client.ts
        ├── components/              # layout, common, upload, dashboard, student
        └── pages/                   # DashboardPage, StudentDetailPage, ModelCardPage, SchemaSettingsPage
```

---

## Model Comparison (`v1.0.0` — Synthetic College Demo Dataset)

Leak-free stratified split (`2,000` train / `500` held-out test) performed **before** any imputation or scaling. Model selection uses 5-fold cross-validation inside the training set only; held-out test metrics are reported transparently below.

### Risk Classification (`Low` / `Moderate` / `High`)

| Algorithm | CV Macro F1 | Test Macro F1 | Test ROC-AUC (OvR) | Test High-Risk Recall | Selected |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Logistic Regression | `0.8459` | `0.8190` | `0.9610` | `0.8293` | **Active** (`LinearExplainer`) |
| Random Forest | `0.8334` | `0.8092` | `0.9556` | `0.8476` | — |
| XGBoost | `0.8322` | `0.8194` | `0.9565` | `0.8598` | — |

### Final Exam Score Regression (`0–100` Scale)

| Algorithm | CV RMSE | Test MAE | Test RMSE | Test R² | Selected |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Linear (Ridge) Baseline | `6.5715` | `4.8799` | `6.4245` | `0.9413` | — |
| Random Forest | `6.3660` | `4.9249` | `6.5552` | `0.9388` | — |
| XGBoost | `6.1157` | `4.6526` | `6.2022` | `0.9452` | **Active** (`TreeExplainer`) |

> Thresholds (`< 50` High, `50–64.99` Moderate, `>= 65` Low) are used **strictly during offline ML training** to construct target labels from historical `final_exam_score`. At inference time, risk categories come directly from the trained classifier (`predict` / `predict_proba`), never from hardcoded rules.

---

## Setup & Local Run Instructions

### Prerequisites
- Python **3.11+** (tested on Python 3.12.6)
- Node.js **20+** (tested on Node 22.14.0)

### 1. Install Backend & ML Dependencies

```bash
pip install -r ml_pipeline/requirements.txt
pip install -r backend/requirements.txt
```

### 2. Train / Refresh Versioned ML Artifacts (Optional — `v1.0.0` is pre-generated)

```bash
# Default synthetic college demo model
python -m ml_pipeline.train --version v1.0.0 --dataset-type synthetic_demo --n-samples 2500

# Retrain on real anonymized institutional college data (.xlsx or .csv)
python -m ml_pipeline.train --version v1.1.0 --dataset-type custom \
  --data path/to/institutional_records.xlsx \
  --dataset-label "Institutional CS Cohorts 2022-2025" \
  --academic-level college

# Evaluate on real UCI Student Performance secondary-school dataset (do not claim college accuracy)
python -m ml_pipeline.train --version v1.0.0-uci --dataset-type uci \
  --data path/to/student-mat.csv --no-set-active
```

### 3. Generate Sample Excel Fixtures (Optional — pre-generated in `sample_data/`)

```bash
python -m sample_data.generate_samples
```

### 4. Run Automated Tests

```bash
python -m pytest backend/tests -v
```

### 5. Start FastAPI Backend (`http://127.0.0.1:8000`)

```bash
cd backend
python -m uvicorn app.main:app --reload --port 8000
```

Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

### 6. Install & Start React Frontend (`http://localhost:5173`)

On Windows PowerShell where `npm.ps1` may be restricted by execution policy, use `npm.cmd`:

```bash
cd frontend
npm.cmd install
npm.cmd run dev
```

Open `http://localhost:5173` in your browser. Vite proxies `/api/*` requests directly to `http://127.0.0.1:8000`.

---

## Pre-Processing Excel Validation Rules

Every uploaded `.xlsx` file is validated **before** predictions run:
1. **File Type & Integrity** — verifies `.xlsx` extension, non-empty file, size limit (configurable, default `10 MB`), and unencrypted readable workbook.
2. **Required Columns** — exact or configurable alias matching (e.g., `Roll No` → `student_id`, `IA1` → `internal_assessment_1`, `CGPA` → `previous_gpa`, `Attendance %` → `attendance_pct`), plus interactive manual column mapping override.
3. **Duplicate Student IDs** — blocks processing and lists every duplicate row.
4. **Missing Values** — blocks missing `student_id` / required metadata or excessive missingness; warns transparently when sparse blanks are imputed using the model's fitted training medians.
5. **Score & Numeric Validity** — rejects non-numeric strings (e.g., `"absent"`), non-integer backlogs, and out-of-range scores/GPA relative to the configurable schema.
6. **Attendance Range** — enforces configurable `[min_value, max_value]` (default `0–100%`).

When raw ranges in **Data Schema Config** differ from the trained model's scale (e.g., configuring a `0–4.0` GPA or `0–25` internal exam), values are validated against your institution's raw scale and transparently rescaled linearly to the model's expected feature scale before inference.

---

## Key API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Service health & active model indicator |
| `GET` | `/api/model-info` | Active version metadata, comparison metrics, dataset provenance |
| `GET / PUT` | `/api/schema` | Read or update configurable academic data schema |
| `POST` | `/api/schema/reset` | Reset schema to `config/academic_schema.json` |
| `POST` | `/api/uploads/validate` | Upload `.xlsx` and return pre-processing validation report |
| `POST` | `/api/uploads/demo?variant=valid\|custom_headers\|errors` | Load built-in synthetic demo Excel fixture |
| `POST` | `/api/uploads/{upload_id}/revalidate` | Re-validate with updated worksheet or column mapping overrides |
| `POST` | `/api/uploads/{upload_id}/process` | Run ML inference + SHAP and persist batch to SQLite |
| `GET` | `/api/batches` | List processed prediction batches |
| `GET / DELETE` | `/api/batches/{batch_id}` | Batch KPI summary & chart payloads / delete batch |
| `GET` | `/api/batches/{batch_id}/students` | Paginated, searchable, filterable, sortable student predictions |
| `GET` | `/api/batches/{batch_id}/report?format=xlsx\|csv` | Download styled multi-sheet Excel or CSV report |
| `GET` | `/api/students/{record_id}` | Individual student analysis, probabilities, and exact SHAP breakdown |

