# Final Engineering Academic Schema Approval Audit (v0.3.0-draft Freeze)

**Audit Date:** `2026-12-24`  
**Inspected Frozen Artifacts:**
1. [engineering_college_data_schema.md](engineering_college_data_schema.md) (`v0.3.0-draft`)
2. [engineering_institution_config.example.json](../config/engineering_institution_config.example.json) (`v0.3.0-draft`)
3. [engineering_institution_config.schema.json](../config/engineering_institution_config.schema.json) (JSON Schema Draft 2020-12)
4. [engineering_college_schema_revision_report.md](engineering_college_schema_revision_report.md) (`v0.2.0` → `v0.3.0-draft`)

---

## Overall Verdict: **`APPROVE`** *(Schema Design Frozen for Implementation Planning)*

Every **Critical (`F-1`–`F-4`)**, **High (`F-5`–`F-8`)**, **Medium (`M-1`–`M-5`)**, and **Low (`L-1`–`L-2`)** finding from the `v0.2.0-draft` audit has been **resolved and independently verified** in `v0.3.0-draft`.

> **Important Scope Qualification:** Approval applies strictly to the **generic multi-institution schema, JSON Schema, and data-governance design**. Actual pilot implementation still requires: (1) institutional sign-off on pilot-specific numeric regulation values (e.g., Vignan's actual mark splits, grade bands, attendance threshold), (2) building the companion Python validator enforcing `FormatChecker()` + the 16 cross-field invariants, (3) generating empty `.xlsx` templates from the frozen spec, and (4) collecting real anonymized institutional data before any model training or enabling `/api/engineering/*`.

---

## 1. Finding-by-Finding Resolution Matrix

| ID | Original Severity | Original Issue | Status in v0.3.0-draft | Verified Evidence |
| :--- | :---: | :--- | :---: | :--- |
| **F-1** | Critical | Broken MVP → Deferred FKs & ambiguous MVP count | **RESOLVED** | Exact `20` MVP (`#1–#20`) + `6` Deferred (`#21–#26`). `attendance_records` FK to `prediction_checkpoints` removed (uses `checkpoint_code` validated via config JSON). Zero MVP → Deferred FKs. |
| **F-2** | Critical | `assessment_records` overwrote original Day 30 score on retakes | **RESOLVED** | Added `attempt_seq >= 1`, `is_initial_attempt`, `recorded_at`, `UNIQUE (institution_id, subject_enrollment_id, component_id, attempt_seq)`, partial unique `WHERE is_initial_attempt = true`, and `CHECK (NOT is_initial_attempt OR (attempt_seq=1 AND is_retake=false))`. |
| **F-3** | Critical | `final_semester_outcomes` was 1:0..1 (lost reval/supplementary history) | **RESOLVED** | Upgraded to multi-revision PK `(institution_id, semester_outcome_id)`, `outcome_revision_seq`, `outcome_event_type`, `is_initial_declaration`, partial unique index, and single-row `CHECK`. |
| **F-4** | Critical | Missing `student_key`/`semester_id` cols on `subject_enrollments`, impossible SQL `CHECK` on overlap, weak `model_predictions_log` XOR, missing `final_subject_outcomes` first-sit guard | **RESOLVED** | Explicit `student_key` + `semester_id` + dual composite FKs enforcing `semester_id == course_offerings.semester_id`; PostgreSQL `EXCLUDE USING gist` / trigger / Python validator for deferred `student_academic_assignments` (no SQL `CHECK`); scope-matched XOR `CHECK` on `model_predictions_log`; partial unique + `CHECK` on `final_subject_outcomes`. |
| **F-5** | High | Delta-only Data Dictionary lost standalone completeness | **RESOLVED** | Section 6 defines every field of all 26 entities directly with types, nullability, constraints, roles, and descriptions. |
| **F-6** | High | 15+ invalid `active` configs accepted by Draft 2020-12 schema | **RESOLVED** | Tightened JSON Schema (`15/15` negative probes rejected live!), mandated `FormatChecker()`, and documented all **16 companion Python cross-field invariants** (Section 5). |
| **F-7** | High | `audit` pattern rejected `max_score: 0/null` in `active` mode | **RESOLVED** | Added `#/$defs/activeAuditPattern` allowing `max_score: null` and enforcing `0` internal/external weights; `active` fixture passes with `0` errors. |
| **F-8** | High | Unverified blank `graded_at` allowed in `active` mode; boolean `is_condoned_adjusted` lacked `"unknown"` | **RESOLVED** | `active` schema locks `missing_graded_at_policy: "exclude_from_cutoff_snapshot"` and `unknown_condonation_feature_policy: "exclude_from_snapshot"`; `attendance_records` uses enum `condonation_status` (`raw_pre_condonation`/`condoned_adjusted`/`unknown`). |
| **M-1** | Medium | Missing semester-level status events | **RESOLVED** | Added `semester_status_events` (`#12`, MVP) + `Semester_Status_Audit` sheet on both Excel templates. |
| **M-2** | Medium | Template 1 & 2 uniqueness / multi-checkpoint gaps | **RESOLVED** | Template 1 `Attendance_Snapshots` includes `condonation_status` in `UNIQUE`, `Assessment_Marks` includes `attempt_seq`, `Metadata` adds `export_mode`, `Student_Enrollments` clarifies cross-batch `previous_offering_code` lookup. Template 2 uses `UNIQUE(anonymous_student_id, semester_label, cutoff_checkpoint_code)`. |
| **M-3** | Medium | Untyped JSON override/metadata columns | **RESOLVED** | Added formal `$defs`: `ltpMetadata`, `subjectRuleOverride`, `offeringPolicyOverride` (`4/4` validation tests passed). |
| **M-4** | Medium | Relative-grading curve leakage risk | **RESOLVED** | Section 4 explicitly forbids end-term cohort curve parameters (`cohort_mean`, `cohort_std`, cut scores) from entering prediction features. |
| **M-5** | Medium | Uppercase SHA-256 accepted in checksum regex | **RESOLVED** | Enforced lowercase `^[a-f0-9]{64}$` (verified rejected uppercase `"A"*64` live). |
| **L-1** | Low | Unconstrained `non_numeric_grades` & missing de-ID metadata | **RESOLVED** | `non_numeric_grades` enum-constrained; `deidentification_version` and `ethics_approval_ref` added to `data_ingestion_batches`. |
| **L-2** | Low | Deferred `programme_departments` assumption | **DOCUMENTED** | Deferred (`#21`) cleanly with explicit single-dept pilot assumption and additive future migration path. |

---

## 2. Verified Structural Checks

- **Entity & ERD Parity:** `26 / 26` entities match identically (`20` MVP + `6` Deferred; `missing_in_erd: []`, `extra_in_erd: []`).
- **MVP Dependency Graph:** Acyclic across Layers 0–5; **`0` FKs from MVP tables to deferred tables**.
- **Retake & Supplementary History:** Preserved immutably across `assessment_records` (`attempt_seq`), `final_subject_outcomes` (`outcome_type`, `outcome_attempt_seq`), and `final_semester_outcomes` (`outcome_revision_seq`, `outcome_event_type`).
- **Four Temporal Leakage Timelines:** **4 / 4 PASS** (IA1 Day 65 makeup isolated from Day 35; late odd-sem publication + May supplementary isolated from Feb 10 / Mar 20; blank `graded_at` blocked in `active`; condoned/`unknown` attendance excluded from `active` features).
- **Subject vs. Semester Data Grains:** Completely separate tables, templates, and feature aggregation rules (zero same-semester outcome leakage).
- **Database Choice Trade-Offs:** SQLite (single-institution offline pilot) vs. PostgreSQL (multi-institution production, RLS, `EXCLUDE USING gist`) documented objectively without locking prematurely.

---

## 3. Exact 20 Definitive MVP Tables

1. `institutions` · 2. `academic_regulations` · 3. `programmes` · 4. `departments` · 5. `batches` · 6. `academic_years` · 7. `semesters` · 8. `student_records` · 9. `subjects` · 10. `course_offerings` · 11. `semester_enrollments` · 12. `semester_status_events` · 13. `subject_enrollments` · 14. `enrollment_status_events` · 15. `assessment_components` · 16. `attendance_records` · 17. `assessment_records` · 18. `final_subject_outcomes` · 19. `final_semester_outcomes` · 20. `data_ingestion_batches`.

**6 Deferred Tables (No Incoming MVP FKs):** `programme_departments` (`#21`), `student_academic_assignments` (`#22`), `prediction_checkpoints` (`#23`), `prediction_snapshots_subject` (`#24`), `prediction_snapshots_semester` (`#25`), `model_predictions_log` (`#26`).

---

## 4. Remaining Institutional Sign-Off Inputs (Non-Schema Blockers)

1. Pilot institution (Vignan) exact internal/external splits, best-of-`k` rules, pass minimums, grade bands, condonation band, and rounding mode.
2. Whether raw pre-condonation attendance counts are exportable historically.
3. Exact historical cohort span, de-identification ownership, and DPDP/ethics approval reference.
4. Separate feature profile decision for Semester-1 entrants (no prior SGPA/CGPA/backlogs).
5. Final database engine choice (SQLite pilot vs. PostgreSQL from day one).

---

## 5. Recommended Next Implementation Sequence

1. Build Python config validator (`FormatChecker()` + all 16 cross-field invariants) with unit tests.
2. Generate empty `v0.3` `.xlsx` templates programmatically from the frozen config schema and obtain pilot institution sign-off.
3. Finalize DB engine choice (SQLite pilot vs. PostgreSQL) and create isolated migrations for the 20 MVP tables (separate from `academic_risk.db`).
4. Implement Phase 3 ingestion, anonymization, and leakage-check pipeline (isolated from OULAD).
5. Collect real anonymized data → train, calibrate, temporally validate → only then flip `MODEL_NOT_VALIDATED`.

---

## 6. Safety Confirmation
**No backend or frontend application code, SQLite databases, OULAD models, datasets, migrations, Excel files, or synthetic student records were created or modified.** Nothing was committed or pushed.
