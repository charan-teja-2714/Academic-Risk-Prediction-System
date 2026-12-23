# OULAD Data Contract — Early Academic Risk Prediction

**Project:** Enhancing Student Academic Performance Through Explainable AI-Based Prediction and Learning Resource Recommendations  
**Contract Version:** `1.0.0`  
**Raw Dataset Location (Read-Only):** `backend/data/raw/oulad/`  
**Processed Output Location:** `backend/data/processed/oulad/`  
**Source Audit:** [dataset_audit_report.md](../reports/dataset_audit/dataset_audit_report.md)

> **Scope & Restrictions:** Raw OULAD files are strictly immutable. This contract covers OULAD **only** — it is **never** merged with UCI Student Performance or ASSISTments, and no synthetic student records are added. No model training occurs in this phase.

---

## A. Dataset Description

The **Open University Learning Analytics Dataset (OULAD)** (Kuzilek, Hlosta & Zdrahal, 2017 — The Open University, UK, 2013–2014) records distance-learning university enrollments, demographic attributes, assessment metadata/submissions, and Virtual Learning Environment (VLE) daily interaction counts across **7 modules** (`AAA`–`GGG`) and **4 presentations** (`2013B`, `2013J`, `2014B`, `2014J`; `22` module-presentations total).

### Source Tables & Relationships

| Table | Rows (Audited) | Primary Key | Foreign Keys / Relationships |
| :--- | ---: | :--- | :--- |
| `courses.csv` | 22 | `(code_module, code_presentation)` | Referenced by `assessments`, `vle`, `studentInfo`, `studentRegistration` |
| `assessments.csv` | 206 | `id_assessment` | FK `(code_module, code_presentation)` → `courses` |
| `vle.csv` | 6,364 | `id_site` | FK `(code_module, code_presentation)` → `courses` |
| `studentInfo.csv` | 32,593 | `(code_module, code_presentation, id_student)` | FK `(code_module, code_presentation)` → `courses` |
| `studentRegistration.csv` | 32,593 | `(code_module, code_presentation, id_student)` | 1:1 with `studentInfo` |
| `studentAssessment.csv` | 173,912 | `(id_student, id_assessment)` | FK `id_assessment` → `assessments` (must scope module/presentation via `assessments`!) |
| `studentVle.csv` | 10,655,280 | *No strict PK* (candidate key: `(code_module, code_presentation, id_student, id_site, date)`) | FK enrollment → `studentInfo`; FK `id_site` → `vle` |

### Target Variable & Classes

- **Prediction Unit (Entity):** One **course enrollment** keyed by `(code_module, code_presentation, id_student)` (`32,593` rows covering `28,785` unique `id_student`).
- **Primary Target (`final_result`):** 4-class categorical outcome retained intact without dropping any class:
  - `Distinction` (3,024)
  - `Pass` (12,361)
  - `Fail` (7,052)
  - `Withdrawn` (10,156)
- **Derived Binary Risk Target (`target_binary_at_risk`):**
  - `1` (**At Risk**): `Fail` or `Withdrawn` (17,208)
  - `0` (**Not At Risk**): `Pass` or `Distinction` (15,385)

---

## B. Prediction Problem & Configurable Cutoffs

**Task:** *Early academic risk prediction for an enrolled student using only information observable on or before course day `T`.*

Course day `0` is the official presentation start date. Negative days represent pre-course registration, VLE browsing, or early/banked submissions before day `0`.

### Initial Configurable Cutoff Days

Configured in `OuladPipelineConfig.cutoff_days` (default `(28, 60, 90, 120)`, overrideable via CLI `--cutoffs`):

| Cutoff `T` | Approximate Stage | Available Information | Excluded Information |
| :---: | :--- | :--- | :--- |
| **Day 28** | Week 4 (early warning) | Enrollment metadata, `date_registration <= 28`, VLE activity `date <= 28` (incl. pre-course `date < 0`), non-exam submissions `date_submitted <= 28`. | Any VLE click `date > 28`, any assessment submitted `> 28`, any due assessment with `date > 28`, all Exams, `date_unregistration`. |
| **Day 60** | ~Week 8–9 | Same rules with `<= 60`. Captures early TMAs/CMAs in most modules and early disengagement trends. | Any event `> 60`, all Exams, `date_unregistration`. |
| **Day 90** | ~Week 13 (mid-course) | Same rules with `<= 90`. More modules have 2+ due assessments. | Any event `> 90`, all Exams, `date_unregistration`. |
| **Day 120** | ~Week 17 (late-mid) | Same rules with `<= 120`. Richer assessment history before final exams. | Any event `> 120`, all Exams, `date_unregistration`. |

> **Important Note on Online Engagement vs. Attendance:** OULAD is a distance-learning dataset with **no classroom attendance records**. `vle_*` features represent **online click/activity engagement**, never attendance percentages.

---

## C. Column Roles & Leakage Prevention Rules

### Strict Column Role Separation

1. **Identifiers (Joining / Grouping ONLY — NEVER features):**
   - `code_module`, `code_presentation`, `id_student`
   - *(Note: `code_module`/`code_presentation` may optionally be evaluated as cohort context later, but `id_student` is strictly prohibited as a model feature.)*
2. **Targets (NEVER features):**
   - `final_result`
   - `target_binary_at_risk`
3. **Prohibited / Leaky Columns (Excluded from ALL feature outputs):**
   - `date_unregistration` — populated for `10,063 / 10,156` (`99.08%`) of `Withdrawn` rows vs `0` `Pass`/`Distinction` (direct withdrawal leak).
   - Final `Exam` assessment scores — excluded from all early-warning cutoffs (`assessment_type == "Exam"`).
   - Any post-cutoff `studentVle` click (`date > T`) or post-cutoff `studentAssessment` submission (`date_submitted > T`).
   - Any `date_registration > T` (masked to `NaN` if registered after cutoff `T`).
   - Full-course totals (`total_clicks_full_term`, `final_mean_score`, etc.).
4. **Split Metadata (Experimentation ONLY — NEVER features):**
   - `split_group_holdout`, `split_group_kfold_5`, `split_temporal_strict`
5. **Eligible Predictor Features (per cutoff `T`):**
   - Pre-course/enrollment metadata: `gender`, `region`, `highest_education`, `imd_band` (normalized), `age_band`, `num_of_prev_attempts`, `studied_credits`, `disability`, `module_presentation_length`, cutoff-safe `date_registration`.
   - Cutoff-scoped VLE engagement: `vle_total_clicks`, `vle_active_days`, `vle_distinct_resources`, `vle_distinct_activity_types`, `vle_pre_course_clicks`, `vle_recent_clicks_14d`, `vle_recent_active_days_14d`, `vle_first_click_day`, `vle_last_click_day`, `vle_days_since_last_click`, `has_vle_activity`, and `vle_clicks_<activity_type>` for each activity type.
   - Cutoff-scoped non-exam assessment performance: `assess_submitted_count`, `assess_scored_count`, `assess_banked_count`, `assess_mean_score`, `assess_min_score`, `assess_max_score`, `assess_score_std`, `assess_latest_score`, `assess_latest_submit_day`, `assess_weighted_score_pct`, `assess_due_count_by_cutoff`, `assess_completion_ratio`, `assess_late_submitted_count`, `assess_avg_days_early_or_late`, `has_assessment_submission`.

### Relational Join Integrity Rule
`studentAssessment.csv` **must** join to `assessments.csv` on `id_assessment` first, then attach to `studentInfo.csv` on the full composite enrollment key `(code_module, code_presentation, id_student)`. Joining `studentAssessment.csv` on `id_student` alone is **prohibited** because `3,538` students are enrolled in multiple module-presentations.

### Student-Group Split Safety
Because `3,538` `id_student` values span up to `5` enrollments, **random row splitting is prohibited**. Three reproducible split assignments are generated (seed `42`):
1. `split_group_holdout`: `GroupShuffleSplit(n_splits=1, test_size=0.2)` grouped by `id_student`.
2. `split_group_kfold_5`: `GroupKFold(n_splits=5)` grouped by `id_student` (zero student overlap across folds).
3. `split_temporal_strict`: Train = `2013B`, `2013J`; Test = `2014B`, `2014J` — with any student appearing in both `2013*` and `2014*` explicitly tagged `excluded_overlap` rather than silently leaking across train/test.

---

## D. Data Quality Decisions & Unresolved Items

| Known Audit Finding | Planned Handling in Pipeline | Status |
| :--- | :--- | :--- |
| `studentVle.csv` contains ~`787,170` exact full-row duplicates across `(code_module, code_presentation, id_student, id_site, date, sum_click)` | Run exact collision-free duplicate investigation before aggregation. Because OULAD lacks `session_id` and intraday timestamps, repeated identical `(student, site, date, sum_click)` rows **cannot be proven** to be ETL errors vs. legitimate repeated same-size visits. Default policy: **`preserve`** (keep all rows), configurable to `drop_exact` with full click-total sensitivity reported in `duplicate_investigation.json`. | **Unresolved semantic ambiguity (documented & preserved)** |
| `vle.csv` missing `week_from` / `week_to` (`5,243 / 6,364`, `82.39%`, sentinel `?`) | Do **not** depend on `week_from`/`week_to` for cutoff filtering; filter strictly on actual interaction `studentVle.date <= T`. Preserve raw columns untouched. | Resolved (avoided) |
| Missing assessment records (`5,416` enrollments with 0 rows; `173` `?` scores) | Expected for non-submitting/withdrawn students. Set `assess_submitted_count = 0`, `has_assessment_submission = 0`, and keep score aggregates (`mean`, `latest`, etc.) as `NaN` (never impute with `0`, which conflates non-submission with a failing score of zero). | Resolved |
| Missing VLE records (`3,365` enrollments with 0 rows) | Represent zero observed clicks as `0` for count features (`vle_total_clicks`, `vle_active_days`, `has_vle_activity = 0`) and `NaN` for day-position features (`vle_first_click_day`, `vle_last_click_day`, `vle_days_since_last_click`). | Resolved |
| Multiple enrollments per `id_student` (`3,538` students, up to 5 enrollments) | Prediction unit is `(code_module, code_presentation, id_student)`. Enforce student-grouped splits and strict composite joins. | Resolved |
| `date_unregistration` leaks `Withdrawn` (`99.08%`) | Completely excluded from feature tables and asserted absent by `leakage_checks.py`. | Resolved |
| `GGG` presentations (`2013J`, `2014B`, `2014J`) have non-exam weights summing to `0.0%` | Never rely solely on weighted score. Compute unweighted `assess_mean_score` cleanly for all modules; set `assess_weighted_score_pct = NaN` whenever eligible submitted weight sum equals `0`. | Documented & handled safely |
| `Exam` rows present only in `CCC` and `DDD` (`4,959` rows) and occur at course end | Strictly exclude all `assessment_type == "Exam"` rows from early-warning features. | Resolved |
| Post-cutoff non-exam assessments & late submissions (`49,318` late rows) | Filter strictly by `date_submitted <= T`. `assess_due_count_by_cutoff` counts only non-exam assessments with calendar due date `<= T`. | Resolved |
| `studentInfo.imd_band` value `'10-20'` missing `%` (`3,516` rows) & `?` (`1,111` rows) | Normalize `'10-20'` → `'10-20%'` in memory (raw file untouched, count logged); keep `?` as `NaN` for downstream in-fold imputation/encoding. | Resolved |
| `is_banked == 1` (`1,909` transferred prior-attempt assessment scores) | Included by default (configurable via `--exclude-banked`) because banked scores exist on day 0, with explicit `assess_banked_count` feature for transparency and ablation testing. | Resolved (configurable; monitor in modeling) |
| `OULAD.names` typo (`32,953` vs actual `32,593`) | Pipeline asserts exact loaded count against actual `studentInfo.csv` (`32,593`) and documents the metadata typo. | Documented |
| Missing `date_registration` (`45` rows as `?`) | Retained as `NaN` (not dropped); downstream pipelines impute inside training folds only. | Resolved |
| `sum_click` extreme values (up to `6,977` clicks/site/day) | Preserved without silent clipping in feature generation; downstream modeling can evaluate log-transforms (`log1p`) or capping strictly inside CV folds. | Open modeling decision |
| Already-withdrawn-before-cutoff enrollments (`date_unregistration <= T`) | Retained intact in `features_day_T.csv` to avoid silent target filtering; downstream experiments should explicitly decide whether to evaluate on all enrolled students or only active-at-cutoff students. | Open modeling decision (flagged in summary stats) |

