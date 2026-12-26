# Standalone OULAD Desktop Demo — Model & Feature Mapping Audit

**Scope:** Open University Learning Analytics Dataset (OULAD) research demonstration only.  
**Not Validated For:** Indian engineering-college academic prediction. Online VLE platform activity is **NOT** physical classroom attendance, and OULAD assessment scores are **NOT** equivalent to college internal marks.

---

## 1. Selected Model Artifacts & Fixed Internal Horizon

Evaluated from `backend/models/oulad/evaluation_metadata.json` (`active_at_cutoff` cohort, 5-fold GroupKFold CV grouped by `id_student`):

| Prediction Horizon | Binary XGBoost (`cv_pr_auc_mean` / Holdout / Temporal) | Multiclass Balanced RF (`cv_macro_f1_mean` / Holdout / Temporal) |
| --- | --- | --- |
| Day 28 | 0.7710 / 0.7723 / 0.7183 | 0.4407 / 0.4514 / 0.3947 |
| Day 60 | 0.8224 / 0.8182 / 0.7746 | 0.4871 / 0.4867 / 0.4372 |
| Day 90 | 0.8468 / 0.8511 / 0.8123 | 0.5078 / 0.5131 / 0.4655 |
| **Day 120 (Selected)** | **0.8765 / 0.8693 / 0.8420** | **0.5325 / 0.5294 / 0.4882** |

- **Binary At-Risk Artifact:** `backend/models/oulad/binary_day_120_xgboost.joblib`
  - Exact class mapping (`model_config.json`): `0` = `Pass or Distinction`, `1` = `Fail or Withdrawn`.
- **Multiclass Final-Result Artifact:** `backend/models/oulad/multiclass_day_120_random_forest_balanced.joblib`
  - Exact class mapping (`model_config.json`): `0` = `Distinction`, `1` = `Pass`, `2` = `Fail`, `3` = `Withdrawn`.
- **Horizon Handling:** Fixed internally at `INTERNAL_HORIZON_DAY = 120` in `standalone_oulad_demo/config.py`. No horizon selector (`Day 28`, `Day 60`, `Day 90`, `Day 120`) appears in the GUI input form. This cutoff represents an OULAD online-course day, not an Indian semester duration.
- **Calibration Status:** Probabilities from both models are **uncalibrated**.

---

## 2. Complete 57-Feature Mapping Table

All 57 features verified directly against `backend/models/oulad/feature_metadata.json` and reused via `backend/app/services/oulad_schema.py::derive_and_assemble_features()`.

### A. 33 Human-Enterable GUI Fields (10 Primary + 23 Optional Detailed)

| User-friendly field | Original feature(s) | Transformation | Model compatibility |
| --- | --- | --- | --- |
| Age Group *(primary)* | `age_band` | Exact dropdown (`0-35`, `35-55`, `55<=`); blank → `NaN` (`most_frequent` imputer) | Both models |
| Gender *(optional)* | `gender` | Exact dropdown (`F`, `M`); blank → `NaN` | Both models |
| Highest Education *(optional)* | `highest_education` | Exact OULAD category dropdown; blank → `NaN` | Both models |
| Socioeconomic Band (IMD) *(optional)* | `imd_band` | Exact UK IMD band dropdown; blank → `NaN` | Both models |
| Region *(optional)* | `region` | Exact UK/Ireland region dropdown; blank → `NaN` | Both models |
| Disability Status *(optional)* | `disability` | Exact dropdown (`N`, `Y`); blank → `NaN` | Both models |
| Previous Attempts *(primary, required)* | `num_of_prev_attempts` | Integer (`0–10`) | Both models |
| Credits Enrolled *(primary, required)* | `studied_credits` | Numeric (`1–1000`) | Both models |
| Course Length (Days) *(optional)* | `module_presentation_length` | Integer (`30–500`); blank → `NaN` | Both models |
| Registration Day *(optional)* | `date_registration` | Numeric (`-400` to `120` internally bounded); blank → `NaN` | Both models |
| Assessments Due *(primary, required)* | `assess_due_count_by_cutoff` | Integer (`0–50`) | Both models |
| Assessments Submitted *(primary, required)* | `assess_submitted_count` | Integer (`0–50`); exact `0` derives zero counts for dependent counts | Both models |
| Average Assessment Score *(primary)* | `assess_mean_score` | Numeric (`0–100`); blank → `NaN` | Both models |
| Latest Assessment Score *(primary)* | `assess_latest_score` | Numeric (`0–100`); blank → `NaN` | Both models |
| Assessments Graded *(optional)* | `assess_scored_count` | Integer (`0–50`, `<= submitted`); blank → `NaN` (unless `submitted == 0`) | Both models |
| Carried-Forward Assessments *(optional)* | `assess_banked_count` | Integer (`0–50`); blank → `NaN` (unless `submitted == 0`) | Both models |
| Due Assessments Completed *(optional)* | `assess_due_submitted_count` | Integer (`0–50`, `<= due`); blank → `NaN` (unless `submitted == 0`) | Both models |
| Late Submissions *(optional)* | `assess_late_submitted_count` | Integer (`0–50`, `<= submitted`); blank → `NaN` (unless `submitted == 0`) | Both models |
| Lowest Assessment Score *(optional)* | `assess_min_score` | Numeric (`0–100`, `<= mean <= max`); blank → `NaN` | Both models |
| Highest Assessment Score *(optional)* | `assess_max_score` | Numeric (`0–100`); blank → `NaN` | Both models |
| Score Consistency (Std Dev) *(optional)* | `assess_score_std` | Numeric (`0–100`); blank → `NaN` | Both models |
| Weighted Assessment Score (%) *(optional)* | `assess_weighted_score_pct` | Numeric (`0–100`); blank → `NaN` | Both models |
| Latest Submission Day *(optional)* | `assess_latest_submit_day` | Numeric (`-100` to `120` internally bounded); blank → `NaN` | Both models |
| Average Days Early or Late *(optional)* | `assess_avg_days_early_or_late` | Numeric (`-365` to `120`); blank → `NaN` | Both models |
| Total Learning Activities *(primary)* | `vle_total_clicks` | Integer (`0–100000`, online VLE only — NOT attendance); blank → `NaN` | Both models |
| Active Learning Days *(primary)* | `vle_active_days` | Integer (`0–200`, online VLE only — NOT attendance); blank → `NaN` | Both models |
| Recent Learning Activities *(primary)* | `vle_recent_clicks_14d` | Integer (`0–50000`, `<= total`); blank → `NaN` | Both models |
| Unique Resources Opened *(optional)* | `vle_distinct_resources` | Integer (`0–5000`); blank → `NaN` | Both models |
| Types of Online Activities *(optional)* | `vle_distinct_activity_types` | Integer (`0–20`); blank → `NaN` | Both models |
| Pre-Course Activities *(optional)* | `vle_pre_course_clicks` | Integer (`0–50000`, `<= total`); blank → `NaN` | Both models |
| Recent Active Days (Last 14 Days) *(optional)* | `vle_recent_active_days_14d` | Integer (`0–14`, `<= active days`); blank → `NaN` | Both models |
| First Activity Day *(optional)* | `vle_first_click_day` | Numeric (`-100` to `120`, `<= last`); blank → `NaN` | Both models |
| Last Activity Day *(optional)* | `vle_last_click_day` | Numeric (`-100` to `120` internally bounded); blank → `NaN` | Both models |

### B. 4 Automatically Derived Features (Not Asked in GUI)

| Derived Feature | Exact Derivation (from `oulad_schema.py`) |
| --- | --- |
| `has_assessment_submission` | `1` if `assess_submitted_count > 0` else `0` (only when submitted count supplied) |
| `assess_completion_ratio` | `assess_due_submitted_count / assess_due_count_by_cutoff` (when both supplied and due > 0) |
| `has_vle_activity` | `1` if `vle_total_clicks > 0` else `0` (only when total clicks genuinely supplied) |
| `vle_days_since_last_click` | `120 - vle_last_click_day` (only when last click day supplied) |

### C. 20 Granular VLE Activity-Type Features Not Suitable for Manual Entry

Manual users cannot realistically tally platform clicks across 20 separate VLE resource categories:

- `vle_clicks_dataplus`, `vle_clicks_dualpane`, `vle_clicks_externalquiz`, `vle_clicks_folder`, `vle_clicks_forumng`, `vle_clicks_glossary`, `vle_clicks_homepage`, `vle_clicks_htmlactivity`, `vle_clicks_oucollaborate`, `vle_clicks_oucontent`, `vle_clicks_ouelluminate`, `vle_clicks_ouwiki`, `vle_clicks_page`, `vle_clicks_questionnaire`, `vle_clicks_quiz`, `vle_clicks_repeatactivity`, `vle_clicks_resource`, `vle_clicks_sharedsubpage`, `vle_clicks_subpage`, `vle_clicks_url`.

**Handling:** Left strictly as `None` (`np.nan`) — never filled with arbitrary zeros — and processed by each saved pipeline's training-fitted `SimpleImputer(strategy='median')`. Every prediction result explicitly displays the data-completeness tier (`partial_core_oulad` or `limited_missing_vle`), the exact count of pipeline-imputed features, and a clear warning note.

### D. Unsupported Features Explicitly Excluded

- **Physical classroom attendance percentage / days attended:** Does **not** exist in OULAD and cannot be mapped to VLE clicks.
- **College internal/external exam marks or SGPA/CGPA:** Not part of the OULAD training schema.

