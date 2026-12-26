# Engineering Academic Schema Revision Report (v0.2.0 → v0.3.0-draft)

**Date:** `2026-12-24`  
**Resolves:** All Critical (`F-1`–`F-4`), High (`F-5`–`F-8`), Medium (`M-1`–`M-5`), and Low (`L-1`–`L-2`) findings from Task 5.3  
**Frozen Deliverables:**
- [engineering_college_data_schema.md](engineering_college_data_schema.md) (`v0.3.0-draft`)
- [engineering_institution_config.example.json](../config/engineering_institution_config.example.json) (`v0.3.0-draft`)
- [engineering_institution_config.schema.json](../config/engineering_institution_config.schema.json) (JSON Schema Draft 2020-12)
- [engineering_college_schema_revision_report.md](engineering_college_schema_revision_report.md) *(this report)*
- [engineering_college_schema_final_audit.md](engineering_college_schema_final_audit.md) *(updated final resolution matrix & verdict)*

---

## 1. Key Changes from v0.2.0-draft to v0.3.0-draft

1. **MVP Simplified & Zero Dangling Dependencies (`F-1`):**
   - Explicitly enumerated **20 Definitive MVP Tables** (`#1–#20`) and **6 Deferred Tables** (`#21–#26`, including deferred `student_academic_assignments` — justified because `semester_enrollments` already snapshots `programme_id`, `department_id`, `batch_id`, and `regulation_id` per term with zero blocking FKs!).
   - Removed the FK from `attendance_records` to deferred `prediction_checkpoints` (now uses `as_of_timestamp` + optional string `checkpoint_code` validated against regulation `config_json`).
2. **Immutable Multi-Attempt Assessments & Multi-Revision Semester Outcomes (`F-2`, `F-3`):**
   - `assessment_records` now tracks immutable `attempt_seq >= 1` + `is_initial_attempt` + partial unique index `WHERE is_initial_attempt = true` + `CHECK (NOT is_initial_attempt OR (attempt_seq = 1 AND is_retake = false))`.
   - `final_semester_outcomes` upgraded to multi-revision PK `(institution_id, semester_outcome_id)` with `outcome_revision_seq`, `outcome_event_type`, `is_initial_declaration`, partial unique index, and `CHECK`.
3. **Strict Composite FKs & Cross-Row Constraint Hygiene (`F-4`):**
   - Added explicit `student_key` and `semester_id` columns on `subject_enrollments`, `UNIQUE (institution_id, semester_id, offering_id)` on `course_offerings`, and dual composite FKs physically enforcing same-semester enrollment consistency.
   - Replaced impossible SQL `CHECK` wording on deferred `student_academic_assignments` with PostgreSQL `EXCLUDE USING gist` / SQLite trigger / Python validator using monotonic `effective_from_seq` / `effective_to_seq` integers.
   - Tightened `model_predictions_log` XOR `CHECK` to enforce `scope` parity.
   - Added partial unique index + `CHECK (NOT is_primary_first_sit OR outcome_type = 'initial_regular')` on `final_subject_outcomes`.
4. **Complete Self-Contained Data Dictionary (`F-5`):** Restored full field definitions across **all 26 entities** in Section 6 (no delta references back to `v0.1.0`).
5. **Hardened Draft 2020-12 JSON Schema & `FormatChecker()` Mandate (`F-6`, `F-7`, `F-8`, `M-3`, `M-5`):**
   - Added `minItems: 1` on active non-audit `components`, `if/then` checks for `best_k_of_n`, `drop_lowest`, `is_external_final`, and relative `timing_mode` offsets, `contains` checks on `subject_types` and status lists, enum-constrained `non_numeric_grades`, and lowercase `^[a-f0-9]{64}$` SHA-256 regex.
   - Added dedicated `activeAuditPattern` allowing `max_score: null` for ungraded pass/fail audit courses (`F-7`).
   - Enforced `missing_graded_at_policy == "exclude_from_cutoff_snapshot"` and `unknown_condonation_feature_policy == "exclude_from_snapshot"` in `active` mode, and replaced boolean `is_condoned_adjusted` with enum `condonation_status` (`raw_pre_condonation`/`condoned_adjusted`/`unknown`) (`F-8`).
   - Added typed `$defs` schemas: `ltpMetadata`, `subjectRuleOverride`, and `offeringPolicyOverride` (`M-3`).
   - Documented all **16 companion Python cross-field invariants** and mandatory `FormatChecker()` usage.
6. **Semester Status Events, Relative-Grading Guard, Template & Governance Polish (`M-1`, `M-2`, `M-4`, `L-1`, `L-2`):**
   - Added `semester_status_events` (`#12`, MVP) and `Semester_Status_Audit` sheet on both templates.
   - Updated Template 1 (`Attendance_Snapshots` uniqueness includes `condonation_status`, `Assessment_Marks` adds `attempt_seq`/`is_initial_attempt`, `Metadata` adds `export_mode`, `Student_Enrollments` clarifies cross-batch `previous_offering_code` lookup) and Template 2 (`UNIQUE(anonymous_student_id, semester_label, cutoff_checkpoint_code)` + `Final_Semester_Outcomes` revision cols).
   - Added explicit rule prohibiting relative-grading cohort curve parameters from entering prediction features (`M-4`).
   - Added `deidentification_version` and `ethics_approval_ref` on `data_ingestion_batches` (`L-1`); documented `programme_departments` deferral (`L-2`).
   - Documented **SQLite** (single-institution prototype) vs. **PostgreSQL** (multi-institution production) trade-offs transparently without locking in the final engine prematurely.

---

## 2. Live Verification Summary (`jsonschema 4.23.0`, Draft 2020-12 + `FormatChecker()`)

- Meta-schema validation (`check_schema`): **PASS**
- `engineering_institution_config.example.json` (`config_mode: "draft"`): **PASS (`0` errors)**
- Complete in-memory `active` fixture (including `audit` with `max_score: null`): **PASS (`0` errors)**
- Negative rejection tests (**15 / 15 rejected**):
  - `draft_flipped_to_active`: rejected (`1+` errors)
  - `empty_components_in_active`: rejected (`1`)
  - `best_k_of_n_with_best_k_null`: rejected (`1`)
  - `drop_lowest_without_group`: rejected (`1`)
  - `external_final_nonzero_internal_weight`: rejected (`1`)
  - `relative_days_offset_null`: rejected (`1`)
  - `uppercase_sha256_rejected`: rejected (`2`)
  - `bad_date_with_FormatChecker`: rejected (`2`)
  - `missing_scored_status`: rejected (`1`)
  - `missing_theory_subject_type`: rejected (`1`)
  - `unsafe_missing_graded_at_in_active`: rejected (`1`)
  - `unsafe_unknown_condonation_in_active`: rejected (`1`)
  - `invalid_non_numeric_grade`: rejected (`1`)
  - `active_example_only_true`: rejected (`1`)
  - `active_empty_grade_bands`: rejected (`1`)
- Typed override `$defs` tests (`ltpMetadata`, `subjectRuleOverride`, `offeringPolicyOverride`): **4 / 4 passed**
- Entity / ERD parity: **`26 / 26` exact match** (`missing: []`, `extra: []`); **20 MVP + 6 Deferred**, **0 actual MVP → Deferred FKs** (confirmed after moving prose note out of FK cell).

---

## 3. Safety Confirmation
Documentation and JSON configuration artifacts only. Zero backend/frontend code, SQLite databases, OULAD models/datasets, migrations, Excel files, synthetic student records, or commits were created/modified.
