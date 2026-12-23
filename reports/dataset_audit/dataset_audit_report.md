# Raw Dataset Audit Report

**Project:** Enhancing Student Academic Performance Through Explainable AI-Based Prediction and Learning Resource Recommendations  
**Audit Generated (UTC):** `2026-12-21T11:48:21Z`  
**Audit Script:** [audit_raw_datasets.py](../../scripts/audit_raw_datasets.py) (read-only, chunk-safe, reproducible)  
**Machine-Readable Outputs:** [dataset_summary.json](./dataset_summary.json) · [data_quality_report.csv](./data_quality_report.csv)

> **Integrity Guarantee:** No files inside `backend/data/raw/` were modified, deleted, or renamed. No synthetic records were generated, no datasets were merged, and no ML models were trained.

---

## 1. File Discovery & Directory Discrepancy

> **Important Path Finding:** The prompt described root-level `data/raw/`, `data/processed/`, and `data/external/`. On disk, the raw datasets are stored inside **`backend/data/raw/`**. Root `data/`, `backend/data/processed/`, and `backend/data/external/` do **not** exist yet.

Total files discovered recursively under `backend/data/raw/`: **13 files** (**10 CSV datasets** + **3 documentation/script files**).

| Dataset Group | Filename | Format | Exact Size (Bytes) | Human Size | Expected? |
| :--- | :--- | :--- | ---: | ---: | :--- |
| `assistments` | `assistments_2009_2010.csv` | CSV | 121,268,073 | 115.65 MB | Single downloaded CSV (no fixed filenames assumed) |
| `oulad` | `courses.csv` | CSV | 526 | 526.00 B | Yes |
| `oulad` | `assessments.csv` | CSV | 8,211 | 8.02 KB | Yes |
| `oulad` | `vle.csv` | CSV | 270,612 | 264.27 KB | Yes |
| `oulad` | `studentInfo.csv` | CSV | 3,462,763 | 3.30 MB | Yes |
| `oulad` | `studentRegistration.csv` | CSV | 1,132,550 | 1.08 MB | Yes |
| `oulad` | `studentAssessment.csv` | CSV | 5,690,483 | 5.43 MB | Yes |
| `oulad` | `studentVle.csv` | CSV | 453,836,331 | 432.81 MB | Yes |
| `oulad` | `OULAD.names` | TXT/Metadata (`.names`) | 12,278 | 11.99 KB | Auxiliary metadata file |
| `uci_student` | `student-mat.csv` | CSV | 56,993 | 55.66 KB | Yes |
| `uci_student` | `student-por.csv` | CSV | 93,220 | 91.04 KB | Yes |
| `uci_student` | `student.txt` | TXT | 3,206 | 3.13 KB | Auxiliary metadata file |
| `uci_student` | `student-merge.R` | R Script | 269 | 269.00 B | Auxiliary R script |

- **Missing Expected Tabular Files:** **None.** All 7 OULAD CSVs and both UCI Student Performance CSVs are present, and ASSISTments contains 1 CSV (`assistments_2009_2010.csv`).
- **Auxiliary / Unexpected Files:** `oulad/OULAD.names`, `uci_student/student.txt`, `uci_student/student-merge.R`. (All are helpful official dataset documentation; leave untouched.)
- **Other files in `backend/data/` (outside `raw/`):** Phase 1 SQLite database `academic_risk.db` and `uploads/` directory (not part of the raw research datasets).

---

## 2. Dataset Structure Overview

Large files (`>= 20 MB`) were streamed in chunks (`chunk_size = 250,000`) to avoid exhausting RAM. Full column-level dtypes, unique counts, `head_5`, and `tail_5` snapshots are recorded in [dataset_summary.json](./dataset_summary.json).

| Group | File | Rows | Cols | Encoding | Delim | Read Mode | Memory Usage | Duplicate Rows |
| :--- | :--- | ---: | ---: | :--- | :---: | :--- | :--- | ---: |
| `oulad` | `courses.csv` | 22 | 3 | `utf-8-sig` | `,` | Full exact | 2.58 KB | 0 |
| `oulad` | `assessments.csv` | 206 | 6 | `utf-8-sig` | `,` | Full exact | 36.77 KB | 0 |
| `oulad` | `vle.csv` | 6,364 | 6 | `utf-8-sig` | `,` | Full exact | 1.13 MB | 0 |
| `oulad` | `studentInfo.csv` | 32,593 | 12 | `utf-8-sig` | `,` | Full exact | 16.30 MB | 0 |
| `oulad` | `studentRegistration.csv` | 32,593 | 5 | `utf-8-sig` | `,` | Full exact | 4.04 MB | 0 |
| `oulad` | `studentAssessment.csv` | 173,912 | 5 | `utf-8-sig` | `,` | Full exact | 6.63 MB | 0 |
| `oulad` | `studentVle.csv` | 10,655,280 | 6 | `utf-8-sig` | `,` | Chunked | ~1.37 GB est. parsed DF (`3.15 GB` string chunks) | 787,170* |
| `uci_student` | `student-mat.csv` | 395 | 33 | `utf-8-sig` | `;` | Full exact | 391.49 KB | 0 |
| `uci_student` | `student-por.csv` | 649 | 33 | `utf-8-sig` | `;` | Full exact | 642.66 KB | 0 |
| `assistments` | `assistments_2009_2010.csv` | 1,011,079 | 20 | `utf-8-sig` | `,` | Chunked | ~376.69 MB est. parsed DF (`1.02 GB` string chunks) | 0* |

`*` Duplicate counts on chunked files use 64-bit `pandas.util.hash_pandas_object` row hashes. For `studentVle.csv`, exact duplicate rows were independently spot-confirmed on the first 250,000 rows (`10,536` exact duplicates; e.g., `(AAA, 2013J, 28400, 546652, -10, 1)` appears twice).

### Key Columns & Sample Snapshots

- **`oulad/courses.csv`:** `code_module`, `code_presentation`, `module_presentation_length` (7 modules `AAA`–`GGG`, 4 presentations `2013B`, `2013J`, `2014B`, `2014J`, length `234`–`269` days).
  - First row: `AAA, 2013J, 268` · Last row: `GGG, 2014B, 241`.
- **`oulad/assessments.csv`:** `code_module`, `code_presentation`, `id_assessment`, `assessment_type` (`TMA`: 106, `CMA`: 76, `Exam`: 24), `date`, `weight`.
  - First row: `AAA, 2013J, 1752, TMA, 19.0, 10.0` · Last row: `GGG, 2014J, 37444, Exam, 229.0, 100.0`.
- **`oulad/vle.csv`:** `id_site`, `code_module`, `code_presentation`, `activity_type` (20 types, led by `resource`: 2,660, `subpage`: 1,055, `oucontent`: 996, `url`: 886), `week_from`, `week_to`.
  - First row: `546943, AAA, 2013J, resource, null, null` · Last row: `897100, GGG, 2014J, resource, null, null`.
- **`oulad/studentInfo.csv`:** `code_module`, `code_presentation`, `id_student`, `gender`, `region` (13 UK regions), `highest_education` (5 levels), `imd_band` (10 bands), `age_band` (3 bands), `num_of_prev_attempts` (`0`–`6`), `studied_credits` (`30`–`655`), `disability`, `final_result` (`Pass`: 12,361, `Withdrawn`: 10,156, `Fail`: 7,052, `Distinction`: 3,024).
  - First row: `AAA, 2013J, 11391, M, East Anglian Region, HE Qualification, 90-100%, 55<=, 0, 240, N, Pass`.
- **`oulad/studentRegistration.csv`:** `code_module`, `code_presentation`, `id_student`, `date_registration` (`-322` to `167`), `date_unregistration` (`-365` to `444`).
- **`oulad/studentAssessment.csv`:** `id_assessment`, `id_student`, `date_submitted` (`-11` to `608`), `is_banked` (`0`: 172,003; `1`: 1,909), `score` (`0`–`100`, mean `75.80`).
- **`oulad/studentVle.csv`:** `code_module`, `code_presentation`, `id_student`, `id_site`, `date` (`-25` to `269`), `sum_click` (`1` to `6,977`, mean `3.72`).
- **`uci_student/student-mat.csv` & `student-por.csv`:** Identical 33 columns (`;` delimited): `school`, `sex`, `age`, `address`, `famsize`, `Pstatus`, `Medu`, `Fedu`, `Mjob`, `Fjob`, `reason`, `guardian`, `traveltime`, `studytime`, `failures`, `schoolsup`, `famsup`, `paid`, `activities`, `nursery`, `higher`, `internet`, `romantic`, `famrel`, `freetime`, `goout`, `Dalc`, `Walc`, `health`, `absences`, `G1`, `G2`, `G3`.
- **`assistments/assistments_2009_2010.csv`:** 20 columns: `order_id`, `assignment_id`, `user_id`, `assistment_id`, `problem_id`, `original`, `correct`, `attempt_count`, `ms_first_response_time`, `tutor_mode`, `answer_type`, `sequence_id`, `student_class_id`, `position`, `problem_set_type`, `base_sequence_id`, `list_skill_ids`, `list_skills`, `teacher_id`, `school_id`.

Full per-column unique counts, min/max/mean/std, negative/zero counts, and IQR outlier counts are in [data_quality_report.csv](./data_quality_report.csv).

---

## 3. Data Quality Analysis

### Missing Values & Sentinel Encodings (Top Affected Columns)

| Dataset / File | Column | Missing Count | Missing % | Encoding / Sentinel |
| :--- | :--- | ---: | ---: | :--- |
| `oulad/vle.csv` | `week_from` | 5,243 | 82.39% | `?` |
| `oulad/vle.csv` | `week_to` | 5,243 | 82.39% | `?` |
| `oulad/studentRegistration.csv` | `date_unregistration` | 22,521 | 69.10% | `?` (expected for non-withdrawn students) |
| `assistments/assistments_2009_2010.csv` | `list_skill_ids` | 577,989 | 57.17% | Empty string |
| `assistments/assistments_2009_2010.csv` | `list_skills` | 577,989 | 57.17% | Empty string |
| `oulad/assessments.csv` | `date` | 11 | 5.34% | `?` (all 11 are `Exam` rows) |
| `oulad/studentInfo.csv` | `imd_band` | 1,111 | 3.41% | `?` |
| `assistments/assistments_2009_2010.csv` | `school_id` | 28,919 | 2.86% | Empty string |
| `assistments/assistments_2009_2010.csv` | `sequence_id`, `student_class_id`, `position`, `problem_set_type`, `base_sequence_id`, `teacher_id` | 11,006 each | 1.09% | Empty string (co-occurring rows) |
| `oulad/studentRegistration.csv` | `date_registration` | 45 | 0.14% | `?` |
| `oulad/studentAssessment.csv` | `score` | 173 | 0.10% | `?` |
| `assistments/assistments_2009_2010.csv` | `ms_first_response_time` | 125 | 0.01% | Empty string |
| `uci_student/student-mat.csv` | All 33 columns | 0 | 0.00% | Clean |
| `uci_student/student-por.csv` | All 33 columns | 0 | 0.00% | Clean |

### Key Quality Issues, Anomalies & Suspicious Values

1. **Duplicate Rows:**
   - `oulad/studentVle.csv` contains **787,170 duplicate rows** (`7.39%` of 10,655,280 rows via 64-bit row hash; spot-verified as exact full-row duplicates on the first 250k rows). Whether these reflect multiple sessions or ETL logging artifacts must be decided before aggregating `sum_click` (summing vs deduplicating changes total click counts).
   - All other 9 CSVs have **0 duplicate rows**.
2. **Duplicate Student IDs (Expected vs Leak-Prone):**
   - `oulad/studentInfo.csv` & `studentRegistration.csv`: Primary key `(code_module, code_presentation, id_student)` is strictly unique (32,593/32,593), **but** there are only **28,785 unique `id_student`** values. **3,538 students** are enrolled in multiple module-presentations (up to **5 enrollments** each). Random row-level splitting leaks students across train and test.
   - `uci_student/`: No explicit `student_id`, **but** replicating `student-merge.R` across 13 demographic attributes identifies **382 overlapping students** between Math and Portuguese (read-only check; datasets not merged).
   - `assistments_2009_2010.csv`: `user_id` repeats across **8,519 students** (1 to 2,250 interactions per student; median 40, mean 118.7, p95 467) — expected for longitudinal interaction logs. `order_id` is strictly unique (`1,011,079` distinct values, 0 multi-skill row expansion duplicates!).
3. **Categorical & String Formatting Inconsistencies:**
   - `oulad/studentInfo.csv` → `imd_band` contains **`'10-20'`** (3,516 rows) **missing the `%` suffix**, whereas all other 9 bands include `%` (`'0-10%'`, `'20-30%'`, ..., `'90-100%'`).
   - `assistments_2009_2010.csv` → `list_skills` has **12,856 rows with leading/trailing whitespace**, and distinct combo count mismatches `list_skill_ids` (**347** distinct ID strings vs **336** distinct skill-name strings).
4. **Invalid / Suspicious Numeric & Score Values:**
   - `assistments_2009_2010.csv` → `correct` is **not strictly binary**: **766 rows** contain fractional partial-credit values (`0.75`: 289, `0.5`: 206, `0.25`: 163, `0.875`: 71, `0.625`: 28, `0.375`: 7, `0.125`: 1, `0.85`: 1).
   - `assistments_2009_2010.csv` → `attempt_count` contains **21,788 zeros** and extreme max **`3,824`** attempts on a single problem interaction.
   - `assistments_2009_2010.csv` → `ms_first_response_time` contains **15 negative values** (min **`-7,759,575 ms`**, ≈ `-2.15 hours`) and extreme max **`343,529,817 ms`** (≈ `95.4 hours`).
   - `oulad/studentAssessment.csv` → All non-null scores are valid within `[0, 100]` (**0 out-of-range**), though `329` are `0.0` and `173` are missing (`?`).
   - `oulad/studentVle.csv` → `sum_click` has extreme upper values up to **`6,977`** clicks on one site in one day (mean `3.72`; 0 rows `<= 0`).
   - `uci_student/` → All `G1`, `G2`, `G3` values are valid within `[0, 20]`. However, **`student-mat.csv` has 38 `G3 = 0` records (25 with `G2 > 0`)** and **`student-por.csv` has 15 `G3 = 0` records (8 with `G2 > 0`)**, indicating probable final-exam absences/dropouts coded as `0`.
5. **Attendance / Absence Range Distinction:**
   - **No dataset provides true attendance percentage (`0–100%`).**
   - `uci_student/` provides **absence counts** (`student-mat.csv`: `0`–`75`, 5 rows `> 30`; `student-por.csv`: `0`–`32`, 1 row `> 30`), without total scheduled classes, so attendance `%` cannot be computed accurately.
   - `oulad/` is a distance/online university — it has **VLE click logs**, not classroom attendance.
6. **Date / Timestamp Anomalies (Verified):**
   - `oulad/studentVle.csv`: **688,988 rows** have negative `date` (min `-25`, pre-course VLE access before day 0; valid in OULAD, documented as relative to start date `0`).
   - `oulad/studentAssessment.csv`: **2,057 rows** have `date_submitted < 0` (min `-11`), **`49,318` rows** are late (`date_submitted > assessments.date`), and `date_submitted` reaches day **`608`** (far past max module length `269`).
   - `oulad/studentRegistration.csv`: `0` rows have `date_unregistration < date_registration`.
   - `oulad/assessments.csv`: `0` rows have `date > module_presentation_length`; `11` Exam rows lack a due `date`.
   - `oulad/vle.csv`: `0` rows have `week_from > week_to`.
   - `assistments_2009_2010.csv`: No calendar timestamps exist — only relative sequence (`order_id`, `position`) and response duration (`ms_first_response_time`, with 15 negative clock/logging errors).
7. **Documentation Discrepancy (`OULAD.names`):**
   - `OULAD.names` Section 5 erroneously states `32,953` students in courses/registrations, while Section 9 **and the actual CSVs** contain **`32,593`** rows.

---

## 4. Dataset-Specific Inspection

### A. OULAD (Open University Learning Analytics Dataset)

- **Completeness:** All **7 expected CSVs** are present with **100% referential integrity**:
  - `studentInfo` ↔ `studentRegistration` exact 1:1 key match on `(code_module, code_presentation, id_student)` (0 mismatches).
  - `studentAssessment` → `assessments`: **0 orphan `id_assessment` rows**.
  - `studentVle` → `studentInfo` & `vle`: **0 orphan enrollment keys** and **0 orphan site keys**.
- **Relationships:**
  - `courses (code_module, code_presentation)` → 1:N → `assessments`, `vle`, `studentInfo`, `studentRegistration`
  - `studentInfo (code_module, code_presentation, id_student)` ↔ 1:1 ↔ `studentRegistration`
  - `studentInfo` → 1:N → `studentAssessment` (via `id_student`, joined through `assessments.id_assessment` to scope by module/presentation!)
  - `studentInfo` & `vle` → 1:N → `studentVle`
- **Engagement & Coverage Gaps:**
  - **5,416 students** in `studentInfo` have **zero assessment records**.
  - **3,365 enrollments** in `studentInfo` have **zero VLE interaction rows**.
- **Assessment Weight & Exam Quirks:**
  - Only **2 of 7 modules (`CCC`, `DDD`)** have `Exam` scores recorded inside `studentAssessment.csv` (`4,959` rows), despite all 22 presentations listing an `Exam` row in `assessments.csv`.
  - Non-exam weights sum to `100.0%` for 19 presentations, **but sum to `0.0%` for `GGG_2013J`, `GGG_2014B`, and `GGG_2014J`!** Total weight sums across all assessment types range across `[100.0, 200.0, 300.0]` (`CCC`/`DDD` quirks and double-counted Exam `100%`). Do **not** blindly compute weighted scores using `weight / sum(weight)` without per-module handling!
- **Candidate Target Variables:**
  - `final_result` (4-class: `Pass` 12,361, `Withdrawn` 10,156, `Fail` 7,052, `Distinction` 3,024; or binary/3-class risk mapping).
  - Weighted/mean non-exam assessment score (for completed students only — excluding `GGG` weight-zero caveat or computing unweighted mean).
  - Early-withdrawal flag (`final_result == "Withdrawn"`).
- **Critical Data Leakage Risks:**
  1. **`date_unregistration` (Severe Target Leakage):** Populated for **10,063 / 10,156 (`99.08%`)** of `Withdrawn` rows, **0** `Pass`, **0** `Distinction`, and only **9** `Fail`. Must be **dropped** for prediction (or restricted to survival/cutoff censoring!).
  2. **Post-cutoff assessments & VLE clicks:** Using full-term `studentVle` totals or late `studentAssessment` scores leaks outcomes for early-warning prediction. Define a strict **prediction cutoff day `T`** (e.g., Week 4 / Day 28, Mid-term / Day 120) and only aggregate events with `date <= T` and `date_submitted <= T`.
  3. **`Exam` rows & `is_banked = 1` (`1,909` rows):** Exclude `Exam` scores from predictors; flag or handle banked scores carried over from prior attempts.
  4. **Student-level group leakage:** `3,538` `id_student` IDs appear in multiple module-presentations — **must use `GroupShuffleSplit` / `GroupKFold` by `id_student`** (or temporal split by presentation `2013B/J -> 2014B/J`).

### B. UCI Student Performance (`student-mat.csv`, `student-por.csv`)

- **Scope:** Portuguese **secondary school** (2 schools: `GP`, `MS`; ages `15–22`) — **NOT university/college data.**
- **Academic Features & Grades:**
  - `student-mat.csv` (`395` rows): `G1` (`3–19`, mean `10.91`), `G2` (`0–19`, mean `10.71`, 13 zeros), `G3` (`0–20`, mean `10.42`, 38 zeros; `265` pass `>=10`, `130` fail `<10`).
  - `student-por.csv` (`649` rows): `G1` (`0–19`, mean `11.40`), `G2` (`0–19`, mean `11.57`, 7 zeros), `G3` (`0–19`, mean `11.91`, 15 zeros; `549` pass `>=10`, `100` fail `<10`).
- **Temporal Correlation & Leakage Risk:**
  - Math: `corr(G1, G3) = 0.801`, `corr(G2, G3) = 0.905`, `corr(G1, G2) = 0.852`.
  - Portuguese: `corr(G1, G3) = 0.826`, `corr(G2, G3) = 0.919`, `corr(G1, G2) = 0.865`.
  - Feeding `G1`/`G2` creates a **late-term** predictor; claiming early-warning performance with `G2` included is misleading temporal leakage. Evaluate three clearly separated settings: **Baseline/Enrollment** (no `G1/G2`), **Term 1** (`G1` only), and **Term 2** (`G1 + G2`).
  - Also **do not combine `student-mat.csv` and `student-por.csv` row-wise** without accounting for the **382 overlapping students** identified by `student-merge.R`.

### C. ASSISTments (`assistments_2009_2010.csv`)

- **Actual Format Discovered:** This is the **non-skill-builder problem-log export** (`1,011,079` rows, `20` columns, `8,519` users, `35,978` `problem_id`s, `22,039` `assistment_id`s, `6,163` assignments, `108` schools, `241` teachers) — **NOT** the expanded `skill_builder_data.csv` file.
- **Exact Column Availability Check (against the 10 expected columns):**

| Expected Column | Present? | Actual Equivalent / Notes |
| :--- | :---: | :--- |
| `user_id` | **Yes** | 8,519 unique students |
| `problem_id` | **Yes** | 35,978 unique problems (`assistment_id`: 22,039) |
| `skill_id` | **No** | Replaced by semicolon-delimited **`list_skill_ids`** (**57.17% missing**, 347 unique combos) |
| `skill_name` | **No** | Replaced by semicolon-delimited **`list_skills`** (**57.17% missing**, 336 unique combos; **139 unique individual skills** after splitting on `;`) |
| `correct` | **Yes** | `1`: 635,882; `0`: 374,431; **766 fractional partial-credit values** |
| `attempt_count` | **Yes** | `0`–`3,824` (21,788 zeros) |
| `hint_count` | **No** | **Absent** (no hint usage or `hint_total` columns) |
| `first_action` | **No** | **Absent** (cannot distinguish hint-first vs attempt-first!) |
| `opportunity` | **No** | **Absent** (would have to be derived strictly chronologically per user/skill using `order_id`, noting missing `list_skills` gaps) |
| `sequence_id` | **Yes** | 1,551 unique sequences (11,006 missing rows) |

- **Additional Actual Columns Present:** `order_id`, `assignment_id`, `assistment_id`, `original` (`1`: main problem 802,320; `0`: scaffolding sub-problem 208,759), `ms_first_response_time` (note suffix `_time`), `tutor_mode` (`tutor`, `test`, `pre`, `post`, `survey`), `answer_type` (`algebra`, `choose_1`, `fill_in_1`, `choose_n`, `open_response`, `rank`, `external`), `student_class_id`, `position`, `problem_set_type` (`LinearSection`, `MasterySection`, `RandomChildOrderSection`), `base_sequence_id`, `teacher_id`, `school_id`.
- **Topic / Skill Content:** Top individual skills among the `433,090` labeled rows (`356,286` single-skill + `76,804` multi-skill): `Proportion` (27,875), `Addition and Subtraction Integers` (24,929), `Conversion of Fraction Decimals Percents` (24,176), `Addition and Subtraction Fractions` (16,677), `Finding Percents` (15,827), `Percent Of` (15,740), `Multiplication and Division Integers` (14,771), `Median` (12,644), `Table` (12,054), `Pythagorean Theorem` (11,899). This is **middle-school / K–12 mathematics**, **not** university-level courses.
- **What CANNOT Be Inferred from This File:**
  - Hint-seeking behavior or bottom-out hints (no `hint_count`, `hint_total`, `bottom_hint`, or `first_action`).
  - Specific **mistake categories** (*conceptual*, *formula-related*, *calculation*): there is **no problem statement text**, **no student submitted answer text**, **no rubric/distractor mapping**, and **no error-type labels**!
  - Pre-recorded student mastery `opportunity` counts (must be engineered with strict filtering of missing skills and `original == 1` vs scaffolding!).
  - Exact calendar timestamps (cannot join with calendar days or measure spacing effects across real dates!).

---

## 5. Cross-Dataset Compatibility (Separate Components — NOT Merged)

- **Common Student Identifiers:** **None.** OULAD `id_student`, UCI anonymous rows (no ID), and ASSISTments `user_id` come from three completely different institutions, countries, grade levels, and years:
  - **OULAD:** UK online university adults (The Open University, 2013–2014).
  - **UCI Student Performance:** Portuguese secondary schools (`GP`/`MS`, Cortez & Silva 2008).
  - **ASSISTments 2009–2010:** US K–12 / middle-school online math tutoring logs.
- **Component Role Separation:**
  - **OULAD** → Primary benchmark for **university-level academic risk/outcome prediction** and **VLE behavioral engagement analysis** (with strict cutoff-day feature engineering).
  - **UCI Student Performance** → Lightweight **secondary-school tabular baseline & SHAP interpretability demo** (never presented as college-level predictive accuracy).
  - **ASSISTments 2009–2010** → Separate **question-response, skill-level mastery analysis, and knowledge tracing (BKT/DKT) benchmark** (using the 433,090 skill-tagged K–12 math rows after multi-skill/partial-credit decisions).
- **Why They Must Remain Separate:** Merging unrelated cohorts creates fabricated cross-domain relationships, invalidates temporal causality, and violates academic research validity.

---

## 6. Research Feasibility Assessment

| Research Task | OULAD | UCI Student Performance | ASSISTments 2009–2010 |
| :--- | :--- | :--- | :--- |
| **1. Academic performance prediction** | **Supported** — Course-level `final_result` & assessment scores across 32,593 enrollments (note `GGG` weight=0 & Exam missing in 5/7 modules). | **Partially supported** — Predicts secondary-school `G3` (`0–20`), **not** college performance; small sample (395 Math / 649 Por). | **Not supported** (for course grades) / **Partially supported** (only for next-problem correctness `correct`, no course exam/final grade exists). |
| **2. Academic risk classification** | **Supported** — Natural 4-class `final_result` (`Withdrawn`, `Fail`, `Pass`, `Distinction`) maps cleanly to risk tiers with cutoff-day early-warning windows. | **Partially supported** — Pass/Fail (`G3 < 10`) or 3-tier bands on secondary-school cohorts only; risk of `G3=0` absence distortion. | **Not supported** (no pass/fail or course dropout/withdrawal labels; only local item correctness & `attempt_count`). |
| **3. Explainable AI using SHAP** | **Supported** — Clean tabular demographic + cutoff-aggregated assessment/VLE features ideal for TreeSHAP / LinearSHAP. | **Supported** — Clean, low-dimensional 33-column tabular data ideal for demonstrating SHAP (with secondary-school disclaimer). | **Partially supported** — Possible on tabular engineered KT/interaction features (`attempt_count`, rolling accuracy, `ms_first_response_time`, `answer_type`), less meaningful without hint/semantic features. |
| **4. Topic-level weakness identification** | **Not supported** — `vle.csv` records `activity_type` (`resource`, `forumng`, `quiz`, etc.), **not** syllabus topics/concepts, and `assessments.csv` lacks topic tags. | **Not supported** — Only course-level grades (`Math` vs `Portuguese`); zero topic/chapter breakdown. | **Partially supported** — 139 math skill tags via `list_skills`, **but 57.17% of rows have missing skill tags**, 76,804 rows are multi-skill, and topics are K–12 math only. |
| **5. Mistake-category identification** (*conceptual / formula / calculation*) | **Not supported** — Numeric assessment scores only; no question items, responses, or error labels. | **Not supported** — Term grades only; zero question-level or response data. | **Not supported** — Has item correctness and `answer_type`, **but no question text, no student wrong-answer text, no distractor info, and no error-category labels.** |
| **6. Personalized resource recommendations** | **Partially supported** — Can map weak engagement types to generic VLE `activity_type` patterns (`oucontent`, `forumng`, `quiz`), **not** topic-specific external learning resources (no topic metadata or content library). | **Not supported** — No topic/skill deficits, no resource catalog, no item interactions. | **Partially supported** — On the 42.83% skill-tagged subset, can recommend practice by weak `list_skills` tag if paired with an external curated K–12 math resource mapping (`data/external/`). |
| **7. Adaptive learning & knowledge tracing** | **Not supported** (fine-grained KT) / **Partially supported** (coarse weekly engagement/TMA sequence modeling only — no problem-level items or skills). | **Not supported** — Only 3 static term grades (`G1`, `G2`, `G3`); zero interaction sequences. | **Supported** — 1,011,079 ordered interactions (`order_id`, `user_id`, `problem_id`, `correct`, `original`, `attempt_count`, `ms_first_response_time`, `list_skill_ids` on 433k rows) support BKT/DKT/SAKT on the skill-tagged subset (caveat: no `hint_count`, `first_action`, or calendar timestamps). |

---

## 7. Verified Findings vs. Assumptions / Limitations

- **Verified directly from disk & script output:** All file paths/sizes, row/column counts, missing counts & `?` sentinels, `OULAD.names` typo (`32,953` vs `32,593`), `studentVle.csv` duplicates, `imd_band = '10-20'`, `date_unregistration` leakage matrix, `GGG` zero non-exam weights, `Exam` presence only in `CCC`/`DDD`, UCI `382`-student demographic overlap, UCI `G3=0` & correlations, ASSISTments exact 20 columns, `57.17%` missing `list_skills`, `766` fractional `correct` values, `21,788` zero `attempt_count`, `15` negative `ms_first_response_time` rows, and `12,856` whitespace-padded `list_skills` rows.
- **Important Caveat on `duplicate_rows` for large files:** Full-file duplicate counts for `studentVle.csv` (`787,170`) and `assistments_2009_2010.csv` (`0`) used 64-bit pandas row hashes; `studentVle.csv` duplicates were additionally verified as exact duplicates inside the first 250k rows.
- **Important Caveat on `studentVle.csv` RAM:** Reading `studentVle.csv` whole into Pandas requires ~`1.37 GB+` (and `>3 GB` during string parsing). Feature engineering **must** stream in chunks (or use DuckDB/Polars).
- **Dataset-Domain Limitation:** None of these three public datasets contains real Indian/current-institution **college engineering/CS** curriculum topics, attendance percentages, or mistake-category labels. Phase 1 institutional predictions still require real anonymized institutional Excel data for college deployment validity.

---

## 8. Recommended Next Step Before Model Development

1. **Standardize Directory Layout (without touching `raw/`):** Create `backend/data/processed/` and `backend/data/external/` (leaving `backend/data/raw/` strictly read-only) and decide whether to keep raw files under `backend/data/raw/` or reference them via a single config constant.
2. **Write a Clean, Explicit Preprocessing Spec (`docs/data_contract.md`) for Each Separate Module** before training any model:
   - **OULAD Early-Warning Risk Pipeline (Primary ML Benchmark):** Define exact cutoff day(s) (`T = 28, 60, 90, 120`), drop `date_unregistration` and `Exam` rows, fix `imd_band` (`'10-20'` → `'10-20%'`), handle `studentVle.csv` deduplication via chunked streaming (or DuckDB), handle `GGG` zero-weight anomaly explicitly, and split using **`GroupKFold` / temporal presentation split by `id_student`** (`2013B/J → 2014B/J`).
   - **UCI Baseline Pipeline:** Keep strictly separated as a secondary-school benchmark with explicit academic-level labeling, accounting for the `382` overlapping students and testing with/without `G1`/`G2`.
   - **ASSISTments Skill-Level / KT Pipeline:** Filter to `list_skills` non-null (`433,090` rows, noting 57.17% drop), strip whitespace in `list_skills`, decide multi-skill expansion (`76,804` rows), binarize or keep fractional `correct` (`766` rows), filter/flag `ms_first_response_time < 0` (`15` rows) and `attempt_count == 0` (`21,788` rows), and map `list_skills` to a curated external resource catalog if building resource recommendations later.
   - **Reframe Mistake-Category Diagnosis:** Because **none** of the 3 datasets supports conceptual/formula/calculation mistake labels, either collect a small labeled institutional/quiz response dataset with error tags or explicitly document mistake-category diagnosis as future work / LLM-assisted quiz-item annotation in a later phase (with human validation).

