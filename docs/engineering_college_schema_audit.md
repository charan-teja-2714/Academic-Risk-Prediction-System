# Engineering Academic Schema Design Audit

**Audited Artifacts (Read-Only):**
1. [engineering_college_data_schema.md](engineering_college_data_schema.md) (`48,651 B`, version `0.1.0-draft`)
2. [engineering_institution_config.example.json](../config/engineering_institution_config.example.json) (`5,597 B`, version `0.1.0-draft`)

**Audit Date:** `2026-12-24`  
**Audit Scope:** Design review only — zero application code, databases, OULAD models, datasets, frontend files, or original design artifacts were modified.

---

## Executive Verdict: **`APPROVE WITH CHANGES`**

The design establishes strong multi-tenant isolation (`institution_id` on every table), raw-plus-normalized score preservation, explicit missing-value reason codes, physical separation between feature snapshots and outcomes, and zero Vignan/JNTU hardcoding. However, **6 critical structural/leakage issues**, **2 Excel template grain defects**, **doc-to-JSON naming drift**, and **missing formal config validation** must be resolved before freezing the schema, generating Excel templates, or implementing database migrations.

---

## 1. Audit Findings — Database Design

### What Works Well
- Consistent multi-tenant scoping: `institution_id` appears in the primary key of 22/23 entities (all except root `institutions`), and business codes (`regulation_code`, `subject_code`, `anonymous_student_id`) are uniquely scoped within `institution_id`.
- Physical separation of `prediction_snapshots_{subject,semester}` from `final_{subject,semester}_outcomes` reduces accidental outcome leakage.
- Explicit provenance tracking via `data_ingestion_batches` (`file_sha256`, `template_version`, `retention_expires_at`).

### Primary Key, Foreign Key & Consistency Issues
| ID | Severity | Location | Finding |
| :--- | :---: | :--- | :--- |
| **DB-1** | **Critical** | `student_records` (L108) | Scalar `programme_id`, `department_id`, `batch_id`, and `regulation_id` on `student_records` overwrite history if a student transfers department, programme, or regulation. |
| **DB-2** | **Critical** | `final_subject_outcomes` (L118) | PK `(institution_id, subject_enrollment_id)` allows only **one** outcome per enrollment, breaking initial-regular vs. revaluation vs. supplementary/improvement history. |
| **DB-3** | **Critical** | `model_predictions_log` (L121) | Polymorphic FK (`prediction_snapshots_subject` OR `prediction_snapshots_semester`) cannot be enforced natively by SQLite or PostgreSQL FK constraints. Also missing from the Mermaid ERD (Section 2). |
| **DB-4** | **Critical** | `assessment_records` (L115) | References `subject_enrollments` and `assessment_components` separately without including `offering_id` in both composite FKs — permits attaching a mark from Offering B to a student enrolled in Offering A. |
| **DB-5** | **Medium** | `subject_enrollments` / `semester_enrollments` (L111–L112) | No FK connects `subject_enrollments` to `semester_enrollments` (allows orphan subject enrollments without a semester enrollment, or mismatched `semester_id`). |
| **DB-6** | **Medium** | `subject_enrollments` / `subjects` (L109, L111) | `subjects` scopes to `academic_regulations`, but `subject_enrollments` lacks `applicable_regulation_id` — ambiguous when an older-regulation backlog student enrolls in a newer-regulation offering. |
| **DB-7** | **Medium** | `assessment_components` (L113) | Doc config describes `best_k` and `scaling_target`, and `attendance_records` references `optional prediction_checkpoints`, yet `assessment_components` lacks `best_k`, `is_mandatory`, `min_pass_pct`, and `scaling_target`, and `attendance_records` has no `UNIQUE` constraint preventing duplicate/overwritten checkpoint rows. |
| **DB-8** | **Low** | `academic_regulations` (L100) | Stores `config_json` with `effective_from_year`/`effective_to_year` — lacks `config_checksum_sha256`, `approved_by_role`, and `approved_at` for immutable regulation auditing. |
| **DB-9** | **Low** | `data_ingestion_batches` (L120) | `ingestion_batch_id` is referenced from `subject_enrollments`, `assessment_records`, `attendance_records`, and `final_*_outcomes`, but ERD omits links from `data_ingestion_batches` to `semester_enrollments` and `course_offerings`. |

### Practicality of the 23-Entity Design
- **Verdict:** Sound as a long-term multi-tenant target architecture, **over-normalized for an initial single-institution Phase 3 historical Excel pilot**.
- **Redundant / Deferrable for Phase 3 MVP:**
  - `programme_departments` — defer unless the pilot institution actually runs cross-department shared programmes on day one.
  - `model_predictions_log` — defer until Phase 4 trained/validated models exist.
  - Separate OLTP tables `prediction_snapshots_subject` / `prediction_snapshots_semester` — during Phase 3–4 experimentation, immutable snapshot tables can be materialized as versioned Parquet/CSV artifacts in the data pipeline before promoting to database tables.
- **Recommended Phased Adoption:** Keep **~13 core entities** for Phase 3 ingestion (`institutions`, `academic_regulations`, `programmes`, `departments`, `batches`, `academic_years`, `semesters`, `student_records` + temporal assignments, `subjects`, `course_offerings`, `subject_enrollments`, `semester_enrollments`, `assessment_components`, `attendance_records`, `assessment_records`, `final_subject_outcomes`, `final_semester_outcomes`, `data_ingestion_batches`), grouping minor reference catalogs cleanly.

---

## 2. Critical Issues Summary

1. **No temporal history for student department/programme/regulation changes** (`DB-1`) — overwrites past cohort context and introduces leakage on transfers/readmissions.
2. **1:1 `final_subject_outcomes` PK drops revaluation and supplementary attempts** (`DB-2`) — destroys the unbiased first-sit target needed for early-warning ML.
3. **Unenforceable polymorphic FK in `model_predictions_log`** (`DB-3`) — breaks strict relational integrity.
4. **Missing `offering_id` in composite FKs on `assessment_records`** (`DB-4`) — permits cross-offering mark contamination.
5. **Late-published prior-semester results leak via `< current_semester.start_date`** (`LK-1`, Section 5 below) — must gate strictly on `outcome_recorded_at <= cutoff_timestamp`.
6. **Excel Template 1 grain collision & mixed audit columns** (`EX-1`, `EX-2`, Section 7 below) — breaks multi-checkpoint / theory+lab attendance and mixes end-of-term status onto the feature input sheet.

---

## 3. Recommended Improvements

1. **Add `student_academic_assignments`** (`(institution_id, assignment_id)` with `student_key`, `programme_id`, `department_id`, `batch_id`, `regulation_id`, `effective_from_semester_id`, `effective_to_semester_id`, `change_reason`) and snapshot `programme_id`/`department_id`/`regulation_id` on `semester_enrollments` at enrollment time.
2. **Change `final_subject_outcomes` PK** to `(institution_id, outcome_id)` with `UNIQUE (institution_id, subject_enrollment_id, outcome_type, attempt_seq)` where `outcome_type` ∈ `{initial_regular, revaluation, supplementary, improvement}` and `is_primary_first_sit` is enforced uniquely per enrollment.
3. **Replace polymorphic FK in `model_predictions_log`** with two typed nullable FKs (`subject_snapshot_id`, `semester_snapshot_id`) plus `CHECK ((subject_snapshot_id IS NOT NULL) <> (semester_snapshot_id IS NOT NULL))`, or split into `subject_predictions_log` and `semester_predictions_log`.
4. **Enforce offering-scoped composite FKs** on `assessment_records` using `(institution_id, offering_id, subject_enrollment_id)` and `(institution_id, offering_id, component_id)` (adding unique keys to parent tables).
5. **Link `subject_enrollments` to `semester_enrollments`** via `(institution_id, student_key, semester_id)` and add `applicable_regulation_id` to `subject_enrollments`.
6. **Add timestamped `enrollment_status_events`** (or immutable `status_as_of_cutoff`) instead of overwriting `current_status` / `status_effective_date` on `subject_enrollments`.
7. **Publish a Draft 2020-12 JSON Schema** (`config/engineering_institution_config.schema.json`) with two validation modes: `draft` (placeholders allowed) and `active` (zero nulls on required fields, contiguous `grade_bands`, weight sums = `100`, `best_k <= group size`).
8. **Align naming** between `engineering_college_data_schema.md` and `engineering_institution_config.example.json` (see Section 6).

---

## 4. Academic Edge Cases Not Covered (or Only Partially Covered)

| Edge Case | Status | Gap & Needed Change |
| :--- | :---: | :--- |
| **Backlogs & supplementary exams** | **Partial** | Supported for **re-enrolling** in a later offering (`enrollment_type = backlog`), **not** for supplementary exams taken without re-attending classes (same internal marks + new external attempt) due to 1:1 `final_subject_outcomes` PK (`DB-2`). |
| **Repeated subjects** | **Supported (minor gap)** | `attempt_number >= 1` handles repeats across offerings, but lacks a link `previous_enrollment_id` connecting repeat attempt `n` to failed attempt `n-1` and lacks `applicable_regulation_id` when curriculum changed. |
| **Subject withdrawals** | **Partial** | `current_status = withdrawn` + `status_effective_date` exist, but there is no `enrollment_status_events` history — a student who drops, re-adds, or withdraws cannot be reconstructed cleanly across checkpoints, and `withdrawal` is lumped without distinguishing `approved_drop` vs. `academic_withdrawal`. |
| **Semester promotion & detention** | **Partial** | `semester_result_status` covers `promoted`/`detained`, but lacks `detention_reason` (`attendance_shortage` vs. `credit_deficit` vs. `disciplinary`) and lacks `readmission_semester_id` / `gap_semesters_count` for detained students rejoining a later batch/regulation. |
| **Different credit systems** | **Partial** | Supports numeric `credits`, `is_credit_bearing`, and `audit`. Does **not** explicitly model `L-T-P` breakdown (optional metadata), zero-credit mandatory pass courses (`pass_fail_only`, excluded from SGPA denominator but blocking promotion!), or credit-transfer exemptions (lateral entry / exchange). |
| **Different assessment patterns** | **Partial** | Supports internal/external/assignment/quiz/lab, but `assessment_components` omits `best_k`, `drop_lowest`, `scaling_target`, and `is_mandatory` component-level pass minimums. Also lacks **group-project / continuous-rubric / viva** flags if external practicals differ from theory exams. |
| **Different grading systems** | **Partial** | Supports configurable `scale_type`, `scale_max`, and `grade_bands`, but lacks **relative grading metadata** (e.g., `grading_method: absolute | relative_cohort`), cohort-pass-curve indicators, and **SGPA/CGPA recalculation flags** for grade replacement vs. transcript retention. |
| **Missing / incomplete records** | **Strong** | Well-defined `attempt_status` and `attendance_records.data_status` enums prevent fake zero-filling. Minor gap: lacks explicit `source_missing_reason` for `prior_sgpa_last_term` (e.g., `first_semester_entrant` vs. `lateral_entry_no_prior_college_gpa` vs. `late_result_not_published` vs. `missing_unrecorded`). |
| **Department / programme changes** | **Not Covered** | `student_records` stores scalar `programme_id`, `department_id`, `batch_id`, and `regulation_id` (`DB-1`). Transfers overwrite history; also **lateral-entry diploma students** entering at Semester 3 have no explicit `starting_semester_index` field. |
| **Double / elective / minor / honors tracks** | **Not Covered** | No `curriculum_bucket` (core / professional elective / open elective / minor / honors) to distinguish mandatory vs. optional subjects in semester risk or promotion rules. |
| **Grade revaluation / moderation / grace marks** | **Partial** | Only boolean `includes_revaluation` exists; original pre-reval marks, grace marks added, and moderation adjustments are lost without multi-row `final_subject_outcomes`. |

---

## 5. Data Leakage Risks (Conceptual Scenario Walkthrough)

| Scenario | Leakage Verdict | Specific Risk Identified | Required Guardrail |
| :--- | :---: | :--- | :--- |
| **Prediction after IA1** | **Risk Present (High)** | (1) `L343` checks `graded_at <= cutoff` only *"if populated"* — if historical Excel omits `graded_at`, makeup/late IA1 retest or post-IA1 marks could leak into the IA1 snapshot. (2) Attendance snapshots lack immutable `UNIQUE (..., as_of_timestamp)` versioning, risking post-term condoned/adjusted attendance overwriting IA1 attendance. | Require `missing_graded_at_policy` (flag/exclude when unknown) + immutable checkpoint-keyed attendance rows + assert `max(attendance.as_of_timestamp) <= cutoff`. |
| **Prediction after IA2** | **Risk Present (Medium)** | (1) `best_k` / `drop_lowest` internal aggregation applied on **full-semester** component lists instead of only components `scheduled_date <= IA2_cutoff` leaks knowledge of future components. (2) `status_effective_date` sitting on `Enrollments_And_Attendance` (`L310`) risks accidental inclusion during manual sheet use. | Compute `best_k` strictly over conducted `<= cutoff` components; move audit-only status fields off feature sheets. |
| **Prediction before semester exams** | **Risk Present (Medium–High)** | Pre-final **detention** / **hall-ticket eligibility** decisions often incorporate post-cutoff attendance condonation or grace internal marks! `is_external_final == true` blocks end-sem theory/lab marks, but does **not** explicitly block final-frozen internal marks amended after `cutoff_timestamp` (e.g., `internal_final_score` vs. raw IA components). | Never feed `final_subject_outcomes.internal_final_score` into pre-exam snapshots; use only `assessment_records` with `published/graded <= cutoff`. |
| **Student with previous backlogs** | **Risk Present (High)** | `L345` gates prior history with `outcome_recorded_at < current_semester.start_date`. In practice, odd-semester results are often declared **after** even-semester starts (`outcome_recorded_at > start_date`, or before IA2 but after IA1!). Conversely, using `cumulative_backlogs_after_term` or resolved backlog status updated *after* a supplementary exam retroactively changes `prior_active_backlogs`! | Gate prior-term outcomes strictly by `outcome_recorded_at <= snapshot.cutoff_timestamp` (not `< start_date`), and compute `prior_active_backlogs` as-of `cutoff_timestamp` from immutable outcome events! |
| **Missing assessment records** | **Low–Medium Risk** | Good explicit enums prevent turning `pending_grading` into `0`. However, **informative missingness** exists: if `absent` and `pending_grading` are collapsed into `NULL` by a downstream imputer, the model loses the real distinction (absenteeism vs. teacher grading delay). Also `assessment_completion_ratio` denominator (`due components`) must exclude `exempt` / cancelled tests so denominators stay truthful. | Encode `components_absent_count`, `components_pending_count`, and `components_exempt_count` as separate features; compute `completion_ratio` excluding `exempt` & `not_yet_conducted`. |

---

## 6. Multi-Institution Compatibility Findings

**Question:** *Can two institutions with different internal assessment patterns, grading rules, and attendance policies use the same schema without code changes?*

- **Core relational schema:** **Yes, mostly** — `institution_id`, `academic_regulations`, `assessment_components`, and `config_json` decouple mark scales, component categories, credits, attendance thresholds, and grade bands without hardcoded Vignan/JNTU logic.
- **Barriers that would currently still require code changes:**
  1. No executable **rule-interpreter contract** or JSON Schema for `aggregation_rule` (`weighted_mean`, `best_k_of_n`, `drop_lowest`, `scaling_target`), `approved_leave_policy`, or `pass_criteria` (expressions like *"40% combined AND 35% external"* vs. *"separate theory & lab pass"* are free-text notes right now).
  2. **Cross-institution feature comparability:** Even with identical column names, `internal_score_pct_of_conducted` at Institution A (2 midterms = 40% weight, strict grading) is **not** identically distributed to Institution B (3 tests + continuous quizzes = 50% weight, lenient grading). Pooling requires regulation-aware stratification or per-institution models (as noted in Open Question #7).
  3. **Term-structure mismatch:** `semesters` handles `odd`/`even`/`summer`/`trimester`, but `credit_structure` and `pass_criteria` assume `program_semester_number` without defining conversion for `annual` or `quarter` systems.
  4. **Doc vs. JSON Config Naming Drift (must unify before writing code):**

| Concept | `engineering_college_data_schema.md` | `engineering_institution_config.example.json` |
| :--- | :--- | :--- |
| Regulation dates | `effective_from_year`, `effective_to_year` | `effective_from_admission_year`, `effective_to_admission_year` |
| Attendance granularity | `tracked_per_subject_or_overall` | `tracking_granularity` |
| Approved leave | `approved_leave_counts_as_present` (`bool`) | `approved_leave_policy` (`string`) |
| `best_k` & `drop_lowest` | Mentioned in Section 5 (`drop_lowest`, `scaling_target`) | Only `best_k` present; `drop_lowest` and `scaling_target` missing |
| Subject types vs. patterns | Declares `theory`, `laboratory`, `hybrid`, `project`, `audit` | `assessment_patterns` only includes `theory` and `laboratory` |
| Internal vs. external split | Section 5 specifies internal vs. external split % | JSON omits `internal_weight_pct` / `external_weight_pct` |

---

## 7. Excel Template Readiness

### Actual Status (Verified via Repository Scan)
- **Generated `.xlsx` templates exist?** **NO.** Only legacy Phase 1 files (`sample_data/demo_students_*.xlsx`) and 2 runtime uploads (`backend/data/uploads/*.xlsx`) exist in the repository.
- Both `Subject_Level_Historical_Template_v0.1.xlsx` and `Semester_Level_Historical_Template_v0.1.xlsx` are **documentation specifications only**.

### Missing Columns, Grain Bugs & Validation Requirements
**Template 1 (`Subject_Level_Historical_Template_v0.1.xlsx`)**
1. **Grain bug (`EX-1`):** `Enrollments_And_Attendance` (`L310`) combines 1:1 enrollment fields with attendance fields (`attendance_scope`, `as_of_date`, `classes_conducted`, ...). If an offering has both theory + lab attendance OR exports multiple checkpoints (`IA1`, `IA2`, `pre-final`), rows duplicate enrollment metadata. **Fix:** split into `Student_Enrollments` (1 row per student × offering) and `Attendance_Snapshots` (1 row per student × offering × `attendance_scope` × `as_of_date`).
2. **Leakage hygiene bug (`EX-2`):** `status_at_end_audit_only` and `status_effective_date_audit_only` sit on the feature input sheet (`L310`). **Fix:** move both onto `Final_Outcomes_TargetOnly` or a dedicated `Enrollment_Status_Audit` sheet.
3. **Missing columns:** `applicable_regulation_code` (backlog students), `previous_offering_code` / `previous_enrollment_link` (repeat tracking), `outcome_type` (`initial_regular`/`revaluation`/`supplementary`/`improvement`) + `outcome_attempt_seq` on `Final_Outcomes_TargetOnly`, `best_of_group` + `best_k` + `is_mandatory` + `component_min_pass_pct` on `Assessment_Components`, `prior_outcomes_as_of_date` + `prior_missing_reason`, and `programme_code`/`department_code` transfer fields on `Student_Enrollments`.
4. **Missing validation spec:** Exact regex/length rules for `offering_code`, `component_code`, `anonymous_student_id`; explicit cross-sheet referential checks (`Assessment_Marks.component_code` must exist in `Assessment_Components` **for that exact `offering_code`**); dropdown source `_AllowedValues` sheet specification; date order rules (`enrollment_date <= scheduled_date <= cutoff_date <= outcome_recorded_date`).

**Template 2 (`Semester_Level_Historical_Template_v0.1.xlsx`)**
1. **Leakage hygiene bug:** `enrollment_status_audit_only` and `status_effective_date_audit_only` sit on `Semester_Snapshot_Inputs` (`L321`). **Fix:** move to `Final_Semester_Outcomes`.
2. **Missing columns:** `prior_outcomes_as_of_date`, `prior_missing_reason`, `backlog_repeat_credits`, `subjects_missing_attendance_count`, `subjects_below_condonation_min_count`, `std_subject_internal_pct`, `mean_internal_pct_derivation_mode` (`computed_from_subject_sheet` vs. `institution_supplied`), `scale_type`, `attendance_min_pct_applied`.
3. **Missing relationship spec:** Clarify how `Semester_Level` links back to `Subject_Level` `ingestion_batch_id` when programmatically aggregated, and require `scale_max` validation (`0 <= sgpa <= scale_max`).

---

## 8. Configuration Validation Findings (`engineering_institution_config.example.json`)

| Check | Status | Details |
| :--- | :---: | :--- |
| **JSON syntax & placeholder safety** | **Pass** | Valid JSON (`11` top-level keys), `"example_only": true`, zero Vignan/JNTU hardcoding. |
| **Required keys & formal schema** | **Fail** | No Draft 2020-12 JSON Schema exists; `internal_weight_pct` / `external_weight_pct`, `scaling_target`, and `assessment_patterns` for `hybrid`/`project`/`audit` are missing. |
| **Data types & allowed values** | **Partial** | `approved_leave_policy` is a free string (doc says `bool`); `rounding_mode`, `scale_type`, `term_structure`, `aggregation_rule` lack declared enums; `drop_lowest` is missing from `aggregation_rule`. |
| **Draft vs. Active null handling** | **Gap** | Many critical keys are `null` or `[]` (`data_retention_days`, `grade_bands`, `max_score`, `minimum_pct_for_eligibility`, `treat_absent_as_zero_in_score_aggregates`, `has_external_exam` on `laboratory`/`project`). Needs explicit **two-mode validation**: `draft` permits `null`, `active` strictly forbids `null` on required fields. |
| **Versioning & governance** | **Gap** | Has `config_schema_version` and `academic_regulation.version`, but lacks `effective_from_date`, `config_checksum_sha256`, `approved_by_role`, and `approved_at`. |
| **Missing-value policies** | **Strong** | `never_impute_pending_or_unrecorded_as_zero: true` and explicit allowed status lists match the data dictionary cleanly. Only `treat_absent_as_zero_in_score_aggregates` needs non-null resolution before activation. |
| **Cross-field rule validation** | **Missing** | Needs validators for: `grade_bands` non-overlapping/contiguous covering `[0, 100]` with `grade_point <= scale_max`; `weight_within_internal_pct` summing to `100` (when weighted); `condonation_band_min_pct <= minimum_pct_for_eligibility <= 100`; `1 <= best_k <= count(best_of_group)`; `min_credits_per_term <= max_credits_per_term`. |

---

## 9. Final Recommendation

**Verdict: `APPROVE WITH CHANGES`**

Do **not** redesign from scratch — the multi-tenant isolation model, physical snapshot/outcome separation, explicit missingness taxonomy, and non-hardcoded regulation architecture are solid. Before proceeding to Phase 2 finalization or Phase 3 Excel template generation:

1. **Resolve Critical DB Issues (`DB-1`–`DB-4`)**: temporal `student_academic_assignments`, multi-row `final_subject_outcomes`, typed FKs in `model_predictions_log`, and `offering_id`-scoped composite FKs in `assessment_records` (plus update ERD to match).
2. **Tighten Leakage Guardrails**: gate prior-term outcomes on `outcome_recorded_at <= cutoff_timestamp`, require immutable checkpoint attendance records, handle missing `graded_at` explicitly, compute `best_k` strictly `<= cutoff`, and split `absent`/`pending`/`exempt` counts.
3. **Unify Doc + JSON Config & Add JSON Schema**: fix the 6 naming/field mismatches, add `hybrid`/`project`/`audit` patterns, internal/external split %, cross-field validators, and `draft` vs. `active` validation modes.
4. **Fix Template 1 & 2 Specs Before Generating Empty `.xlsx` Files**: split `Attendance_Snapshots`, move audit-only status fields onto target/audit sheets, and add the missing regulation/attempt/prior-outcome-date columns.
5. **Document a Phased Core-13 MVP Subset** so initial institutional pilot ingestion stays practical without sacrificing future multi-institution extensibility.

