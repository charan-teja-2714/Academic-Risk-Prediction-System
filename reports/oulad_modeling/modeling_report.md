# OULAD Leakage-Safe Baseline Modeling Report

**Generated (UTC):** `2026-12-21T13:25:54.189461+00:00`  
**Random Seed:** `42` | **CV Folds (GroupKFold inside dev train):** `5`  
**Packages:** Python `3.12.6`, scikit-learn `1.3.2`, xgboost `2.0.3`, pandas `2.1.4`, numpy `1.26.4`  

> **Scope & Integrity Notice:** These are **measured baseline benchmark results** on public UK distance-learning OULAD data (2013–2014). **SHAP, resource recommendations, and chatbot features are NOT implemented in this phase.** Do **not** claim production/college-deployment readiness from benchmark scores alone.

---

## 1. Evaluation Cohorts & Class Distributions

- **Cohort A (`all_enrollments`):** Retains all `32,593` enrollments (reference experiment).
- **Cohort B (`active_at_cutoff`):** Retains enrollments where `date_unregistration` is `NaN` OR `date_unregistration > cutoff_day`. `date_unregistration` is used **only** for cohort eligibility and immediately dropped (never a predictor). The `93` `Withdrawn` rows missing `date_unregistration` in raw data are retained in Cohort B rather than dropping them via the future target label.

| Cutoff | Cohort | Rows | Excl. Already Unreg | Null-Unreg Withdrawn Kept | Distinction | Pass | Fail | Withdrawn | At-Risk Rate |
| :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Day 28 | `all_enrollments` | 32,593 | 0 | 93 | 3,024 | 12,361 | 7,052 | 10,156 | 52.80% |
| Day 28 | `active_at_cutoff` | 27,538 | 5,055 | 93 | 3,024 | 12,361 | 7,044 | 5,109 | 44.13% |
| Day 60 | `all_enrollments` | 32,593 | 0 | 93 | 3,024 | 12,361 | 7,052 | 10,156 | 52.80% |
| Day 60 | `active_at_cutoff` | 26,361 | 6,232 | 93 | 3,024 | 12,361 | 7,044 | 3,932 | 41.64% |
| Day 90 | `all_enrollments` | 32,593 | 0 | 93 | 3,024 | 12,361 | 7,052 | 10,156 | 52.80% |
| Day 90 | `active_at_cutoff` | 25,562 | 7,031 | 93 | 3,024 | 12,361 | 7,044 | 3,133 | 39.81% |
| Day 120 | `all_enrollments` | 32,593 | 0 | 93 | 3,024 | 12,361 | 7,052 | 10,156 | 52.80% |
| Day 120 | `active_at_cutoff` | 24,777 | 7,816 | 93 | 3,024 | 12,361 | 7,044 | 2,348 | 37.91% |

## 2. Verified Feature Set & Leakage Controls

- **Predictor count:** `57` (`51` numeric + `6` categorical)
- **Strictly excluded:** `id_student`, `code_module`, `code_presentation`, `final_result`, `target_binary_at_risk`, `split_group_holdout`, `split_group_kfold_5`, `split_temporal_strict`, `date_unregistration`, and any attendance-like field.
- **Preprocessing fit scope:** `SimpleImputer`, `OneHotEncoder(handle_unknown='ignore')`, `StandardScaler` (linear only), and `TrainFoldPercentileClipper` (sensitivity) are inside `sklearn.pipeline.Pipeline`, fitted **strictly** on training splits/folds.
- **Student-group isolation:** Verified `0` `id_student` overlap across every holdout, CV fold, and strict temporal train/test pair (`excluded_overlap = 1,962` rows isolated from temporal test).

## 3. Binary Academic Risk Results (Cohort B — Active at Cutoff, Group Holdout + Dev CV)

Primary focus: **PR-AUC** and **At-Risk Recall** alongside **Precision** (not accuracy alone).

| Cutoff | Model | PR-AUC | ROC-AUC | At-Risk Recall | Precision | F1 | Bal. Acc | Acc | CV PR-AUC (mean±std) |
| :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| Day 28 | `xgboost` | 0.7723 | 0.7919 | 0.6039 | 0.7173 | 0.6557 | 0.7097 | 0.7231 | 0.7710 ± 0.0069 |
| Day 28 | `hist_gradient_boosting` | 0.7695 | 0.7878 | 0.5963 | 0.7177 | 0.6514 | 0.7072 | 0.7212 | 0.7676 ± 0.0053 |
| Day 28 | `random_forest` | 0.7654 | 0.7861 | 0.5715 | 0.7283 | 0.6405 | 0.7031 | 0.7198 | 0.7625 ± 0.0071 |
| Day 28 | `random_forest_balanced` | 0.7641 | 0.7853 | 0.6211 | 0.6991 | 0.6578 | 0.7069 | 0.7177 | 0.7613 ± 0.0064 |
| Day 28 | `logistic_regression` | 0.7627 | 0.7859 | 0.5955 | 0.7102 | 0.6478 | 0.7035 | 0.7172 | 0.7625 ± 0.0060 |
| Day 28 | `logistic_regression_balanced` | 0.7626 | 0.7859 | 0.6781 | 0.6742 | 0.6762 | 0.7120 | 0.7163 | 0.7625 ± 0.0060 |
| Day 28 | `dummy_stratified` | 0.4333 | 0.4927 | 0.4322 | 0.4286 | 0.4304 | 0.4927 | 0.5004 | 0.4427 ± 0.0066 |
| Day 60 | `xgboost` | 0.8182 | 0.8418 | 0.6363 | 0.7808 | 0.7012 | 0.7553 | 0.7761 | 0.8224 ± 0.0112 |
| Day 60 | `random_forest` | 0.8163 | 0.8405 | 0.6104 | 0.7927 | 0.6897 | 0.7490 | 0.7732 | 0.8160 ± 0.0104 |
| Day 60 | `random_forest_balanced` | 0.8152 | 0.8401 | 0.6728 | 0.7538 | 0.7110 | 0.7591 | 0.7742 | 0.8152 ± 0.0105 |
| Day 60 | `hist_gradient_boosting` | 0.8141 | 0.8384 | 0.6280 | 0.7768 | 0.6945 | 0.7505 | 0.7719 | 0.8195 ± 0.0120 |
| Day 60 | `logistic_regression` | 0.8079 | 0.8311 | 0.6238 | 0.7633 | 0.6865 | 0.7439 | 0.7648 | 0.8105 ± 0.0119 |
| Day 60 | `logistic_regression_balanced` | 0.8079 | 0.8311 | 0.7029 | 0.7029 | 0.7029 | 0.7470 | 0.7547 | 0.8104 ± 0.0121 |
| Day 60 | `dummy_stratified` | 0.4152 | 0.5047 | 0.4234 | 0.4184 | 0.4209 | 0.5047 | 0.5189 | 0.4161 ± 0.0079 |
| Day 90 | `xgboost` | 0.8511 | 0.8725 | 0.6647 | 0.8166 | 0.7329 | 0.7835 | 0.8084 | 0.8468 ± 0.0064 |
| Day 90 | `hist_gradient_boosting` | 0.8470 | 0.8703 | 0.6632 | 0.8163 | 0.7318 | 0.7828 | 0.8078 | 0.8441 ± 0.0060 |
| Day 90 | `random_forest` | 0.8437 | 0.8688 | 0.6398 | 0.8223 | 0.7196 | 0.7747 | 0.8029 | 0.8426 ± 0.0054 |
| Day 90 | `random_forest_balanced` | 0.8430 | 0.8687 | 0.6935 | 0.7775 | 0.7331 | 0.7818 | 0.8003 | 0.8413 ± 0.0055 |
| Day 90 | `logistic_regression` | 0.8397 | 0.8637 | 0.6602 | 0.8038 | 0.7249 | 0.7774 | 0.8019 | 0.8357 ± 0.0054 |
| Day 90 | `logistic_regression_balanced` | 0.8392 | 0.8639 | 0.7348 | 0.7312 | 0.7330 | 0.7791 | 0.7883 | 0.8356 ± 0.0053 |
| Day 90 | `dummy_stratified` | 0.3959 | 0.5010 | 0.3990 | 0.3966 | 0.3978 | 0.5010 | 0.5223 | 0.3969 ± 0.0066 |
| Day 120 | `xgboost` | 0.8693 | 0.8911 | 0.6986 | 0.8221 | 0.7553 | 0.8031 | 0.8283 | 0.8765 ± 0.0057 |
| Day 120 | `random_forest_balanced` | 0.8668 | 0.8901 | 0.7220 | 0.7888 | 0.7540 | 0.8020 | 0.8212 | 0.8721 ± 0.0056 |
| Day 120 | `random_forest` | 0.8666 | 0.8900 | 0.6885 | 0.8304 | 0.7528 | 0.8013 | 0.8285 | 0.8726 ± 0.0059 |
| Day 120 | `hist_gradient_boosting` | 0.8666 | 0.8882 | 0.6901 | 0.8265 | 0.7522 | 0.8008 | 0.8275 | 0.8743 ± 0.0061 |
| Day 120 | `logistic_regression` | 0.8598 | 0.8855 | 0.6837 | 0.8158 | 0.7439 | 0.7947 | 0.8215 | 0.8657 ± 0.0063 |
| Day 120 | `logistic_regression_balanced` | 0.8596 | 0.8855 | 0.7567 | 0.7405 | 0.7485 | 0.7973 | 0.8071 | 0.8655 ± 0.0063 |
| Day 120 | `dummy_stratified` | 0.3874 | 0.5163 | 0.3983 | 0.3996 | 0.3989 | 0.5163 | 0.5447 | 0.3794 ± 0.0104 |

## 4. Binary Risk — Cohort A (All Enrollments) Reference & Strict Temporal Split (Cohort B)

### Temporal Generalization (Cohort B: Train `2013B/J` → Unseen-Student Test `2014B/J`)

| Cutoff | Model | Train | Test | PR-AUC | ROC-AUC | At-Risk Recall | Precision | F1 | Bal. Acc |
| :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Day 28 | `random_forest_balanced` | 11,809 | 14,137 | 0.7201 | 0.7619 | 0.6235 | 0.6488 | 0.6359 | 0.6889 |
| Day 28 | `random_forest` | 11,809 | 14,137 | 0.7187 | 0.7610 | 0.5815 | 0.6670 | 0.6213 | 0.6851 |
| Day 28 | `xgboost` | 11,809 | 14,137 | 0.7183 | 0.7638 | 0.5844 | 0.6636 | 0.6215 | 0.6844 |
| Day 28 | `hist_gradient_boosting` | 11,809 | 14,137 | 0.7079 | 0.7574 | 0.5753 | 0.6660 | 0.6174 | 0.6827 |
| Day 28 | `logistic_regression` | 11,809 | 14,137 | 0.6449 | 0.7452 | 0.5599 | 0.6637 | 0.6074 | 0.6767 |
| Day 28 | `logistic_regression_balanced` | 11,809 | 14,137 | 0.6428 | 0.7449 | 0.6366 | 0.6416 | 0.6391 | 0.6889 |
| Day 28 | `dummy_stratified` | 11,809 | 14,137 | 0.4214 | 0.5003 | 0.4369 | 0.4216 | 0.4291 | 0.5003 |
| Day 60 | `random_forest_balanced` | 11,357 | 13,543 | 0.7755 | 0.8110 | 0.6641 | 0.6784 | 0.6711 | 0.7289 |
| Day 60 | `xgboost` | 11,357 | 13,543 | 0.7746 | 0.8148 | 0.6182 | 0.7151 | 0.6631 | 0.7284 |
| Day 60 | `random_forest` | 11,357 | 13,543 | 0.7725 | 0.8082 | 0.6243 | 0.7014 | 0.6606 | 0.7251 |
| Day 60 | `hist_gradient_boosting` | 11,357 | 13,543 | 0.7714 | 0.8108 | 0.6210 | 0.7153 | 0.6648 | 0.7295 |
| Day 60 | `logistic_regression` | 11,357 | 13,543 | 0.7668 | 0.8111 | 0.6368 | 0.7025 | 0.6680 | 0.7300 |
| Day 60 | `logistic_regression_balanced` | 11,357 | 13,543 | 0.7657 | 0.8106 | 0.7066 | 0.6548 | 0.6797 | 0.7313 |
| Day 60 | `dummy_stratified` | 11,357 | 13,543 | 0.3957 | 0.4997 | 0.4143 | 0.3955 | 0.4047 | 0.4997 |
| Day 90 | `random_forest` | 11,055 | 13,131 | 0.8128 | 0.8444 | 0.6377 | 0.7620 | 0.6943 | 0.7586 |
| Day 90 | `random_forest_balanced` | 11,055 | 13,131 | 0.8125 | 0.8442 | 0.6737 | 0.7265 | 0.6991 | 0.7601 |
| Day 90 | `xgboost` | 11,055 | 13,131 | 0.8123 | 0.8463 | 0.6375 | 0.7584 | 0.6927 | 0.7573 |
| Day 90 | `hist_gradient_boosting` | 11,055 | 13,131 | 0.8072 | 0.8417 | 0.6359 | 0.7419 | 0.6848 | 0.7510 |
| Day 90 | `logistic_regression` | 11,055 | 13,131 | 0.8038 | 0.8411 | 0.6288 | 0.7555 | 0.6864 | 0.7529 |
| Day 90 | `logistic_regression_balanced` | 11,055 | 13,131 | 0.8037 | 0.8413 | 0.7074 | 0.6911 | 0.6992 | 0.7581 |
| Day 90 | `dummy_stratified` | 11,055 | 13,131 | 0.3757 | 0.4975 | 0.3958 | 0.3739 | 0.3846 | 0.4975 |
| Day 120 | `random_forest_balanced` | 10,720 | 12,759 | 0.8475 | 0.8789 | 0.7391 | 0.7377 | 0.7384 | 0.7961 |
| Day 120 | `random_forest` | 10,720 | 12,759 | 0.8471 | 0.8786 | 0.7024 | 0.7721 | 0.7356 | 0.7932 |
| Day 120 | `xgboost` | 10,720 | 12,759 | 0.8420 | 0.8781 | 0.7077 | 0.7499 | 0.7282 | 0.7878 |
| Day 120 | `logistic_regression` | 10,720 | 12,759 | 0.8415 | 0.8777 | 0.6983 | 0.7718 | 0.7332 | 0.7914 |
| Day 120 | `logistic_regression_balanced` | 10,720 | 12,759 | 0.8413 | 0.8778 | 0.7601 | 0.7083 | 0.7333 | 0.7925 |
| Day 120 | `hist_gradient_boosting` | 10,720 | 12,759 | 0.8386 | 0.8751 | 0.6961 | 0.7512 | 0.7226 | 0.7836 |
| Day 120 | `dummy_stratified` | 10,720 | 12,759 | 0.3567 | 0.4956 | 0.3743 | 0.3534 | 0.3635 | 0.4956 |

## 5. Four-Class Outcome Results (`final_result`: Cohort B, Group Holdout + Dev CV)

| Cutoff | Model | Macro F1 | Bal. Acc | Macro Prec | Macro Rec | Log Loss | Acc | CV Macro F1 (mean±std) |
| :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| Day 28 | `random_forest_balanced` | 0.4514 | 0.4552 | 0.4525 | 0.4552 | 1.1244 | 0.4958 | 0.4407 ± 0.0056 |
| Day 28 | `logistic_regression_balanced` | 0.4073 | 0.4663 | 0.4130 | 0.4663 | 1.1848 | 0.4148 | 0.4150 ± 0.0073 |
| Day 28 | `xgboost` | 0.4055 | 0.3957 | 0.5173 | 0.3957 | 1.0565 | 0.5389 | 0.4110 ± 0.0096 |
| Day 28 | `hist_gradient_boosting` | 0.4011 | 0.3916 | 0.4933 | 0.3916 | 1.0665 | 0.5293 | 0.4083 ± 0.0074 |
| Day 28 | `logistic_regression` | 0.3947 | 0.3886 | 0.5115 | 0.3886 | 1.0654 | 0.5365 | 0.4049 ± 0.0086 |
| Day 28 | `random_forest` | 0.3888 | 0.3841 | 0.5404 | 0.3841 | 1.0716 | 0.5400 | 0.3886 ± 0.0072 |
| Day 28 | `dummy_stratified` | 0.2482 | 0.2482 | 0.2482 | 0.2482 | 23.6188 | 0.3162 | 0.2479 ± 0.0058 |
| Day 60 | `random_forest_balanced` | 0.4867 | 0.4935 | 0.4922 | 0.4935 | 1.0181 | 0.5543 | 0.4871 ± 0.0038 |
| Day 60 | `hist_gradient_boosting` | 0.4616 | 0.4454 | 0.5549 | 0.4454 | 0.9589 | 0.5967 | 0.4593 ± 0.0048 |
| Day 60 | `xgboost` | 0.4569 | 0.4410 | 0.5666 | 0.4410 | 0.9479 | 0.5980 | 0.4540 ± 0.0045 |
| Day 60 | `logistic_regression_balanced` | 0.4495 | 0.5045 | 0.4515 | 0.5045 | 1.1075 | 0.4712 | 0.4587 ± 0.0032 |
| Day 60 | `random_forest` | 0.4279 | 0.4205 | 0.5864 | 0.4205 | 0.9610 | 0.5953 | 0.4253 ± 0.0101 |
| Day 60 | `logistic_regression` | 0.4244 | 0.4170 | 0.5375 | 0.4170 | 0.9692 | 0.5865 | 0.4308 ± 0.0086 |
| Day 60 | `dummy_stratified` | 0.2576 | 0.2577 | 0.2576 | 0.2577 | 22.8389 | 0.3387 | 0.2507 ± 0.0057 |
| Day 90 | `random_forest_balanced` | 0.5131 | 0.5196 | 0.5242 | 0.5196 | 0.9488 | 0.6014 | 0.5078 ± 0.0054 |
| Day 90 | `hist_gradient_boosting` | 0.4802 | 0.4625 | 0.5869 | 0.4625 | 0.8722 | 0.6360 | 0.4754 ± 0.0049 |
| Day 90 | `xgboost` | 0.4790 | 0.4626 | 0.5912 | 0.4626 | 0.8661 | 0.6372 | 0.4731 ± 0.0059 |
| Day 90 | `logistic_regression_balanced` | 0.4686 | 0.5300 | 0.4740 | 0.5300 | 1.0468 | 0.4973 | 0.4787 ± 0.0112 |
| Day 90 | `logistic_regression` | 0.4529 | 0.4426 | 0.5804 | 0.4426 | 0.8869 | 0.6278 | 0.4528 ± 0.0041 |
| Day 90 | `random_forest` | 0.4450 | 0.4371 | 0.6124 | 0.4371 | 0.8845 | 0.6323 | 0.4445 ± 0.0080 |
| Day 90 | `dummy_stratified` | 0.2583 | 0.2583 | 0.2583 | 0.2583 | 22.4370 | 0.3504 | 0.2487 ± 0.0065 |
| Day 120 | `random_forest_balanced` | 0.5294 | 0.5375 | 0.5404 | 0.5375 | 0.8732 | 0.6415 | 0.5325 ± 0.0048 |
| Day 120 | `hist_gradient_boosting` | 0.4971 | 0.4826 | 0.5760 | 0.4826 | 0.8047 | 0.6661 | 0.4964 ± 0.0077 |
| Day 120 | `logistic_regression_balanced` | 0.4874 | 0.5542 | 0.4959 | 0.5542 | 1.0044 | 0.5294 | 0.5010 ± 0.0069 |
| Day 120 | `xgboost` | 0.4865 | 0.4748 | 0.5844 | 0.4748 | 0.7962 | 0.6671 | 0.4955 ± 0.0064 |
| Day 120 | `logistic_regression` | 0.4712 | 0.4626 | 0.6175 | 0.4626 | 0.8211 | 0.6653 | 0.4695 ± 0.0052 |
| Day 120 | `random_forest` | 0.4546 | 0.4520 | 0.6137 | 0.4520 | 0.8112 | 0.6645 | 0.4656 ± 0.0101 |
| Day 120 | `dummy_stratified` | 0.2483 | 0.2482 | 0.2484 | 0.2482 | 22.2120 | 0.3569 | 0.2542 ± 0.0075 |

## 6. Selected Baseline Models (Chosen Strictly by Dev CV, NOT Test Set)

| Task | Cutoff | Selected Model | Selection Metric (Dev CV) | Holdout Score | Temporal Score | Artifact |
| :--- | :---: | :--- | :---: | :---: | :---: | :--- |
| `multiclass` | Day 28 | `random_forest_balanced` | cv_macro_f1_mean=0.4407 | 0.4514 | 0.3947 | `multiclass_day_28_random_forest_balanced.joblib` |
| `binary` | Day 28 | `xgboost` | cv_pr_auc_mean=0.7710 | 0.7723 | 0.7183 | `binary_day_28_xgboost.joblib` |
| `multiclass` | Day 60 | `random_forest_balanced` | cv_macro_f1_mean=0.4871 | 0.4867 | 0.4372 | `multiclass_day_60_random_forest_balanced.joblib` |
| `binary` | Day 60 | `xgboost` | cv_pr_auc_mean=0.8224 | 0.8182 | 0.7746 | `binary_day_60_xgboost.joblib` |
| `multiclass` | Day 90 | `random_forest_balanced` | cv_macro_f1_mean=0.5078 | 0.5131 | 0.4655 | `multiclass_day_90_random_forest_balanced.joblib` |
| `binary` | Day 90 | `xgboost` | cv_pr_auc_mean=0.8468 | 0.8511 | 0.8123 | `binary_day_90_xgboost.joblib` |
| `multiclass` | Day 120 | `random_forest_balanced` | cv_macro_f1_mean=0.5325 | 0.5294 | 0.4882 | `multiclass_day_120_random_forest_balanced.joblib` |
| `binary` | Day 120 | `xgboost` | cv_pr_auc_mean=0.8765 | 0.8693 | 0.8420 | `binary_day_120_xgboost.joblib` |

## 7. Controlled Sensitivity Experiments (Cohort B, Group Holdout — One Factor at a Time)

| Cutoff | Task | Model | Variant | Primary Metric* | At-Risk Recall | ROC-AUC | Log Loss |
| :---: | :--- | :--- | :--- | ---: | ---: | ---: | ---: |
| Day 28 | `binary` | `logistic_regression` | `preserve + banked + raw_clicks` | 0.7627 | 0.5955 | 0.7859 | — |
| Day 28 | `binary` | `hist_gradient_boosting` | `preserve + banked + raw_clicks` | 0.7695 | 0.5963 | 0.7878 | — |
| Day 28 | `multiclass` | `logistic_regression` | `preserve + banked + raw_clicks` | 0.3947 | — | — | 1.0654 |
| Day 28 | `multiclass` | `hist_gradient_boosting` | `preserve + banked + raw_clicks` | 0.4011 | — | — | 1.0665 |
| Day 28 | `binary` | `logistic_regression` | `drop_exact (banked, raw_clicks)` | 0.7626 | 0.5955 | 0.7858 | — |
| Day 28 | `binary` | `hist_gradient_boosting` | `drop_exact (banked, raw_clicks)` | 0.7697 | 0.6018 | 0.7873 | — |
| Day 28 | `multiclass` | `logistic_regression` | `drop_exact (banked, raw_clicks)` | 0.3950 | — | — | 1.0655 |
| Day 28 | `multiclass` | `hist_gradient_boosting` | `drop_exact (banked, raw_clicks)` | 0.4040 | — | — | 1.0668 |
| Day 28 | `binary` | `logistic_regression` | `exclude_banked (preserve, raw_clicks)` | 0.7595 | 0.5917 | 0.7849 | — |
| Day 28 | `binary` | `hist_gradient_boosting` | `exclude_banked (preserve, raw_clicks)` | 0.7677 | 0.5909 | 0.7878 | — |
| Day 28 | `multiclass` | `logistic_regression` | `exclude_banked (preserve, raw_clicks)` | 0.3950 | — | — | 1.0677 |
| Day 28 | `multiclass` | `hist_gradient_boosting` | `exclude_banked (preserve, raw_clicks)` | 0.4010 | — | — | 1.0701 |
| Day 28 | `binary` | `logistic_regression` | `log1p_clicks (preserve, banked)` | 0.7672 | 0.6018 | 0.7863 | — |
| Day 28 | `binary` | `hist_gradient_boosting` | `log1p_clicks (preserve, banked)` | 0.7695 | 0.5963 | 0.7878 | — |
| Day 28 | `multiclass` | `logistic_regression` | `log1p_clicks (preserve, banked)` | 0.3970 | — | — | 1.0608 |
| Day 28 | `multiclass` | `hist_gradient_boosting` | `log1p_clicks (preserve, banked)` | 0.4011 | — | — | 1.0665 |
| Day 28 | `binary` | `logistic_regression` | `clip_p99_clicks (preserve, banked)` | 0.7659 | 0.5942 | 0.7860 | — |
| Day 28 | `binary` | `hist_gradient_boosting` | `clip_p99_clicks (preserve, banked)` | 0.7697 | 0.5963 | 0.7884 | — |
| Day 28 | `multiclass` | `logistic_regression` | `clip_p99_clicks (preserve, banked)` | 0.4000 | — | — | 1.0642 |
| Day 28 | `multiclass` | `hist_gradient_boosting` | `clip_p99_clicks (preserve, banked)` | 0.4026 | — | — | 1.0683 |
| Day 60 | `binary` | `logistic_regression` | `preserve + banked + raw_clicks` | 0.8079 | 0.6238 | 0.8311 | — |
| Day 60 | `binary` | `hist_gradient_boosting` | `preserve + banked + raw_clicks` | 0.8141 | 0.6280 | 0.8384 | — |
| Day 60 | `multiclass` | `logistic_regression` | `preserve + banked + raw_clicks` | 0.4244 | — | — | 0.9692 |
| Day 60 | `multiclass` | `hist_gradient_boosting` | `preserve + banked + raw_clicks` | 0.4616 | — | — | 0.9589 |
| Day 60 | `binary` | `logistic_regression` | `drop_exact (banked, raw_clicks)` | 0.8079 | 0.6242 | 0.8311 | — |
| Day 60 | `binary` | `hist_gradient_boosting` | `drop_exact (banked, raw_clicks)` | 0.8154 | 0.6270 | 0.8391 | — |
| Day 60 | `multiclass` | `logistic_regression` | `drop_exact (banked, raw_clicks)` | 0.4259 | — | — | 0.9694 |
| Day 60 | `multiclass` | `hist_gradient_boosting` | `drop_exact (banked, raw_clicks)` | 0.4622 | — | — | 0.9582 |
| Day 60 | `binary` | `logistic_regression` | `exclude_banked (preserve, raw_clicks)` | 0.8017 | 0.6247 | 0.8286 | — |
| Day 60 | `binary` | `hist_gradient_boosting` | `exclude_banked (preserve, raw_clicks)` | 0.8080 | 0.6201 | 0.8371 | — |
| Day 60 | `multiclass` | `logistic_regression` | `exclude_banked (preserve, raw_clicks)` | 0.4255 | — | — | 0.9752 |
| Day 60 | `multiclass` | `hist_gradient_boosting` | `exclude_banked (preserve, raw_clicks)` | 0.4566 | — | — | 0.9639 |
| Day 60 | `binary` | `logistic_regression` | `log1p_clicks (preserve, banked)` | 0.8111 | 0.6367 | 0.8333 | — |
| Day 60 | `binary` | `hist_gradient_boosting` | `log1p_clicks (preserve, banked)` | 0.8141 | 0.6280 | 0.8384 | — |
| Day 60 | `multiclass` | `logistic_regression` | `log1p_clicks (preserve, banked)` | 0.4306 | — | — | 0.9639 |
| Day 60 | `multiclass` | `hist_gradient_boosting` | `log1p_clicks (preserve, banked)` | 0.4616 | — | — | 0.9589 |
| Day 60 | `binary` | `logistic_regression` | `clip_p99_clicks (preserve, banked)` | 0.8090 | 0.6298 | 0.8319 | — |
| Day 60 | `binary` | `hist_gradient_boosting` | `clip_p99_clicks (preserve, banked)` | 0.8134 | 0.6256 | 0.8373 | — |
| Day 60 | `multiclass` | `logistic_regression` | `clip_p99_clicks (preserve, banked)` | 0.4280 | — | — | 0.9688 |
| Day 60 | `multiclass` | `hist_gradient_boosting` | `clip_p99_clicks (preserve, banked)` | 0.4581 | — | — | 0.9591 |
| Day 90 | `binary` | `logistic_regression` | `preserve + banked + raw_clicks` | 0.8397 | 0.6602 | 0.8637 | — |
| Day 90 | `binary` | `hist_gradient_boosting` | `preserve + banked + raw_clicks` | 0.8470 | 0.6632 | 0.8703 | — |
| Day 90 | `multiclass` | `logistic_regression` | `preserve + banked + raw_clicks` | 0.4529 | — | — | 0.8869 |
| Day 90 | `multiclass` | `hist_gradient_boosting` | `preserve + banked + raw_clicks` | 0.4802 | — | — | 0.8722 |
| Day 90 | `binary` | `logistic_regression` | `drop_exact (banked, raw_clicks)` | 0.8396 | 0.6612 | 0.8636 | — |
| Day 90 | `binary` | `hist_gradient_boosting` | `drop_exact (banked, raw_clicks)` | 0.8458 | 0.6587 | 0.8696 | — |
| Day 90 | `multiclass` | `logistic_regression` | `drop_exact (banked, raw_clicks)` | 0.4543 | — | — | 0.8871 |
| Day 90 | `multiclass` | `hist_gradient_boosting` | `drop_exact (banked, raw_clicks)` | 0.4811 | — | — | 0.8796 |
| Day 90 | `binary` | `logistic_regression` | `exclude_banked (preserve, raw_clicks)` | 0.8357 | 0.6617 | 0.8623 | — |
| Day 90 | `binary` | `hist_gradient_boosting` | `exclude_banked (preserve, raw_clicks)` | 0.8439 | 0.6627 | 0.8682 | — |
| Day 90 | `multiclass` | `logistic_regression` | `exclude_banked (preserve, raw_clicks)` | 0.4519 | — | — | 0.8923 |
| Day 90 | `multiclass` | `hist_gradient_boosting` | `exclude_banked (preserve, raw_clicks)` | 0.4753 | — | — | 0.8795 |
| Day 90 | `binary` | `logistic_regression` | `log1p_clicks (preserve, banked)` | 0.8443 | 0.6652 | 0.8665 | — |
| Day 90 | `binary` | `hist_gradient_boosting` | `log1p_clicks (preserve, banked)` | 0.8470 | 0.6632 | 0.8703 | — |
| Day 90 | `multiclass` | `logistic_regression` | `log1p_clicks (preserve, banked)` | 0.4636 | — | — | 0.8797 |
| Day 90 | `multiclass` | `hist_gradient_boosting` | `log1p_clicks (preserve, banked)` | 0.4802 | — | — | 0.8722 |
| Day 90 | `binary` | `logistic_regression` | `clip_p99_clicks (preserve, banked)` | 0.8418 | 0.6567 | 0.8650 | — |
| Day 90 | `binary` | `hist_gradient_boosting` | `clip_p99_clicks (preserve, banked)` | 0.8476 | 0.6587 | 0.8709 | — |
| Day 90 | `multiclass` | `logistic_regression` | `clip_p99_clicks (preserve, banked)` | 0.4611 | — | — | 0.8849 |
| Day 90 | `multiclass` | `hist_gradient_boosting` | `clip_p99_clicks (preserve, banked)` | 0.4815 | — | — | 0.8759 |
| Day 120 | `binary` | `logistic_regression` | `preserve + banked + raw_clicks` | 0.8598 | 0.6837 | 0.8855 | — |
| Day 120 | `binary` | `hist_gradient_boosting` | `preserve + banked + raw_clicks` | 0.8666 | 0.6901 | 0.8882 | — |
| Day 120 | `multiclass` | `logistic_regression` | `preserve + banked + raw_clicks` | 0.4712 | — | — | 0.8211 |
| Day 120 | `multiclass` | `hist_gradient_boosting` | `preserve + banked + raw_clicks` | 0.4971 | — | — | 0.8047 |
| Day 120 | `binary` | `logistic_regression` | `drop_exact (banked, raw_clicks)` | 0.8598 | 0.6837 | 0.8854 | — |
| Day 120 | `binary` | `hist_gradient_boosting` | `drop_exact (banked, raw_clicks)` | 0.8673 | 0.6922 | 0.8888 | — |
| Day 120 | `multiclass` | `logistic_regression` | `drop_exact (banked, raw_clicks)` | 0.4731 | — | — | 0.8213 |
| Day 120 | `multiclass` | `hist_gradient_boosting` | `drop_exact (banked, raw_clicks)` | 0.4977 | — | — | 0.8065 |
| Day 120 | `binary` | `logistic_regression` | `exclude_banked (preserve, raw_clicks)` | 0.8578 | 0.6837 | 0.8845 | — |
| Day 120 | `binary` | `hist_gradient_boosting` | `exclude_banked (preserve, raw_clicks)` | 0.8635 | 0.6858 | 0.8871 | — |
| Day 120 | `multiclass` | `logistic_regression` | `exclude_banked (preserve, raw_clicks)` | 0.4731 | — | — | 0.8244 |
| Day 120 | `multiclass` | `hist_gradient_boosting` | `exclude_banked (preserve, raw_clicks)` | 0.4907 | — | — | 0.8109 |
| Day 120 | `binary` | `logistic_regression` | `log1p_clicks (preserve, banked)` | 0.8642 | 0.6922 | 0.8881 | — |
| Day 120 | `binary` | `hist_gradient_boosting` | `log1p_clicks (preserve, banked)` | 0.8666 | 0.6901 | 0.8882 | — |
| Day 120 | `multiclass` | `logistic_regression` | `log1p_clicks (preserve, banked)` | 0.4735 | — | — | 0.8130 |
| Day 120 | `multiclass` | `hist_gradient_boosting` | `log1p_clicks (preserve, banked)` | 0.4971 | — | — | 0.8047 |
| Day 120 | `binary` | `logistic_regression` | `clip_p99_clicks (preserve, banked)` | 0.8619 | 0.6869 | 0.8864 | — |
| Day 120 | `binary` | `hist_gradient_boosting` | `clip_p99_clicks (preserve, banked)` | 0.8677 | 0.6944 | 0.8889 | — |
| Day 120 | `multiclass` | `logistic_regression` | `clip_p99_clicks (preserve, banked)` | 0.4720 | — | — | 0.8191 |
| Day 120 | `multiclass` | `hist_gradient_boosting` | `clip_p99_clicks (preserve, banked)` | 0.4902 | — | — | 0.8077 |

`*` Primary metric in sensitivity table: `PR-AUC` for `binary`, `Macro F1` for `multiclass`.

## 8. Limitations & Unresolved Issues

- Cohort B retains `93` `Withdrawn` rows missing `date_unregistration` to avoid target-based filtering.
- `code_module` and `code_presentation` are excluded per leakage-safety spec; note that `module_presentation_length` and `assess_due_count_by_cutoff` remain as calendar-known context.
- `GGG` presentations have `0.0%` non-exam assessment weights (`assess_weighted_score_pct = NaN`); `assess_mean_score` handles `GGG` cleanly.
- No hyperparameter tuning, probability calibration, or SHAP explanations were performed yet.
- OULAD represents UK online university courses (2013–2014) — results do **not** validate predictive accuracy on a different institution or classroom-attendance context.

See CSV/JSON artifacts in `reports/oulad_modeling/` (including Cohort A full tables, per-class metrics, and all confusion matrices).
