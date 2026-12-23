# OULAD Preprocessing & Leakage-Safety Report

**Generated (UTC):** `2026-12-21T11:59:29.645433+00:00`  
**Raw Source Directory (Read-Only):** `I:\FYP26_27\ABC\backend\data\raw\oulad`  
**Processed Output Directory:** `I:\FYP26_27\ABC\backend\data\processed\oulad`  
**Duplicate Policy Applied:** `preserve`  
**Banked Assessments Included:** `True`  
**Exam Assessments Excluded:** `True`  

---

## 1. Source Files & Records Loaded

| Table | Rows Loaded | Columns |
| :--- | ---: | ---: |
| `courses.csv` | 22 | 3 |
| `assessments.csv` | 206 | 6 |
| `vle.csv` | 6,364 | 6 |
| `studentInfo.csv` | 32,593 | 12 |
| `studentRegistration.csv` | 32,593 | 5 |
| `studentAssessment.csv` | 173,912 | 5 |
| `studentVle.csv` | 10,655,280 | 6 |

- **Enrollment records produced per cutoff:** `32,593` (covering `28,785` unique `id_student` values)
- **Records excluded from enrollment cohort:** `0` (all `Withdrawn`, `Fail`, `Pass`, and `Distinction` rows retained intact)
- **Formatting normalization (in-memory only, raw untouched):** `studentInfo.imd_band` `'10-20'` → `'10-20%'` (`3,516` rows)

## 2. Cutoff Execution Status

| Cutoff Day | Output File | Rows | Total Cols | Predictor Cols | Active VLE % | Submitted Assess % | Already Unreg ≤ Cutoff* | Status |
| :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| Day 28 | `features_day_28.csv` | 32,593 | 65 | 57 | 88.34% | 63.92% | 5,055 | Completed |
| Day 60 | `features_day_60.csv` | 32,593 | 65 | 57 | 89.31% | 77.42% | 6,232 | Completed |
| Day 90 | `features_day_90.csv` | 32,593 | 65 | 57 | 89.46% | 78.95% | 7,031 | Completed |
| Day 120 | `features_day_120.csv` | 32,593 | 65 | 57 | 89.58% | 79.11% | 7,816 | Completed |

`*` Reported for audit transparency only (`date_unregistration` is **never** included in feature CSVs). Downstream modeling should explicitly decide whether to evaluate on all enrollments or only active-at-cutoff enrollments.

## 3. Target Distribution (Preserved Across All Cutoffs)

| Target | Class | Count | Share |
| :--- | :--- | ---: | ---: |
| `final_result` | `Distinction` | 3,024 | 9.28% |
| `final_result` | `Fail` | 7,052 | 21.64% |
| `final_result` | `Pass` | 12,361 | 37.93% |
| `final_result` | `Withdrawn` | 10,156 | 31.16% |
| `target_binary_at_risk` | `0_not_at_risk_pass_or_distinction` | 15,385 | 47.20% |
| `target_binary_at_risk` | `1_at_risk_fail_or_withdrawn` | 17,208 | 52.80% |

## 4. Data Validation Summary

- **Overall validation status:** `passed_with_warnings`
- **Hard failures:** `0`
- **Warnings:** `3`
  - ⚠️ imd_band formatting inconsistency: '10-20' missing '%' suffix (3516 rows); normalized to '10-20%' during preprocessing.
  - ⚠️ Non-exam assessment weights do not sum to 100% for presentations: {'GGG_2013J': 0.0, 'GGG_2014B': 0.0, 'GGG_2014J': 0.0}
  - ⚠️ studentVle.csv contains 688988 pre-course rows (date < 0, min=-25); retained as valid pre-course engagement.

### `studentVle.csv` Streaming Checks
- Total rows scanned: `10,655,280`
- Null cells: `0`
- Invalid `sum_click <= 0`: `0`
- Date range: `[-25, 269]` (`688,988` pre-course rows with `date < 0`)
- Click range: `[1, 6977]`
- Orphan enrollment keys / site keys: `0` / `0`
- Enrollments with zero VLE rows overall: `3,365`

## 5. `studentVle.csv` Duplicate Row Investigation

- **Method:** `exact_collision_free_57bit_candidate_key_plus_uint16_click` (100% collision-free exact grouping)
- **Total rows:** `10,655,280`
- **Unique candidate keys** `(code_module, code_presentation, id_student, id_site, date)`: `8,459,320`
- **Repeated candidate-key excess rows:** `2,195,960`
- **Distinct candidate keys with DIFFERENT `sum_click`:** `1,179,074` (proves sub-day repeated interaction logging!)
- **Exact full-row duplicate excess rows:** `787,170` (`7.3876%`)
- **Click-total sensitivity:** preserved = `39,605,099` vs. drop-exact = `38,343,063` (diff = `1,262,036`, `3.1865%`)
- **Exact duplicate breakdown by `sum_click`:** `{'sum_click_eq_1': 581827, 'sum_click_eq_2': 112930, 'sum_click_3_to_5': 68151, 'sum_click_gt_5': 24262}`
- **Exact duplicate breakdown by timing:** `{'pre_course_date_lt_0': 31828, 'in_course_date_gte_0': 755342}`
- **Exact duplicate breakdown by module:** `{'AAA': 15549, 'BBB': 158307, 'CCC': 114833, 'DDD': 110534, 'EEE': 54440, 'FFF': 290567, 'GGG': 42940}`
- **Conclusion:** AMBIGUOUS / UNRESOLVABLE FROM DATASET ALONE: studentVle.csv has no session_id or intraday timestamp. Many (student, site, date) keys legitimately appear multiple times with DIFFERENT sum_click values (e.g., 4 and 1), proving the table logs sub-day interaction events rather than strictly one daily aggregate row per key. Consequently, identical (student, site, date, sum_click) rows—predominantly small click bursts such as sum_click=1—cannot be proven to be ETL duplicate bugs rather than two genuine separate visits of equal click count on the same day.
- **Applied Policy:** `preserve` — Default policy is 'preserve' (retain all rows in studentVle.csv) until stronger provenance proves logging duplication. 'drop_exact' remains configurable for future sensitivity experiments.

## 6. Generated Feature Columns

- **Identifier columns (joining/grouping only):** `['code_module', 'code_presentation', 'id_student']`
- **Target columns:** `['final_result', 'target_binary_at_risk']`
- **Split columns (excluded from features):** `['split_group_holdout', 'split_group_kfold_5', 'split_temporal_strict']`
- **Predictor feature columns (57):**

`gender`, `region`, `highest_education`, `imd_band`, `age_band`, `num_of_prev_attempts`, `studied_credits`, `disability`, `module_presentation_length`, `date_registration`, `vle_total_clicks`, `vle_active_days`, `vle_distinct_resources`, `vle_distinct_activity_types`, `vle_pre_course_clicks`, `vle_recent_clicks_14d`, `vle_recent_active_days_14d`, `vle_first_click_day`, `vle_last_click_day`, `vle_days_since_last_click`, `has_vle_activity`, `vle_clicks_dataplus`, `vle_clicks_dualpane`, `vle_clicks_externalquiz`, `vle_clicks_folder`, `vle_clicks_forumng`, `vle_clicks_glossary`, `vle_clicks_homepage`, `vle_clicks_htmlactivity`, `vle_clicks_oucollaborate`, `vle_clicks_oucontent`, `vle_clicks_ouelluminate`, `vle_clicks_ouwiki`, `vle_clicks_page`, `vle_clicks_questionnaire`, `vle_clicks_quiz`, `vle_clicks_repeatactivity`, `vle_clicks_resource`, `vle_clicks_sharedsubpage`, `vle_clicks_subpage`, `vle_clicks_url`, `assess_submitted_count`, `assess_scored_count`, `assess_banked_count`, `assess_mean_score`, `assess_min_score`, `assess_max_score`, `assess_score_std`, `assess_latest_score`, `assess_latest_submit_day`, `assess_due_submitted_count`, `assess_late_submitted_count`, `assess_avg_days_early_or_late`, `assess_weighted_score_pct`, `has_assessment_submission`, `assess_due_count_by_cutoff`, `assess_completion_ratio`

## 7. Student-Group Split Summary

- **Seed:** `42`, holdout fraction: `0.2`
- **`split_group_holdout`:** `{'train': 26122, 'test': 6471}` (unique students: `{'train': 23028, 'test': 5757}`)
- **`split_group_kfold_5`:** `{'0': 6519, '1': 6519, '2': 6519, '3': 6518, '4': 6518}`
- **`split_temporal_strict`** (Train `2013B/J` → Test `2014B/J`, overlapping students isolated): `{'test': 17102, 'train': 13529, 'excluded_overlap': 1962}`

## 8. Leakage Prevention Checks

**Result:** `37 / 37` passed (`all_passed = True`).

| Check | Passed | Detail |
| :--- | :---: | :--- |
| `prohibited_columns_excluded` | PASS | No prohibited columns in predictor list. |
| `date_unregistration_excluded` | PASS | date_unregistration absent from all cutoff CSVs. |
| `exam_scores_excluded` | PASS | 0 Exam rows included in eligible assessment submissions. |
| `no_fabricated_attendance_features` | PASS | No attendance columns invented (VLE clicks labeled honestly). |
| `day_28_unique_enrollment_keys` | PASS | rows=32593 (expected 32593), duplicate_keys=0 |
| `day_28_target_distribution_preserved` | PASS | final_result counts match raw studentInfo.csv exactly: {'Distinction': 3024, 'Fail': 7052, 'Pass': 12361, 'Withdrawn': 10156} |
| `day_28_no_future_vle_activity` | PASS | rows_with_vle_last_click_gt_28=0, negative_days_since_last_click=0 |
| `day_28_no_future_assessments` | PASS | rows_with_assess_latest_submit_day_gt_28=0 |
| `day_28_no_future_registration_date` | PASS | rows_with_date_registration_gt_28=0 |
| `day_28_completion_ratio_bounded` | PASS | out_of_bounds_completion_ratio_rows=0 |
| `day_60_unique_enrollment_keys` | PASS | rows=32593 (expected 32593), duplicate_keys=0 |
| `day_60_target_distribution_preserved` | PASS | final_result counts match raw studentInfo.csv exactly: {'Distinction': 3024, 'Fail': 7052, 'Pass': 12361, 'Withdrawn': 10156} |
| `day_60_no_future_vle_activity` | PASS | rows_with_vle_last_click_gt_60=0, negative_days_since_last_click=0 |
| `day_60_no_future_assessments` | PASS | rows_with_assess_latest_submit_day_gt_60=0 |
| `day_60_no_future_registration_date` | PASS | rows_with_date_registration_gt_60=0 |
| `day_60_completion_ratio_bounded` | PASS | out_of_bounds_completion_ratio_rows=0 |
| `day_90_unique_enrollment_keys` | PASS | rows=32593 (expected 32593), duplicate_keys=0 |
| `day_90_target_distribution_preserved` | PASS | final_result counts match raw studentInfo.csv exactly: {'Distinction': 3024, 'Fail': 7052, 'Pass': 12361, 'Withdrawn': 10156} |
| `day_90_no_future_vle_activity` | PASS | rows_with_vle_last_click_gt_90=0, negative_days_since_last_click=0 |
| `day_90_no_future_assessments` | PASS | rows_with_assess_latest_submit_day_gt_90=0 |
| `day_90_no_future_registration_date` | PASS | rows_with_date_registration_gt_90=0 |
| `day_90_completion_ratio_bounded` | PASS | out_of_bounds_completion_ratio_rows=0 |
| `day_120_unique_enrollment_keys` | PASS | rows=32593 (expected 32593), duplicate_keys=0 |
| `day_120_target_distribution_preserved` | PASS | final_result counts match raw studentInfo.csv exactly: {'Distinction': 3024, 'Fail': 7052, 'Pass': 12361, 'Withdrawn': 10156} |
| `day_120_no_future_vle_activity` | PASS | rows_with_vle_last_click_gt_120=0, negative_days_since_last_click=0 |
| `day_120_no_future_assessments` | PASS | rows_with_assess_latest_submit_day_gt_120=0 |
| `day_120_no_future_registration_date` | PASS | rows_with_date_registration_gt_120=0 |
| `day_120_completion_ratio_bounded` | PASS | out_of_bounds_completion_ratio_rows=0 |
| `monotonic_vle_clicks_day_28_to_60` | PASS | All enrollments satisfy vle_total_clicks(day 60) >= vle_total_clicks(day 28). |
| `monotonic_assess_count_day_28_to_60` | PASS | All enrollments satisfy assess_submitted_count(day 60) >= assess_submitted_count(day 28). |
| `monotonic_vle_clicks_day_60_to_90` | PASS | All enrollments satisfy vle_total_clicks(day 90) >= vle_total_clicks(day 60). |
| `monotonic_assess_count_day_60_to_90` | PASS | All enrollments satisfy assess_submitted_count(day 90) >= assess_submitted_count(day 60). |
| `monotonic_vle_clicks_day_90_to_120` | PASS | All enrollments satisfy vle_total_clicks(day 120) >= vle_total_clicks(day 90). |
| `monotonic_assess_count_day_90_to_120` | PASS | All enrollments satisfy assess_submitted_count(day 120) >= assess_submitted_count(day 90). |
| `group_holdout_student_isolation` | PASS | train/test student overlap=0 |
| `group_kfold_student_isolation` | PASS | cross-fold student overlap=0 across 5 folds |
| `temporal_strict_student_isolation` | PASS | temporal train/test unseen-student overlap=0 |

## 9. Missing-Value Statistics per Cutoff (Top Non-Zero Columns)

### Day 28
| Column | Missing Count | Missing % |
| :--- | ---: | ---: |
| `assess_score_std` | 29,314 | 89.94% |
| `assess_weighted_score_pct` | 13,604 | 41.74% |
| `assess_mean_score` | 11,774 | 36.12% |
| `assess_min_score` | 11,774 | 36.12% |
| `assess_max_score` | 11,774 | 36.12% |
| `assess_latest_score` | 11,774 | 36.12% |
| `assess_latest_submit_day` | 11,761 | 36.08% |
| `assess_avg_days_early_or_late` | 11,761 | 36.08% |
| `assess_completion_ratio` | 5,468 | 16.78% |
| `vle_first_click_day` | 3,801 | 11.66% |
| `vle_last_click_day` | 3,801 | 11.66% |
| `vle_days_since_last_click` | 3,801 | 11.66% |
| `imd_band` | 1,111 | 3.41% |
| `date_registration` | 61 | 0.19% |

### Day 60
| Column | Missing Count | Missing % |
| :--- | ---: | ---: |
| `assess_score_std` | 14,506 | 44.51% |
| `assess_weighted_score_pct` | 9,295 | 28.52% |
| `assess_mean_score` | 7,376 | 22.63% |
| `assess_min_score` | 7,376 | 22.63% |
| `assess_max_score` | 7,376 | 22.63% |
| `assess_latest_score` | 7,376 | 22.63% |
| `assess_latest_submit_day` | 7,359 | 22.58% |
| `assess_avg_days_early_or_late` | 7,359 | 22.58% |
| `vle_first_click_day` | 3,484 | 10.69% |
| `vle_last_click_day` | 3,484 | 10.69% |
| `vle_days_since_last_click` | 3,484 | 10.69% |
| `assess_completion_ratio` | 2,534 | 7.77% |
| `imd_band` | 1,111 | 3.41% |
| `date_registration` | 53 | 0.16% |

### Day 90
| Column | Missing Count | Missing % |
| :--- | ---: | ---: |
| `assess_score_std` | 10,911 | 33.48% |
| `assess_weighted_score_pct` | 9,160 | 28.10% |
| `assess_mean_score` | 6,883 | 21.12% |
| `assess_min_score` | 6,883 | 21.12% |
| `assess_max_score` | 6,883 | 21.12% |
| `assess_latest_score` | 6,883 | 21.12% |
| `assess_latest_submit_day` | 6,862 | 21.05% |
| `assess_avg_days_early_or_late` | 6,862 | 21.05% |
| `vle_first_click_day` | 3,435 | 10.54% |
| `vle_last_click_day` | 3,435 | 10.54% |
| `vle_days_since_last_click` | 3,435 | 10.54% |
| `imd_band` | 1,111 | 3.41% |
| `date_registration` | 49 | 0.15% |

### Day 120
| Column | Missing Count | Missing % |
| :--- | ---: | ---: |
| `assess_score_std` | 9,865 | 30.27% |
| `assess_weighted_score_pct` | 9,129 | 28.01% |
| `assess_mean_score` | 6,832 | 20.96% |
| `assess_min_score` | 6,832 | 20.96% |
| `assess_max_score` | 6,832 | 20.96% |
| `assess_latest_score` | 6,832 | 20.96% |
| `assess_latest_submit_day` | 6,809 | 20.89% |
| `assess_avg_days_early_or_late` | 6,809 | 20.89% |
| `vle_first_click_day` | 3,397 | 10.42% |
| `vle_last_click_day` | 3,397 | 10.42% |
| `vle_days_since_last_click` | 3,397 | 10.42% |
| `imd_band` | 1,111 | 3.41% |
| `date_registration` | 47 | 0.14% |

## 10. Unresolved Data-Quality & Modeling Decisions

1. **Exact VLE duplicate semantics remain ambiguous** (`787,170` exact duplicate excess rows preserved under default policy; run with `--duplicate-policy drop_exact` later to measure sensitivity).
2. **`GGG` module non-exam weights sum to `0.0%`** (`assess_weighted_score_pct` is set to `NaN` for `GGG`; `assess_mean_score` remains valid).
3. **Pre-cutoff withdrawals** remain included in `features_day_T.csv` to avoid silent target filtering; downstream experiments should explicitly evaluate both all-enrollment and active-at-cutoff cohorts.
4. **`is_banked == 1` (`1,909` transferred submissions)** are included by default and tracked via `assess_banked_count` (configurable via `--exclude-banked`).
5. **Extreme `sum_click` outliers** (up to `6,977` clicks/site/day) are preserved unclipped; evaluate `log1p`/capping strictly inside training CV folds during modeling.
6. **No classroom attendance exists in OULAD**; `vle_*` features represent online engagement only.
