# OULAD SHAP Explainability Report

**Generated (UTC):** `2026-12-22T09:56:42.176177+00:00`  
**Packages:** `shap 0.50.0`, `xgboost 2.0.3`, `scikit-learn 1.3.2`  
**Cohort:** `active_at_cutoff` (Cohort B) | **Background:** `150` rows sampled strictly from `split_group_holdout == 'train'`  
**Evaluation Sample:** `400` rows sampled strictly from `split_group_holdout == 'test'` (seed `42`, zero label-based selection)  

> **Privacy & Non-Causal Notice:** All student examples use anonymized enrollment references (`ENROLL-D*`). No student IDs are exposed. SHAP attributions describe **statistical model contributions**, NOT causal mechanisms, and OULAD cannot identify conceptual, formula, or calculation mistakes. No chatbot or resource recommender is implemented here.

---

## 1. Models Explained & Output Spaces

| Task | Role | Model | Explainer | Output Space / Unit | Source |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Binary Risk | Primary | `xgboost` | `TreeExplainer (interventional)` | `probability` (`P(at_risk=1)`) | Reused `backend/models/oulad/` untouched |
| Binary Risk | Alternative | `random_forest_balanced` | `TreeExplainer (tree_path_dependent)` | `probability` (`P(at_risk=1)`) | Separate `backend/models/oulad_alternatives/` |
| 4-Class Outcome | Primary | `random_forest_balanced` | `TreeExplainer (tree_path_dependent)` | `probability` (4 classes) | Reused `backend/models/oulad/` untouched |
| 4-Class Outcome | Alternative | `xgboost` | `TreeExplainer (interventional)` | `raw_margin` (`log-odds margin`)* | Separate `backend/models/oulad_alternatives/` |

`*` Multiclass `XGBClassifier` (`multi:softprob`) uses `model_output='raw'` because SHAP `TreeExplainer` does not natively support `model_output='probability'` for multi-class softmax boosters; additivity is verified against `predict(..., output_margin=True)`. For `RandomForestClassifier`, `tree_path_dependent` uses the training-set node counts stored in the fitted trees directly, achieving ~`1e-15` additivity and avoiding a float32/64 split-threshold discrepancy (`4.2e-3`) observed in SHAP `interventional` mode on 200-tree `RandomForestClassifier`.

### Alternative Model Exact Reproduction Checks

| Task | Day | Model | Metric | Reproduced | Baseline CSV | Exact Match? |
| :--- | :---: | :--- | :--- | ---: | ---: | :---: |
| `binary` | 28 | `random_forest_balanced` | `pr_auc` | 0.7641 | 0.7641 | YES |
| `multiclass` | 28 | `xgboost` | `macro_f1` | 0.4055 | 0.4055 | YES |
| `binary` | 60 | `random_forest_balanced` | `pr_auc` | 0.8152 | 0.8152 | YES |
| `multiclass` | 60 | `xgboost` | `macro_f1` | 0.4569 | 0.4569 | YES |
| `binary` | 90 | `random_forest_balanced` | `pr_auc` | 0.8430 | 0.8430 | YES |
| `multiclass` | 90 | `xgboost` | `macro_f1` | 0.4790 | 0.4790 | YES |
| `binary` | 120 | `random_forest_balanced` | `pr_auc` | 0.8668 | 0.8668 | YES |
| `multiclass` | 120 | `xgboost` | `macro_f1` | 0.4865 | 0.4865 | YES |

## 2. Additivity & Integrity Verification

| Task | Day | Model | Output Space | Encoded Err | Grouped Err | All Checks |
| :--- | :---: | :--- | :--- | ---: | ---: | :---: |
| `binary` | 28 | `xgboost` | `probability` | 1.469e-07 | 1.469e-07 | PASS |
| `binary` | 28 | `random_forest_balanced` | `probability` | 4.330e-15 | 4.330e-15 | PASS |
| `multiclass` | 28 | `random_forest_balanced` | `probability` | 4.885e-15 | 5.107e-15 | PASS |
| `multiclass` | 28 | `xgboost` | `raw_margin` | 1.932e-06 | 1.932e-06 | PASS |
| `binary` | 60 | `xgboost` | `probability` | 2.239e-07 | 2.239e-07 | PASS |
| `binary` | 60 | `random_forest_balanced` | `probability` | 1.243e-14 | 1.255e-14 | PASS |
| `multiclass` | 60 | `random_forest_balanced` | `probability` | 4.552e-15 | 4.552e-15 | PASS |
| `multiclass` | 60 | `xgboost` | `raw_margin` | 2.489e-06 | 2.489e-06 | PASS |
| `binary` | 90 | `xgboost` | `probability` | 2.077e-07 | 2.077e-07 | PASS |
| `binary` | 90 | `random_forest_balanced` | `probability` | 5.662e-15 | 5.662e-15 | PASS |
| `multiclass` | 90 | `random_forest_balanced` | `probability` | 5.010e-15 | 5.038e-15 | PASS |
| `multiclass` | 90 | `xgboost` | `raw_margin` | 2.425e-06 | 2.425e-06 | PASS |
| `binary` | 120 | `xgboost` | `probability` | 2.149e-07 | 2.149e-07 | PASS |
| `binary` | 120 | `random_forest_balanced` | `probability` | 1.166e-14 | 1.166e-14 | PASS |
| `multiclass` | 120 | `random_forest_balanced` | `probability` | 2.442e-15 | 2.442e-15 | PASS |
| `multiclass` | 120 | `xgboost` | `raw_margin` | 2.001e-06 | 2.001e-06 | PASS |

## 3. Global Top-10 Grouped Features — Binary At-Risk (`xgboost`)

Categorical one-hot columns are summed back to their original feature group (`mean(|sum(SHAP_k)|)`) before ranking so individual categories are not misread as independent academic factors.

### Day 28
| Rank | Feature | Group? | Mean |SHAP| (prob) |
| :---: | :--- | :---: | ---: |
| 1 | `highest_education` | Cat (5) | 0.04934 |
| 2 | `assess_weighted_score_pct` | Num | 0.04597 |
| 3 | `assess_completion_ratio` | Num | 0.04503 |
| 4 | `vle_clicks_page` | Num | 0.03982 |
| 5 | `vle_active_days` | Num | 0.03570 |
| 6 | `assess_avg_days_early_or_late` | Num | 0.02711 |
| 7 | `imd_band` | Cat (10) | 0.02196 |
| 8 | `vle_last_click_day` | Num | 0.02017 |
| 9 | `assess_latest_submit_day` | Num | 0.02013 |
| 10 | `vle_recent_active_days_14d` | Num | 0.01970 |

### Day 60
| Rank | Feature | Group? | Mean |SHAP| (prob) |
| :---: | :--- | :---: | ---: |
| 1 | `assess_completion_ratio` | Num | 0.07246 |
| 2 | `vle_recent_active_days_14d` | Num | 0.04291 |
| 3 | `assess_mean_score` | Num | 0.04167 |
| 4 | `highest_education` | Cat (5) | 0.03265 |
| 5 | `assess_avg_days_early_or_late` | Num | 0.03245 |
| 6 | `assess_weighted_score_pct` | Num | 0.02966 |
| 7 | `vle_clicks_page` | Num | 0.02868 |
| 8 | `assess_latest_score` | Num | 0.02136 |
| 9 | `assess_latest_submit_day` | Num | 0.02005 |
| 10 | `vle_recent_clicks_14d` | Num | 0.01931 |

### Day 90
| Rank | Feature | Group? | Mean |SHAP| (prob) |
| :---: | :--- | :---: | ---: |
| 1 | `assess_completion_ratio` | Num | 0.09660 |
| 2 | `vle_recent_clicks_14d` | Num | 0.04263 |
| 3 | `assess_mean_score` | Num | 0.03853 |
| 4 | `assess_avg_days_early_or_late` | Num | 0.03221 |
| 5 | `assess_weighted_score_pct` | Num | 0.03202 |
| 6 | `highest_education` | Cat (5) | 0.02925 |
| 7 | `vle_last_click_day` | Num | 0.02552 |
| 8 | `vle_recent_active_days_14d` | Num | 0.02481 |
| 9 | `assess_latest_score` | Num | 0.02468 |
| 10 | `vle_clicks_page` | Num | 0.02204 |

### Day 120
| Rank | Feature | Group? | Mean |SHAP| (prob) |
| :---: | :--- | :---: | ---: |
| 1 | `assess_completion_ratio` | Num | 0.10002 |
| 2 | `assess_weighted_score_pct` | Num | 0.04695 |
| 3 | `vle_recent_clicks_14d` | Num | 0.03970 |
| 4 | `vle_recent_active_days_14d` | Num | 0.03893 |
| 5 | `vle_last_click_day` | Num | 0.03515 |
| 6 | `assess_latest_submit_day` | Num | 0.03418 |
| 7 | `assess_mean_score` | Num | 0.02649 |
| 8 | `highest_education` | Cat (5) | 0.02104 |
| 9 | `assess_latest_score` | Num | 0.01808 |
| 10 | `assess_avg_days_early_or_late` | Num | 0.01722 |

## 4. Global Top-8 Grouped Features — 4-Class `Fail` & `Withdrawn` (`random_forest_balanced`)

- **Day 28 — Fail:** `vle_active_days` (0.0172), `highest_education` (0.0138), `vle_clicks_homepage` (0.0121), `assess_mean_score` (0.0114), `assess_min_score` (0.0112), `assess_completion_ratio` (0.0098), `vle_recent_active_days_14d` (0.0097), `assess_weighted_score_pct` (0.0095)
- **Day 28 — Withdrawn:** `assess_completion_ratio` (0.0196), `assess_due_count_by_cutoff` (0.0136), `assess_mean_score` (0.0124), `assess_latest_score` (0.0114), `assess_min_score` (0.0114), `assess_weighted_score_pct` (0.0113), `assess_max_score` (0.0097), `assess_avg_days_early_or_late` (0.0097)
- **Day 60 — Fail:** `assess_mean_score` (0.0222), `assess_latest_score` (0.0170), `assess_weighted_score_pct` (0.0163), `assess_completion_ratio` (0.0161), `assess_min_score` (0.0160), `assess_max_score` (0.0152), `vle_recent_active_days_14d` (0.0141), `vle_active_days` (0.0134)
- **Day 60 — Withdrawn:** `assess_mean_score` (0.0193), `assess_completion_ratio` (0.0169), `assess_latest_score` (0.0154), `assess_weighted_score_pct` (0.0148), `assess_min_score` (0.0135), `assess_max_score` (0.0132), `assess_avg_days_early_or_late` (0.0116), `assess_due_count_by_cutoff` (0.0078)
- **Day 90 — Fail:** `assess_completion_ratio` (0.0296), `assess_mean_score` (0.0244), `assess_weighted_score_pct` (0.0195), `assess_latest_score` (0.0187), `assess_max_score` (0.0165), `vle_recent_clicks_14d` (0.0147), `assess_min_score` (0.0136), `vle_recent_active_days_14d` (0.0131)
- **Day 90 — Withdrawn:** `assess_completion_ratio` (0.0258), `assess_mean_score` (0.0173), `assess_latest_score` (0.0149), `assess_max_score` (0.0143), `assess_weighted_score_pct` (0.0142), `assess_avg_days_early_or_late` (0.0128), `assess_min_score` (0.0110), `vle_recent_clicks_14d` (0.0109)
- **Day 120 — Fail:** `assess_completion_ratio` (0.0295), `vle_recent_clicks_14d` (0.0230), `assess_mean_score` (0.0224), `assess_weighted_score_pct` (0.0202), `vle_last_click_day` (0.0192), `vle_recent_active_days_14d` (0.0184), `vle_days_since_last_click` (0.0164), `assess_max_score` (0.0163)
- **Day 120 — Withdrawn:** `assess_completion_ratio` (0.0357), `assess_weighted_score_pct` (0.0162), `assess_latest_score` (0.0152), `assess_max_score` (0.0150), `assess_mean_score` (0.0141), `vle_recent_clicks_14d` (0.0132), `assess_latest_submit_day` (0.0121), `assess_avg_days_early_or_late` (0.0116)

## 5. Cutoff Comparison — Feature Domain Share (Binary `xgboost`)

| Cutoff | Assessment Performance % | VLE Online Engagement % | Enrollment Context % | Student Background % |
| :---: | ---: | ---: | ---: | ---: |
| Day 28 | 32.69% | 42.09% | 1.79% | 23.42% |
| Day 60 | 46.91% | 39.01% | 1.02% | 13.06% |
| Day 90 | 49.41% | 38.07% | 2.10% | 10.41% |
| Day 120 | 51.68% | 38.97% | 1.21% | 8.15% |

## 6. Sample Individual Faculty-Readable Explanations (Day 60 Binary `xgboost`)

### ENROLL-D60-001 — `highest_predicted_risk`
- **Summary:** [ENROLL-D60-001, Day 60] Predicted outcome: At Risk (1) (model at-risk probability: 99.6%, training baseline: 40.6%).
- **Additivity check:** reconstructed `0.996141` vs actual `0.996141` (err `4.31e-08`)
- **Factors increasing predicted risk:**
  - The observed assessment completion ratio for items due by cutoff (0.00) increased the model's at-risk estimate (SHAP +0.2075 probability).
  - The observed most recent day of online VLE activity (-7.00) increased the model's at-risk estimate (SHAP +0.0690 probability).
  - The observed active online learning days in the past 14 days (0.00) increased the model's at-risk estimate (SHAP +0.0664 probability).
- **Factors decreasing predicted risk:**
  - The observed online VLE clicks on 'homepage' materials (1.00) decreased the model's at-risk estimate (SHAP -0.0091 probability).
  - The observed online VLE clicks on 'page' materials (0.00) decreased the model's at-risk estimate (SHAP -0.0068 probability).
  - The observed variety of VLE activity types accessed (1.00) decreased the model's at-risk estimate (SHAP -0.0053 probability).

### ENROLL-D60-002 — `borderline_risk`
- **Summary:** [ENROLL-D60-002, Day 60] Predicted outcome: Not At Risk (0) (model at-risk probability: 50.0%, training baseline: 40.6%).
- **Additivity check:** reconstructed `0.49995` vs actual `0.49995` (err `1.27e-08`)
- **Factors increasing predicted risk:**
  - The observed online VLE clicks on 'page' materials (10.00) increased the model's at-risk estimate (SHAP +0.1381 probability).
  - The observed deprivation index band (IMD) (0-10%) increased the model's at-risk estimate (SHAP +0.0569 probability).
  - The observed average non-exam assessment score (71.67) increased the model's at-risk estimate (SHAP +0.0461 probability).
- **Factors decreasing predicted risk:**
  - The observed highest prior education level (HE Qualification) decreased the model's at-risk estimate (SHAP -0.0570 probability).
  - The observed assessment completion ratio for items due by cutoff (1.00) decreased the model's at-risk estimate (SHAP -0.0530 probability).
  - The observed average submission timing relative to due dates (days) (-64.67) decreased the model's at-risk estimate (SHAP -0.0490 probability).

### ENROLL-D60-003 — `low_predicted_risk`
- **Summary:** [ENROLL-D60-003, Day 60] Predicted outcome: Not At Risk (0) (model at-risk probability: 2.2%, training baseline: 40.6%).
- **Additivity check:** reconstructed `0.021668` vs actual `0.021668` (err `2.48e-08`)
- **Factors increasing predicted risk:**
  - The observed online VLE clicks on 'page' materials (8.00) increased the model's at-risk estimate (SHAP +0.0337 probability).
  - The observed online VLE clicks on 'forumng' materials (1072.00) increased the model's at-risk estimate (SHAP +0.0090 probability).
  - The observed online VLE clicks on 'homepage' materials (285.00) increased the model's at-risk estimate (SHAP +0.0054 probability).
- **Factors decreasing predicted risk:**
  - The observed active online learning days in the past 14 days (11.00) decreased the model's at-risk estimate (SHAP -0.0641 probability).
  - The observed assessment completion ratio for items due by cutoff (1.00) decreased the model's at-risk estimate (SHAP -0.0447 probability).
  - The observed average submission timing relative to due dates (days) (-126.00) decreased the model's at-risk estimate (SHAP -0.0442 probability).

### ENROLL-D60-004 — `missing_assessment_case`
- **Summary:** [ENROLL-D60-004, Day 60] Predicted outcome: At Risk (1) (model at-risk probability: 99.4%, training baseline: 40.6%).
- **Additivity check:** reconstructed `0.993768` vs actual `0.993768` (err `3.20e-08`)
- **Factors increasing predicted risk:**
  - The observed assessment completion ratio for items due by cutoff (0.00) increased the model's at-risk estimate (SHAP +0.2159 probability).
  - The observed most recent day of online VLE activity (-15.00) increased the model's at-risk estimate (SHAP +0.0747 probability).
  - The observed active online learning days in the past 14 days (0.00) increased the model's at-risk estimate (SHAP +0.0723 probability).
- **Factors decreasing predicted risk:**
  - The observed online VLE clicks on 'homepage' materials (1.00) decreased the model's at-risk estimate (SHAP -0.0120 probability).
  - The observed deprivation index band (IMD) (60-70%) decreased the model's at-risk estimate (SHAP -0.0095 probability).
  - The observed variety of VLE activity types accessed (1.00) decreased the model's at-risk estimate (SHAP -0.0075 probability).

## 7. Artifacts Generated (`reports/oulad_explainability/`)

- `tables/`: encoded & grouped importance CSVs for all 4 models × 4 cutoffs + cutoff comparison CSVs
- `plots/`: grouped bar charts, encoded beeswarm plots, dependence plots (primary binary), cutoff domain-share chart
- `waterfalls/`: anonymized grouped waterfall plots for representative holdout enrollments
- `shap_samples/`: compressed `.npz` SHAP arrays (no `id_student`) for independent auditability
- `individual_explanations.json` & `explainability_metadata.json`

## 8. Limitations

- Interventional TreeSHAP depends on the training-only reference distribution (`n=150`); exact numeric attributions shift slightly if background size/seed changes.
- Correlated features (e.g., `vle_total_clicks`, `vle_active_days`, `vle_distinct_resources`, and `assess_mean_score`/`assess_latest_score`) share credit under SHAP rather than isolating independent causal levers.
- Multiclass XGBoost explanations are in raw log-odds margin space, not probability space.
- OULAD explanations describe UK online courses (2013–2014) and cannot diagnose conceptual/formula/calculation mistakes or measure classroom attendance.
