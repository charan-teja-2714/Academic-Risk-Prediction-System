# Generic Multi-Institution Academic Data Schema Design (v0.3.0-draft)

**Project:** Enhancing Student Academic Performance Through Explainable AI-Based Prediction and Learning Resource Recommendations  
**Document Type:** Self-Contained Architecture & Data Schema Specification (Documentation Only — Not Implemented)  
**Target Domain:** `engineering_college` (strictly isolated from `oulad_research` and `legacy_synthetic_demo`)  
**Schema Version:** `0.3.0-draft` (supersedes `0.2.0-draft`; resolves all Critical, High, and Medium audit findings from [engineering_college_schema_final_audit.md](engineering_college_schema_final_audit.md))  
**Companion Config Files:** [engineering_institution_config.example.json](../config/engineering_institution_config.example.json) · [engineering_institution_config.schema.json](../config/engineering_institution_config.schema.json)  
**Status:** Ready for architecture review & database implementation planning — engineering prediction endpoints remain disabled (`HTTP 503`, `MODEL_NOT_VALIDATED`)

> **Multi-Institution Neutrality Notice:** Vignan University is the first intended client, but **zero Vignan-specific, JNTU-specific, or fixed regulatory rules are hardcoded**. All grading scales, pass thresholds, assessment patterns, attendance policies, credit rules, and academic calendars are supplied via institution- and regulation-scoped configuration validated with `Draft202012Validator(..., format_checker=FormatChecker())`. No ML models, DB migrations, Excel templates, or synthetic student records are created by this document.

---

## 1. Architecture Overview & v0.3.0 Design Decisions

1. **Strict multi-tenant isolation:** Every entity (except root `institutions`) carries `institution_id NOT NULL`, and every cross-table FK includes `institution_id`.
2. **Definitive 20-table MVP with zero dangling dependencies (`F-1` resolved):** All **20 MVP tables** depend exclusively on other MVP tables (`0` FKs to deferred Phase 4 tables). `attendance_records` no longer references `prediction_checkpoints`; it stores `as_of_timestamp` + optional string `checkpoint_code` validated against regulation `config_json`.
3. **Immutable assessment attempts (`F-2` resolved):** `assessment_records` uses `attempt_seq >= 1` + `is_initial_attempt` + `UNIQUE (institution_id, subject_enrollment_id, component_id, attempt_seq)` + partial unique index `WHERE is_initial_attempt = true`. Post-cutoff retakes/makeups append new rows instead of overwriting Day 30 scores/absences.
4. **Immutable multi-revision outcomes (`F-3` resolved):** Both `final_subject_outcomes` and `final_semester_outcomes` support multi-row immutable revisions (`initial_regular` / `initial_declaration`, `revaluation`, `supplementary` / `post_supplementary`, `improvement` / `correction`), preserving original declarations permanently.
5. **Enforceable composite FKs & constraints (`F-4` resolved):** `subject_enrollments` explicitly holds `student_key` and `semester_id` with **two** composite FKs enforcing `subject_enrollments.semester_id == course_offerings.semester_id`; `assessment_records` enforces `(institution_id, offering_id, ...)` composite FKs on both parents; `model_predictions_log` enforces scope-matched XOR `CHECK`; `final_subject_outcomes` & `final_semester_outcomes` enforce partial unique + single-row `CHECK` constraints. Cross-row non-overlap on deferred `student_academic_assignments` uses PostgreSQL `EXCLUDE USING gist` or trigger/Python validation — **never** SQL `CHECK`.
6. **Self-contained Data Dictionary (`F-5` resolved):** Section 6 defines **every field of all 26 entities** directly with no reliance on prior document revisions.
7. **Hardened Leakage & Provenance (`F-6`–`F-8`, `M-1`–`M-5`, `L-1`–`L-2` resolved):**
   - `active` JSON Schema requires `missing_graded_at_policy == "exclude_from_cutoff_snapshot"` and `unknown_condonation_feature_policy == "exclude_from_snapshot"`.
   - `attendance_records.condonation_status` uses explicit enum `raw_pre_condonation | condoned_adjusted | unknown`.
   - `semester_status_events` models semester-wide leave/withdrawal/detention separately from subject drops (`M-1`).
   - `ltp_metadata_json`, `rule_override_json`, and `*_override_json` use formal typed `$defs` schemas (`M-3`).
   - Relative-grading curve statistics are explicitly prohibited as prediction features (`M-4`).
   - `config_checksum_sha256` enforces lowercase `^[a-f0-9]{64}$` (`M-5`).
   - `data_ingestion_batches` includes `deidentification_version` and `ethics_approval_ref` (`L-1`).

### MVP Simplification Decision: Deferring `student_academic_assignments`
- **Decision:** **Defer `student_academic_assignments` (`#22`)** from the initial single-cohort pilot.
- **Why safe:** `semester_enrollments` (`#11`) already snapshots `(programme_id, department_id, batch_id, regulation_id)` for every student-semester pair — preserving branch changes, programme transfers, readmissions, and regulation switches across terms with zero SCD-2 trigger complexity.
- **Future reintroduction:** Adding `student_academic_assignments` in Phase 4+ is strictly additive (backfilled directly from ordered `semester_enrollments` snapshots), and **no MVP FK or migration blocks its addition**. Full design is preserved in Section 3.

---

## 2. Entity Relationship Diagram (26 Entities: 20 MVP + 6 Deferred)

```mermaid
erDiagram
    INSTITUTIONS ||--o{ ACADEMIC_REGULATIONS : defines
    INSTITUTIONS ||--o{ PROGRAMMES : offers
    INSTITUTIONS ||--o{ DEPARTMENTS : operates
    INSTITUTIONS ||--o{ ACADEMIC_YEARS : tracks
    INSTITUTIONS ||--o{ STUDENT_RECORDS : pseudonymizes
    INSTITUTIONS ||--o{ DATA_INGESTION_BATCHES : logs

    PROGRAMMES ||--o{ BATCHES : admits
    ACADEMIC_REGULATIONS ||--o{ BATCHES : governs
    ACADEMIC_REGULATIONS ||--o{ SUBJECTS : scopes
    ACADEMIC_YEARS ||--o{ SEMESTERS : contains

    SUBJECTS ||--o{ COURSE_OFFERINGS : instantiated_as
    SEMESTERS ||--o{ COURSE_OFFERINGS : schedules
    DEPARTMENTS ||--o{ COURSE_OFFERINGS : owns
    BATCHES ||--o{ COURSE_OFFERINGS : targets

    STUDENT_RECORDS ||--o{ SEMESTER_ENROLLMENTS : registers
    SEMESTERS ||--o{ SEMESTER_ENROLLMENTS : spans
    PROGRAMMES ||--o{ SEMESTER_ENROLLMENTS : snapshots
    DEPARTMENTS ||--o{ SEMESTER_ENROLLMENTS : snapshots
    BATCHES ||--o{ SEMESTER_ENROLLMENTS : snapshots
    ACADEMIC_REGULATIONS ||--o{ SEMESTER_ENROLLMENTS : snapshots

    SEMESTER_ENROLLMENTS ||--o{ SEMESTER_STATUS_EVENTS : transitions_term
    SEMESTER_ENROLLMENTS ||--o{ SUBJECT_ENROLLMENTS : contains
    COURSE_OFFERINGS ||--o{ SUBJECT_ENROLLMENTS : enrolls_in_same_term
    ACADEMIC_REGULATIONS ||--o{ SUBJECT_ENROLLMENTS : applies_rules
    SUBJECT_ENROLLMENTS ||--o{ SUBJECT_ENROLLMENTS : repeats_from

    SUBJECT_ENROLLMENTS ||--o{ ENROLLMENT_STATUS_EVENTS : transitions_subject
    COURSE_OFFERINGS ||--o{ ASSESSMENT_COMPONENTS : defines
    SUBJECT_ENROLLMENTS ||--o{ ATTENDANCE_RECORDS : tracks_immutable
    SUBJECT_ENROLLMENTS ||--o{ ASSESSMENT_RECORDS : attempts_immutable
    ASSESSMENT_COMPONENTS ||--o{ ASSESSMENT_RECORDS : belongs_to_offering

    SUBJECT_ENROLLMENTS ||--o{ FINAL_SUBJECT_OUTCOMES : yields_attempts
    SEMESTER_ENROLLMENTS ||--o{ FINAL_SEMESTER_OUTCOMES : yields_revisions

    DATA_INGESTION_BATCHES ||--o{ COURSE_OFFERINGS : traces
    DATA_INGESTION_BATCHES ||--o{ SEMESTER_ENROLLMENTS : traces
    DATA_INGESTION_BATCHES ||--o{ SEMESTER_STATUS_EVENTS : traces
    DATA_INGESTION_BATCHES ||--o{ SUBJECT_ENROLLMENTS : traces
    DATA_INGESTION_BATCHES ||--o{ ENROLLMENT_STATUS_EVENTS : traces
    DATA_INGESTION_BATCHES ||--o{ ATTENDANCE_RECORDS : traces
    DATA_INGESTION_BATCHES ||--o{ ASSESSMENT_RECORDS : traces
    DATA_INGESTION_BATCHES ||--o{ FINAL_SUBJECT_OUTCOMES : traces
    DATA_INGESTION_BATCHES ||--o{ FINAL_SEMESTER_OUTCOMES : traces

    PROGRAMMES ||--o{ PROGRAMME_DEPARTMENTS : deferred_maps
    DEPARTMENTS ||--o{ PROGRAMME_DEPARTMENTS : deferred_hosts

    STUDENT_RECORDS ||--o{ STUDENT_ACADEMIC_ASSIGNMENTS : deferred_scd2
    PROGRAMMES ||--o{ STUDENT_ACADEMIC_ASSIGNMENTS : deferred_assigns
    DEPARTMENTS ||--o{ STUDENT_ACADEMIC_ASSIGNMENTS : deferred_assigns
    BATCHES ||--o{ STUDENT_ACADEMIC_ASSIGNMENTS : deferred_assigns
    ACADEMIC_REGULATIONS ||--o{ STUDENT_ACADEMIC_ASSIGNMENTS : deferred_assigns
    SEMESTERS ||--o{ STUDENT_ACADEMIC_ASSIGNMENTS : deferred_effective_bounds

    ACADEMIC_REGULATIONS ||--o{ PREDICTION_CHECKPOINTS : deferred_configures
    SUBJECT_ENROLLMENTS ||--o{ PREDICTION_SNAPSHOTS_SUBJECT : deferred_snapshots
    SEMESTER_ENROLLMENTS ||--o{ PREDICTION_SNAPSHOTS_SEMESTER : deferred_snapshots
    PREDICTION_CHECKPOINTS ||--o{ PREDICTION_SNAPSHOTS_SUBJECT : deferred_cuts
    PREDICTION_CHECKPOINTS ||--o{ PREDICTION_SNAPSHOTS_SEMESTER : deferred_cuts
    PREDICTION_SNAPSHOTS_SUBJECT ||--o{ MODEL_PREDICTIONS_LOG : deferred_logs_subject
    PREDICTION_SNAPSHOTS_SEMESTER ||--o{ MODEL_PREDICTIONS_LOG : deferred_logs_semester
```

---

## 3. Logical Database Schema (20 Definitive MVP + 6 Deferred = 26 Entities)

### A. Definitive MVP Tables (`20` Tables — Zero FKs to Any Deferred Table!)

| # | Entity | Primary Key | Composite Foreign Keys (All Include `institution_id`) | Unique Keys, Single-Row `CHECK`s & Indexes |
| :-: | :--- | :--- | :--- | :--- |
| 1 | `institutions` | `institution_id` | — | UNIQUE `(institution_code)`; `data_retention_days > 0` |
| 2 | `academic_regulations` | `(institution_id, regulation_id)` | → `institutions` | UNIQUE `(institution_id, regulation_code, version)`; `config_mode IN ('draft','active')`; lowercase SHA-256 checksum |
| 3 | `programmes` | `(institution_id, programme_id)` | → `institutions` | UNIQUE `(institution_id, programme_code)`; `nominal_semesters >= 1` |
| 4 | `departments` | `(institution_id, department_id)` | → `institutions` | UNIQUE `(institution_id, department_code)` |
| 5 | `batches` | `(institution_id, batch_id)` | → `programmes`, `academic_regulations` | UNIQUE `(institution_id, batch_code)`; `expected_graduation_year >= admission_year` |
| 6 | `academic_years` | `(institution_id, academic_year_id)` | → `institutions` | UNIQUE `(institution_id, year_label)`; `start_date < end_date` |
| 7 | `semesters` | `(institution_id, semester_id)` | → `academic_years` | UNIQUE `(institution_id, academic_year_id, term_number_in_year)`; `start_date < end_date` |
| 8 | `student_records` | `(institution_id, student_key)` | → `institutions` | UNIQUE `(institution_id, anonymous_student_id)`; `starting_semester_index >= 1`; zero PII |
| 9 | `subjects` | `(institution_id, subject_id)` | → `academic_regulations`, optional `departments` | UNIQUE `(institution_id, regulation_id, subject_code)`; `credits >= 0` |
| 10 | `course_offerings` | `(institution_id, offering_id)` | → `subjects`, `semesters`, `departments`, optional `batches`, `data_ingestion_batches` | **UNIQUE `(institution_id, semester_id, offering_id)`** (enforces offering-semester FK!) |
| 11 | `semester_enrollments` | `(institution_id, semester_enrollment_id)` | → `student_records`, `semesters`, `programmes`, `departments`, `batches`, `academic_regulations`, `data_ingestion_batches` | **UNIQUE `(institution_id, student_key, semester_id)`** (enforces subject-to-semester FK!); snapshots dept/prog/batch/reg |
| 12 | `semester_status_events` | `(institution_id, semester_event_id)` | → `semester_enrollments`, `data_ingestion_batches` | Append-only term-wide status history (`enrolled`/`active`/`leave_of_absence`/`medical_break`/`withdrawn`/`detained`/`completed`) |
| 13 | `subject_enrollments` | `(institution_id, subject_enrollment_id)` | **Explicit cols `student_key`, `semester_id`, `offering_id`:** `(institution_id, student_key, semester_id)` → `semester_enrollments`; `(institution_id, semester_id, offering_id)` → `course_offerings`; `applicable_regulation_id` → `academic_regulations`; nullable `previous_enrollment_id` → `subject_enrollments`; → `data_ingestion_batches` | UNIQUE `(institution_id, student_key, offering_id)`; **UNIQUE `(institution_id, offering_id, subject_enrollment_id)`**; `attempt_number >= 1` |
| 14 | `enrollment_status_events` | `(institution_id, event_id)` | → `subject_enrollments`, `data_ingestion_batches` | Append-only subject status history (`enrolled`/`active`/`approved_drop`/`academic_withdrawal`/`detained`/`completed`) |
| 15 | `assessment_components` | `(institution_id, component_id)` | → `course_offerings` | UNIQUE `(institution_id, offering_id, component_code)`; **UNIQUE `(institution_id, offering_id, component_id)`**; `max_score >= 0` |
| 16 | `attendance_records` | `(institution_id, attendance_record_id)` | → `subject_enrollments`, `data_ingestion_batches` | **Immutable append-only** *(no FK to deferred checkpoints; uses `checkpoint_code` validated via config JSON)*: UNIQUE `(institution_id, subject_enrollment_id, attendance_scope, as_of_timestamp, condonation_status)`; `condonation_status IN ('raw_pre_condonation','condoned_adjusted','unknown')`; `CHECK (classes_conducted IS NULL OR classes_attended IS NULL OR classes_attended <= classes_conducted)` |
| 17 | `assessment_records` | `(institution_id, assessment_record_id)` | **Offering-scoped:** `(institution_id, offering_id, subject_enrollment_id)` → `subject_enrollments`; `(institution_id, offering_id, component_id)` → `assessment_components`; → `data_ingestion_batches` | **Immutable multi-attempt:** UNIQUE `(institution_id, subject_enrollment_id, component_id, attempt_seq)`; **partial UNIQUE index** `(institution_id, subject_enrollment_id, component_id) WHERE is_initial_attempt = true`; `CHECK (attempt_seq >= 1)`; `CHECK (NOT is_initial_attempt OR (attempt_seq = 1 AND is_retake = false))`; `CHECK (attempt_status = 'scored' OR raw_score IS NULL)` |
| 18 | `final_subject_outcomes` | `(institution_id, outcome_id)` | → `subject_enrollments`, `data_ingestion_batches` | **Multi-row target-only:** UNIQUE `(institution_id, subject_enrollment_id, outcome_type, outcome_attempt_seq)`; **partial UNIQUE index** `(institution_id, subject_enrollment_id) WHERE is_primary_first_sit = true`; `CHECK (NOT is_primary_first_sit OR outcome_type = 'initial_regular')`; `CHECK (outcome_attempt_seq >= 1)` |
| 19 | `final_semester_outcomes` | `(institution_id, semester_outcome_id)` | → `semester_enrollments`, `data_ingestion_batches` | **Multi-revision target-only:** UNIQUE `(institution_id, semester_enrollment_id, outcome_revision_seq)`; **partial UNIQUE index** `(institution_id, semester_enrollment_id) WHERE is_initial_declaration = true`; `CHECK (NOT is_initial_declaration OR (outcome_revision_seq = 1 AND outcome_event_type = 'initial_declaration'))` |
| 20 | `data_ingestion_batches` | `(institution_id, ingestion_batch_id)` | → `institutions` | `file_sha256` lowercase 64-hex; `deidentification_version`; `ethics_approval_ref`; `retention_expires_at` |

### B. Deferred Entities (`6` Tables — Zero Incoming FKs from Any MVP Table)

| # | Entity | Target Phase | Primary Key | Foreign Keys (All Include `institution_id`) | Key Design Notes |
| :-: | :--- | :---: | :--- | :--- | :--- |
| 21 | `programme_departments` | Multi-dept (`L-2`) | `(institution_id, programme_id, department_id)` | → `programmes`, `departments` | Add only if a programme spans multiple departments |
| 22 | `student_academic_assignments` | Phase 4 / Multi-year | `(institution_id, assignment_id)` | → `student_records`, `programmes`, `departments`, `batches`, `academic_regulations`, `effective_from_semester_id` / nullable `effective_to_semester_id` → `semesters` | Stores monotonic `effective_from_seq` / nullable `effective_to_seq` integer term sequence. **Non-overlap enforced by PostgreSQL `EXCLUDE USING gist (institution_id WITH =, student_key WITH =, int4range(effective_from_seq, effective_to_seq, '[]') WITH &&)` — or SQLite trigger / Python validator (NOT SQL `CHECK`!).** |
| 23 | `prediction_checkpoints` | Phase 4 | `(institution_id, checkpoint_id)` | → `academic_regulations` | Mirrors `config_json.prediction_checkpoints`; UNIQUE `(institution_id, regulation_id, checkpoint_code)` |
| 24 | `prediction_snapshots_subject` | Phase 4 (Parquet in Ph. 3) | `(institution_id, subject_snapshot_id)` | → `subject_enrollments`, `prediction_checkpoints` | Zero outcome columns; UNIQUE `(institution_id, subject_enrollment_id, checkpoint_id)` |
| 25 | `prediction_snapshots_semester` | Phase 4 (Parquet in Ph. 3) | `(institution_id, semester_snapshot_id)` | → `semester_enrollments`, `prediction_checkpoints` | Zero outcome columns; UNIQUE `(institution_id, semester_enrollment_id, checkpoint_id)` |
| 26 | `model_predictions_log` | Phase 4 | `(institution_id, prediction_id)` | Nullable typed FKs: `subject_snapshot_id` → `#24`, `semester_snapshot_id` → `#25` | **Scope-matched XOR `CHECK`:** `CHECK ((scope = 'subject' AND subject_snapshot_id IS NOT NULL AND semester_snapshot_id IS NULL) OR (scope = 'semester' AND semester_snapshot_id IS NOT NULL AND subject_snapshot_id IS NULL))` |

### MVP Dependency Graph (Acyclic, Zero Deferred References)

```text
Layer 0 (Root):        institutions
Layer 1 (Org/Time):    academic_regulations, programmes, departments, academic_years,
                       student_records, data_ingestion_batches
Layer 2 (Cohorts):     batches (→ prog, reg), semesters (→ acad_year), subjects (→ reg, dept?)
Layer 3 (Offerings):   course_offerings (→ subj, sem, dept, batch?, batch_log)
                       semester_enrollments (→ stu, sem, prog, dept, batch, reg, batch_log)
Layer 4 (Sub-Enr):     semester_status_events (→ sem_enr, batch_log)
                       subject_enrollments (→ sem_enr[stu,sem], offering[sem,off], reg, prev_self?, batch_log)
                       assessment_components (→ offering)
Layer 5 (Events):      enrollment_status_events (→ sub_enr, batch_log)
                       attendance_records (→ sub_enr, batch_log)
                       assessment_records (→ sub_enr[off], comp[off], batch_log)
                       final_subject_outcomes (→ sub_enr, batch_log)
                       final_semester_outcomes (→ sem_enr, batch_log)
```

---

## 4. Subject-Level vs. Semester-Level Grains & Feature Rules

- **Subject-level grain:** One student × one `course_offering` × one `cutoff_timestamp` (joined offline to `final_subject_outcomes` where `is_primary_first_sit = true` by default).
- **Semester-level grain:** One student × one `semester` × one `cutoff_timestamp` (joined offline to `final_semester_outcomes` where `is_initial_declaration = true` by default).
- **Zero grain mixing:** Semester-level features aggregate **only** cutoff-scoped in-progress subject snapshots (`<= cutoff_timestamp`) plus **prior** semester outcomes with `outcome_recorded_at <= cutoff_timestamp`. Same-semester `final_subject_outcomes` are **strictly prohibited** in semester features.
- **Relative-grading curve guard (`M-4`):** When `grading_system.grading_method` is `relative_cohort` or `hybrid`, cohort curve parameters (`cohort_mean`, `cohort_std`, grade-boundary cut scores computed from end-term marks) must **never** enter prediction feature snapshots; only official published grades may serve as offline targets.

---

## 5. Institution Configuration & Database Implementation Readiness

### Configuration Validation (`Draft 2020-12` + `FormatChecker()` + 16 Python Cross-Field Invariants)
Validators **must** be instantiated with `Draft202012Validator(schema, format_checker=FormatChecker())` so `format: "date"` and `format: "date-time"` are enforced.

**Typed Override `$defs` Schemas (`M-3`):** Included directly in [engineering_institution_config.schema.json](../config/engineering_institution_config.schema.json):
- `#/$defs/ltpMetadata` → validates `subjects.ltp_metadata_json`
- `#/$defs/subjectRuleOverride` → validates `subjects.rule_override_json`
- `#/$defs/offeringPolicyOverride` → validates `course_offerings.attendance_policy_override_json` and `pass_policy_override_json`

**All 16 Companion Python Cross-Field Invariants:**
1. `internal_weight_pct + external_weight_pct == 100` for non-audit credit-bearing patterns (`0 + 0` for `audit`).
2. `sum(weight_within_internal_pct)` across `is_external_final == false` components == `100 ± 0.01` (`0` for `audit`).
3. `sum(weight_within_total_pct)` across all components == `100 ± 0.01` (`0` for `audit`).
4. `is_external_final == true` ⇒ `weight_within_internal_pct == 0` *(also enforced by JSON Schema)*.
5. `grade_bands`: `min_pct <= max_pct`, sorted non-overlapping contiguous `[0, 100]`, unique `grade_label`, every `grade_point <= scale_max`.
6. `condonation_band_min_pct <= minimum_pct_for_eligibility <= 100` (when non-null).
7. `min_credits_per_term <= max_credits_per_term` and `max_subject_credits <= max_credits_per_term`.
8. `effective_to_admission_year >= effective_from_admission_year` (when non-null).
9. `aggregation_rule == "best_k_of_n"` ⇒ `best_of_group` non-null and `1 <= best_k <= count(components in group)`.
10. `aggregation_rule == "drop_lowest"` ⇒ `best_of_group` non-null and `count(components in group) >= 2`.
11. `len(term_labels) == terms_per_academic_year`.
12. `prediction_checkpoints`: unique `checkpoint_code`, strictly ascending `sequence_order` per `scope`, `offset_value >= 1` when `timing_mode != "calendar_milestone"` *(last clause also enforced by JSON Schema)*.
13. `credit_structure.subject_types`: unique `code` values and every active pattern represented.
14. `missing_value_policy` required status enums present *(also enforced by JSON Schema in `active` mode)*.
15. `config_checksum_sha256` equals lowercase SHA-256 of canonical JSON (excluding the checksum field itself).
16. Deferred `student_academic_assignments` non-overlapping term ranges (PostgreSQL `EXCLUDE USING gist`, SQLite trigger, or Python validator — never SQL `CHECK`).

### Proposed Initial Database Choice & Trade-Offs (Not Final Until Architecture Review)

| Criterion | **SQLite** (Single-Institution Prototype) | **PostgreSQL** (Multi-Institution Production) |
| :--- | :--- | :--- |
| **Setup & Ops** | Zero external server; single isolated `engineering_college.db` file matching local dev | Requires managed DB service, migrations, backups, connection pooling |
| **Tenant Isolation** | Application-enforced + composite FKs (`PRAGMA foreign_keys = ON`) | Native **Row-Level Security (RLS)** on `institution_id` + composite FKs |
| **Partial Unique Indexes** | Supported (SQLite 3.8+) | Full native support |
| **Temporal Non-Overlap** | Requires triggers or Python validator (no `EXCLUDE USING gist`) | Native `EXCLUDE USING gist` with `int4range` |
| **Concurrency / Multi-User** | Single writer; unsuitable for concurrent multi-faculty uploads | High concurrent writes & transactional safety |
| **Recommendation** | **Candidate for Phase 3 single-institution offline pilot** | **Recommended for any multi-institution or multi-user live deployment** |

---

## 6. Complete Self-Contained Data Dictionary (All 26 Entities)

Roles: `PK`/`FK`/`ID` (never feature) · `Meta` · `Feature` · `Target` · `LeakGuard` (temporal/audit gate only) · `Derived`

### 6.1 `institutions` (#1, MVP)
| Field | Type | Null | Constraints / Rules | Role | Description & Source |
| :--- | :--- | :---: | :--- | :--- | :--- |
| `institution_id` | `VARCHAR(36)` | NO | PK | ID/Tenant | Immutable internal tenant UUID (Platform onboarding) |
| `institution_code` | `VARCHAR(32)` | NO | UNIQUE; `^[A-Z0-9_-]{2,32}$` | ID | Short human-readable tenant code (Admin) |
| `display_name` | `VARCHAR(160)` | NO | Len `2..160` | Meta | Official institution display name (Admin) |
| `country_code` | `CHAR(2)` | NO | `^[A-Z]{2}$` | Meta | ISO-3166 alpha-2 code (Admin) |
| `timezone` | `VARCHAR(64)` | NO | Valid IANA TZ | Meta | Timezone for cutoff conversion (Admin) |
| `status` | `VARCHAR(24)` | NO | `active`/`suspended`/`archived` | Meta | Tenant lifecycle status (Platform) |
| `data_retention_days` | `INTEGER` | NO | `>= 1` | Meta | Retention period in days (Institution policy) |
| `created_at` | `TIMESTAMPTZ` | NO | UTC ISO-8601 | Audit | Record creation timestamp (System) |

### 6.2 `academic_regulations` (#2, MVP)
| Field | Type | Null | Constraints / Rules | Role | Description & Source |
| :--- | :--- | :---: | :--- | :--- | :--- |
| `institution_id` | `VARCHAR(36)` | NO | PK, FK → `institutions` | ID/Tenant | Tenant scope |
| `regulation_id` | `VARCHAR(36)` | NO | PK | ID | Regulation surrogate UUID |
| `regulation_code` | `VARCHAR(32)` | NO | `^[A-Z0-9_-]{2,32}$`; UNIQUE w/ `version` | Meta/Group | Regulation code (Academic office) |
| `version` | `VARCHAR(24)` | NO | UNIQUE w/ `regulation_code` | Meta | Regulation version string (Academic office) |
| `effective_from_admission_year` | `INTEGER` | YES (draft) / NO (active) | `1990..2100` | Meta | First admission year governed |
| `effective_to_admission_year` | `INTEGER` | YES | `>= effective_from_admission_year` | Meta | Last admission year governed (optional) |
| `effective_from_date` | `DATE` | YES (draft) / NO (active) | ISO date | Audit | Calendar start date of regulation |
| `config_mode` | `VARCHAR(12)` | NO | `draft`/`active` | Meta | JSON Schema validation mode |
| `config_json` | `JSONB`/`TEXT` | NO | Passes Draft 2020-12 + 16 invariants | Meta | Full regulation rules |
| `config_checksum_sha256` | `CHAR(64)` | YES (draft) / NO (active) | `^[a-f0-9]{64}$` (lowercase) | Audit | Canonical SHA-256 of `config_json` |
| `approved_by_role` | `VARCHAR(64)` | YES (draft) / NO (active) | Non-empty | Audit | Approving authority role |
| `approved_at` | `TIMESTAMPTZ` | YES (draft) / NO (active) | UTC ISO-8601 | Audit | Approval timestamp |
| `is_active` | `BOOLEAN` | NO | Default `true` | Meta | Active flag |

### 6.3 `programmes` (#3, MVP) & 6.4 `departments` (#4, MVP)
| Entity | Field | Type | Null | Constraints / Rules | Role | Description |
| :--- | :--- | :--- | :---: | :--- | :--- | :--- |
| `programmes` | `institution_id`, `programme_id` | `VARCHAR(36)` | NO | PK, FK → `institutions` | ID | Tenant + programme UUID |
| `programmes` | `programme_code` | `VARCHAR(24)` | NO | UNIQUE per tenant; `^[A-Z0-9_-]{2,24}$` | Cat/Meta | Short code |
| `programmes` | `programme_name` | `VARCHAR(160)` | NO | Non-empty | Meta | Full name |
| `programmes` | `degree_level` | `VARCHAR(32)` | NO | Configurable (`ug`/`pg`/`diploma`/`phd`/`other`) | Cat/Meta | Degree level |
| `programmes` | `nominal_semesters` | `INTEGER` | NO | `>= 1` | Meta | Expected total terms |
| `programmes` | `is_active` | `BOOLEAN` | NO | Default `true` | Meta | Active flag |
| `departments` | `institution_id`, `department_id` | `VARCHAR(36)` | NO | PK, FK → `institutions` | ID | Tenant + department UUID |
| `departments` | `department_code` | `VARCHAR(24)` | NO | UNIQUE per tenant; `^[A-Z0-9_-]{2,24}$` | Cat/Meta | Short code |
| `departments` | `department_name` | `VARCHAR(160)` | NO | Non-empty | Meta | Full name |
| `departments` | `faculty_group` | `VARCHAR(80)` | YES | Optional | Meta | Higher-level school/faculty |
| `departments` | `is_active` | `BOOLEAN` | NO | Default `true` | Meta | Active flag |

### 6.5 `batches` (#5, MVP), `academic_years` (#6, MVP) & `semesters` (#7, MVP)
| Entity | Field | Type | Null | Constraints / Rules | Role | Description |
| :--- | :--- | :--- | :---: | :--- | :--- | :--- |
| `batches` | `institution_id`, `batch_id` | `VARCHAR(36)` | NO | PK | ID | Tenant + batch UUID |
| `batches` | `programme_id`, `regulation_id` | `VARCHAR(36)` | NO | Composite FK → `programmes`, `academic_regulations` | ID/Meta | Cohort programme & regulation |
| `batches` | `batch_code` | `VARCHAR(32)` | NO | UNIQUE per tenant | Meta | Cohort code |
| `batches` | `admission_year`, `expected_graduation_year` | `INTEGER` | NO | `1990..2100`; `grad >= adm` | Split/Meta | Intake & expected exit years |
| `batches` | `lateral_entry_supported` | `BOOLEAN` | NO | Default `false` | Meta | Supports mid-programme entry |
| `academic_years` | `institution_id`, `academic_year_id` | `VARCHAR(36)` | NO | PK | ID | Tenant + year UUID |
| `academic_years` | `year_label` | `VARCHAR(24)` | NO | UNIQUE per tenant | Split/Meta | Academic year label |
| `academic_years` | `start_date`, `end_date` | `DATE` | NO | `start_date < end_date` | LeakGuard | Term-year boundaries |
| `academic_years` | `is_current` | `BOOLEAN` | NO | Default `false` | Meta | Active academic year flag |
| `semesters` | `institution_id`, `semester_id` | `VARCHAR(36)` | NO | PK | ID | Tenant + term UUID |
| `semesters` | `academic_year_id` | `VARCHAR(36)` | NO | Composite FK → `academic_years` | ID/Split | Parent academic year |
| `semesters` | `term_number_in_year` | `INTEGER` | NO | `1..4`; UNIQUE w/ `academic_year_id` | Meta | Position in academic year |
| `semesters` | `term_type` | `VARCHAR(24)` | NO | `odd`/`even`/`summer`/`trimester`/`quarter`/`annual` | Cat/Feature | Term category |
| `semesters` | `program_semester_index` | `INTEGER` | YES | `>= 1` | Meta | Optional fixed curriculum index |
| `semesters` | `start_date`, `instruction_end_date`, `exam_start_date`, `end_date` | `DATE` | NO (start/end), YES (mid) | Chronological order | LeakGuard | Calendar bounds |

### 6.6 `student_records` (#8, MVP), `subjects` (#9, MVP) & `course_offerings` (#10, MVP)
| Entity | Field | Type | Null | Constraints / Rules | Role | Description |
| :--- | :--- | :--- | :---: | :--- | :--- | :--- |
| `student_records` | `institution_id`, `student_key` | `VARCHAR(36)` | NO | PK | ID | Internal surrogate student key |
| `student_records` | `anonymous_student_id` | `VARCHAR(64)` | NO | UNIQUE per tenant; `^[A-Za-z0-9_-]{4,64}$` | ID/Group | Pseudonymized token (zero PII) |
| `student_records` | `entry_type` | `VARCHAR(24)` | NO | `regular`/`lateral`/`transfer` | Cat/Feature | Admission mode |
| `student_records` | `starting_semester_index` | `INTEGER` | NO | `>= 1` (default `1`) | Feature | First term index (e.g., lateral entry) |
| `student_records` | `admission_cohort_year` | `INTEGER` | NO | `1990..2100` | Split/Meta | Original intake year |
| `student_records` | `pseudonym_version` | `VARCHAR(16)` | NO | Non-empty | Audit | De-ID salt/mapping version |
| `student_records` | `is_active` | `BOOLEAN` | NO | Default `true` | Meta | Active record flag |
| `student_records` | `created_at` | `TIMESTAMPTZ` | NO | UTC ISO-8601 | Audit | Creation timestamp |
| `subjects` | `institution_id`, `subject_id` | `VARCHAR(36)` | NO | PK | ID | Subject catalog UUID |
| `subjects` | `regulation_id` | `VARCHAR(36)` | NO | Composite FK → `academic_regulations` | ID/Meta | Curriculum regulation |
| `subjects` | `department_id` | `VARCHAR(36)` | YES | Composite FK → `departments` | Meta | Owning department |
| `subjects` | `subject_code` | `VARCHAR(32)` | NO | UNIQUE w/ `(tenant, regulation_id)` | Cat/Meta | Catalog code |
| `subjects` | `subject_name` | `VARCHAR(200)` | NO | Non-empty | Meta | Display title |
| `subjects` | `curriculum_bucket` | `VARCHAR(32)` | NO | `core`/`professional_elective`/`open_elective`/`minor`/`honors`/`mandatory_non_credit` | Cat/Feature | Curriculum role |
| `subjects` | `credits` | `DECIMAL(4,2)` | NO | `>= 0` | Feature | Credit weight |
| `subjects` | `subject_type` | `VARCHAR(24)` | NO | `theory`/`laboratory`/`hybrid`/`project`/`seminar`/`audit`/`elective` | Cat/Feature | Assessment pattern selector |
| `subjects` | `is_credit_bearing` | `BOOLEAN` | NO | Default `true` | Feature | Counts toward SGPA/CGPA |
| `subjects` | `blocks_promotion_if_failed` | `BOOLEAN` | NO | Default `true` | Feature/Rule | Handles zero-credit mandatory pass |
| `subjects` | `has_external_exam` | `BOOLEAN` | NO | Default `true` | Feature | External/end-term exam present |
| `subjects` | `ltp_metadata_json` | `JSONB`/`TEXT` | YES | Validated by `#/$defs/ltpMetadata` | Meta | Optional L-T-P hours |
| `subjects` | `rule_override_json` | `JSONB`/`TEXT` | YES | Validated by `#/$defs/subjectRuleOverride` | Meta | Typed subject pass/weight override |
| `course_offerings` | `institution_id`, `offering_id` | `VARCHAR(36)` | NO | PK; UNIQUE `(tenant, semester_id, offering_id)` | ID | Specific subject-term-section delivery |
| `course_offerings` | `subject_id`, `semester_id`, `department_id`, `batch_id`, `ingestion_batch_id` | `VARCHAR(36)` | NO (`batch_id` YES) | Composite FKs | ID/Meta | Links to catalog, term, owner, cohort |
| `course_offerings` | `section_code` | `VARCHAR(16)` | YES | `^[A-Za-z0-9_-]{1,16}$` | Meta | Optional section |
| `course_offerings` | `offering_start_date`, `offering_end_date` | `DATE` | NO | `start <= end` | LeakGuard | Offering calendar span |
| `course_offerings` | `internal_weight_pct_override`, `external_weight_pct_override` | `DECIMAL(5,2)` | YES | `0..100` | Meta | Optional weight override |
| `course_offerings` | `internal_max_override`, `external_max_override` | `DECIMAL(6,2)` | YES | `>= 0` | Meta | Optional max mark override |
| `course_offerings` | `attendance_policy_override_json`, `pass_policy_override_json` | `JSONB`/`TEXT` | YES | Validated by `#/$defs/offeringPolicyOverride` | Meta | Typed offering overrides |

### 6.7 `semester_enrollments` (#11, MVP) & `semester_status_events` (#12, MVP)
| Entity | Field | Type | Null | Constraints / Rules | Role | Description |
| :--- | :--- | :--- | :---: | :--- | :--- | :--- |
| `semester_enrollments` | `institution_id`, `semester_enrollment_id` | `VARCHAR(36)` | NO | PK | ID | Term enrollment UUID |
| `semester_enrollments` | `student_key`, `semester_id` | `VARCHAR(36)` | NO | UNIQUE `(tenant, student_key, semester_id)`; composite FKs | ID | Student × term natural key |
| `semester_enrollments` | `programme_id`, `department_id`, `batch_id`, `regulation_id` | `VARCHAR(36)` | NO | Composite FKs | Cat/Meta | **Immutable snapshot as-of term start** (handles transfers cleanly!) |
| `semester_enrollments` | `ingestion_batch_id` | `VARCHAR(36)` | NO | Composite FK → `data_ingestion_batches` | Audit | Upload provenance |
| `semester_enrollments` | `program_semester_number` | `INTEGER` | NO | `>= 1` | Feature | Student's cumulative term index |
| `semester_enrollments` | `registered_subject_count` | `INTEGER` | NO | `>= 1` | Feature | Subjects enrolled at term start |
| `semester_enrollments` | `registered_credits` | `DECIMAL(5,2)` | NO | `>= 0` | Feature | Credits enrolled at term start |
| `semester_enrollments` | `prior_completed_semesters` | `INTEGER` | NO | `>= 0` | Feature | Completed prior terms |
| `semester_enrollments` | `gap_semesters_count` | `INTEGER` | NO | `>= 0` (default `0`) | Feature | Break/detention gap before this term |
| `semester_status_events` | `institution_id`, `semester_event_id` | `VARCHAR(36)` | NO | PK | ID | Term status event UUID |
| `semester_status_events` | `semester_enrollment_id`, `ingestion_batch_id` | `VARCHAR(36)` | NO | Composite FKs | ID/Audit | Parent term enrollment & upload |
| `semester_status_events` | `status` | `VARCHAR(28)` | NO | `enrolled`/`active`/`leave_of_absence`/`medical_break`/`withdrawn`/`detained`/`completed` | LeakGuard | Term-wide status (cohort filter only!) |
| `semester_status_events` | `effective_timestamp`, `recorded_at` | `TIMESTAMPTZ` | NO | UTC ISO-8601 | LeakGuard | Effective & record timestamps |
| `semester_status_events` | `reason_code` | `VARCHAR(48)` | YES | Optional | Audit | Administrative reason |

### 6.8 `subject_enrollments` (#13, MVP), `enrollment_status_events` (#14, MVP) & `assessment_components` (#15, MVP)
| Entity | Field | Type | Null | Constraints / Rules | Role | Description |
| :--- | :--- | :--- | :---: | :--- | :--- | :--- |
| `subject_enrollments` | `institution_id`, `subject_enrollment_id` | `VARCHAR(36)` | NO | PK; UNIQUE `(tenant, offering_id, subject_enrollment_id)` | ID | Student × offering UUID |
| `subject_enrollments` | `student_key`, `semester_id`, `offering_id` | `VARCHAR(36)` | NO | FKs → `semester_enrollments(tenant, stu, sem)` & `course_offerings(tenant, sem, off)`; UNIQUE `(tenant, stu, off)` | ID | **Enforces same-semester consistency** |
| `subject_enrollments` | `applicable_regulation_id` | `VARCHAR(36)` | NO | Composite FK → `academic_regulations` | Cat/Rule | Exact regulation governing this attempt |
| `subject_enrollments` | `previous_enrollment_id` | `VARCHAR(36)` | YES | Nullable self-FK → `subject_enrollments` | Audit | Links repeat attempt `n` to `n-1` |
| `subject_enrollments` | `ingestion_batch_id` | `VARCHAR(36)` | NO | Composite FK | Audit | Provenance |
| `subject_enrollments` | `attempt_number` | `INTEGER` | NO | `>= 1` | Feature | Attempt count (`1` = first sit) |
| `subject_enrollments` | `enrollment_type` | `VARCHAR(24)` | NO | `regular`/`backlog`/`repeat`/`improvement`/`audit` | Cat/Feature | Enrollment category |
| `subject_enrollments` | `enrollment_date` | `DATE` | NO | Valid ISO date | LeakGuard | Registration date |
| `enrollment_status_events` | `institution_id`, `event_id` | `VARCHAR(36)` | NO | PK | ID | Status event UUID |
| `enrollment_status_events` | `subject_enrollment_id`, `ingestion_batch_id` | `VARCHAR(36)` | NO | Composite FKs | ID/Audit | Parent enrollment & upload |
| `enrollment_status_events` | `status` | `VARCHAR(28)` | NO | `enrolled`/`active`/`approved_drop`/`academic_withdrawal`/`detained`/`completed` | LeakGuard | Subject-level status (cohort filter only!) |
| `enrollment_status_events` | `effective_timestamp`, `recorded_at` | `TIMESTAMPTZ` | NO | UTC ISO-8601 | LeakGuard | Effective & record timestamps |
| `enrollment_status_events` | `reason_code` | `VARCHAR(48)` | YES | Optional | Audit | Administrative reason |
| `assessment_components` | `institution_id`, `component_id` | `VARCHAR(36)` | NO | PK; UNIQUE `(tenant, offering_id, component_id)` | ID | Component UUID |
| `assessment_components` | `offering_id` | `VARCHAR(36)` | NO | Composite FK → `course_offerings` | ID | Owning offering |
| `assessment_components` | `component_code` | `VARCHAR(32)` | NO | UNIQUE w/ `(tenant, offering_id)` | Meta | Component code |
| `assessment_components` | `component_label` | `VARCHAR(120)` | NO | Non-empty | Meta | Display name |
| `assessment_components` | `category` | `VARCHAR(24)` | NO | `internal_exam`/`assignment`/`quiz`/`lab`/`practical`/`project`/`viva`/`seminar`/`external_exam`/`other` | Meta/Group | Component category |
| `assessment_components` | `max_score` | `DECIMAL(6,2)` | YES | `>= 0` (nullable only for ungraded `audit`) | Normalizer | Max marks |
| `assessment_components` | `weight_within_internal_pct`, `weight_within_total_pct` | `DECIMAL(5,2)` | YES | `0..100`; `0` for `is_external_final=true` (internal) | Aggregator | Weights |
| `assessment_components` | `is_external_final` | `BOOLEAN` | NO | `true` excludes from all early-warning features | LeakGuard | End-term exam marker |
| `assessment_components` | `is_mandatory` | `BOOLEAN` | NO | Default `true` | Rule | Mandatory component flag |
| `assessment_components` | `min_pass_pct` | `DECIMAL(5,2)` | YES | `0..100` | Rule | Optional component pass floor |
| `assessment_components` | `aggregation_rule` | `VARCHAR(24)` | NO | `sum`/`weighted_mean`/`best_k_of_n`/`drop_lowest`/`none` | Aggregator | Cutoff-scoped rule |
| `assessment_components` | `best_of_group`, `best_k` | `VARCHAR(32)` / `INT` | YES | `best_k >= 1` when `best_k_of_n` | Aggregator | Group key & `k` |
| `assessment_components` | `scaling_target` | `DECIMAL(6,2)` | YES | `> 0` | Aggregator | Optional scaling target |
| `assessment_components` | `scheduled_date`, `publish_date` | `DATE` | NO / YES | ISO dates | LeakGuard | Temporal eligibility gates |
| `assessment_components` | `sequence_order` | `INTEGER` | NO | `>= 1` | Meta | Display/calc ordering |

### 6.9 `attendance_records` (#16, MVP) & `assessment_records` (#17, MVP)
| Entity | Field | Type | Null | Constraints / Rules | Role | Description |
| :--- | :--- | :--- | :---: | :--- | :--- | :--- |
| `attendance_records` | `institution_id`, `attendance_record_id` | `VARCHAR(36)` | NO | PK | ID | Immutable snapshot row UUID |
| `attendance_records` | `subject_enrollment_id`, `ingestion_batch_id` | `VARCHAR(36)` | NO | Composite FKs | ID/Audit | Parent enrollment & upload |
| `attendance_records` | `checkpoint_code` | `VARCHAR(32)` | YES | Validated against regulation `config_json` (no FK!) | Meta | Optional checkpoint label |
| `attendance_records` | `attendance_scope` | `VARCHAR(24)` | NO | `classroom_theory`/`laboratory`/`tutorial`/`combined` | Group | Classroom scope (never LMS!) |
| `attendance_records` | `period_start_date`, `period_end_date` | `DATE` | NO | `start <= end` | LeakGuard | Period covered |
| `attendance_records` | `as_of_timestamp`, `recorded_at` | `TIMESTAMPTZ` | NO | UNIQUE `(tenant, sub_enr, scope, as_of_timestamp, condonation_status)` | LeakGuard | Snapshot close & insert time |
| `attendance_records` | `classes_conducted`, `classes_attended`, `classes_approved_leave` | `INTEGER` | YES | `>= 0`; `attended <= conducted`; `leave <= conducted - attended` | Feature | Raw counts |
| `attendance_records` | `condonation_status` | `VARCHAR(24)` | NO | `raw_pre_condonation`/`condoned_adjusted`/`unknown` | LeakGuard | **Only `raw_pre_condonation` enters features cleanly** |
| `attendance_records` | `attendance_pct_raw` | `DECIMAL(5,2)` | YES | `0..100` | Feature | Raw exported % (if counts absent) |
| `attendance_records` | `data_status` | `VARCHAR(24)` | NO | `recorded`/`not_yet_started`/`pending_sync`/`missing_unrecorded`/`exempt` | Feature/Mask | Explicit missingness |
| `attendance_records` | `source_system` | `VARCHAR(32)` | NO | Non-empty | Audit | Source label |
| `assessment_records` | `institution_id`, `assessment_record_id` | `VARCHAR(36)` | NO | PK | ID | Immutable attempt UUID |
| `assessment_records` | `offering_id`, `subject_enrollment_id`, `component_id` | `VARCHAR(36)` | NO | Offering-scoped composite FKs to `#13` & `#15` | ID | **Prevents cross-offering mismatch** |
| `assessment_records` | `ingestion_batch_id` | `VARCHAR(36)` | NO | Composite FK | Audit | Provenance |
| `assessment_records` | `attempt_seq` | `INTEGER` | NO | `>= 1`; UNIQUE `(tenant, sub_enr, comp, attempt_seq)` | Meta/LeakGuard | **Preserves Day 30 + Day 65 retake!** |
| `assessment_records` | `is_initial_attempt` | `BOOLEAN` | NO | Partial UNIQUE `WHERE true`; `CHECK (NOT is_initial_attempt OR (attempt_seq=1 AND NOT is_retake))` | Meta/LeakGuard | Original sitting flag |
| `assessment_records` | `is_retake` | `BOOLEAN` | NO | Default `false` | Feature/Meta | Makeup/retest indicator |
| `assessment_records` | `retake_timestamp` | `TIMESTAMPTZ` | YES | Required if `is_retake=true`; must be `<= cutoff` | LeakGuard | Retake occurrence date |
| `assessment_records` | `raw_score` | `DECIMAL(6,2)` | YES | `0..max_score_at_entry`; `NULL` unless `scored` | Feature | Raw marks earned |
| `assessment_records` | `max_score_at_entry` | `DECIMAL(6,2)` | NO | `> 0` (except `audit` ungraded) | Normalizer | Active denominator |
| `assessment_records` | `normalized_score_pct` | `DECIMAL(6,3)` | YES | `0..100` (`NULL` if `raw_score` NULL) | Derived/Feature | `(raw_score / max) * 100` |
| `assessment_records` | `attempt_status` | `VARCHAR(24)` | NO | `scored`/`absent`/`exempt`/`pending_grading`/`not_yet_conducted`/`missing_unrecorded` | Feature/Mask | Explicit missingness |
| `assessment_records` | `submitted_at`, `graded_at` | `TIMESTAMPTZ` | YES | Both must be `<= cutoff` (blank `graded_at` excluded in `active`!) | LeakGuard | Temporal gates |
| `assessment_records` | `recorded_at` | `TIMESTAMPTZ` | NO | UTC ISO-8601 | Audit | Append timestamp |
| `assessment_records` | `source_system` | `VARCHAR(32)` | NO | Non-empty | Audit | Source label |

### 6.10 `final_subject_outcomes` (#18, MVP), `final_semester_outcomes` (#19, MVP) & `data_ingestion_batches` (#20, MVP)
| Entity | Field | Type | Null | Constraints / Rules | Role | Description |
| :--- | :--- | :--- | :---: | :--- | :--- | :--- |
| `final_subject_outcomes` | `institution_id`, `outcome_id` | `VARCHAR(36)` | NO | PK | ID | Multi-attempt target UUID |
| `final_subject_outcomes` | `subject_enrollment_id`, `ingestion_batch_id` | `VARCHAR(36)` | NO | Composite FKs | ID/Audit | Parent enrollment & upload |
| `final_subject_outcomes` | `outcome_type` | `VARCHAR(24)` | NO | `initial_regular`/`revaluation`/`supplementary`/`improvement` | Meta/Filter | Outcome event class |
| `final_subject_outcomes` | `outcome_attempt_seq` | `INTEGER` | NO | `>= 1`; UNIQUE `(tenant, sub_enr, outcome_type, seq)` | Meta | Sequence within type |
| `final_subject_outcomes` | `is_primary_first_sit` | `BOOLEAN` | NO | Partial UNIQUE `WHERE true`; `CHECK (NOT true OR outcome_type='initial_regular')` | Meta/Filter | Default target filter |
| `final_subject_outcomes` | `internal_final_score`, `_max`, `external_final_score`, `_max` | `DECIMAL(6,2)` | YES | `0 <= score <= max` | **Target/Leak** | Official final marks |
| `final_subject_outcomes` | `grace_marks_added`, `moderation_adjustment` | `DECIMAL(5,2)` | NO | Default `0` | **Audit/Leak** | Adjustments preserved separately |
| `final_subject_outcomes` | `total_score_raw`, `total_score_pct` | `DECIMAL(6,3)` | YES | `0..100` for `%` | **Target (Reg)** | Final total |
| `final_subject_outcomes` | `letter_grade`, `grade_point` | `VARCHAR(16)` / `DEC(5,3)` | YES | Matches regulation bands | **Target** | Official grade |
| `final_subject_outcomes` | `credits_earned` | `DECIMAL(4,2)` | NO | `0..subject.credits` | **Target/Derived** | Earned credits |
| `final_subject_outcomes` | `result_status` | `VARCHAR(24)` | NO | `pass`/`fail`/`absent`/`withdrawn`/`detained`/`incomplete` | **Target (Clf)** | Official subject outcome |
| `final_subject_outcomes` | `outcome_recorded_at` | `TIMESTAMPTZ` | NO | UTC ISO-8601 | LeakGuard | Publication timestamp |
| `final_subject_outcomes` | `academic_rule_version` | `VARCHAR(32)` | NO | Regulation version string | Audit | Applied grading rules |
| `final_semester_outcomes` | `institution_id`, `semester_outcome_id` | `VARCHAR(36)` | NO | PK | ID | Multi-revision term outcome UUID |
| `final_semester_outcomes` | `semester_enrollment_id`, `ingestion_batch_id` | `VARCHAR(36)` | NO | Composite FKs | ID/Audit | Parent term enrollment & upload |
| `final_semester_outcomes` | `outcome_revision_seq` | `INTEGER` | NO | `>= 1`; UNIQUE `(tenant, sem_enr, rev_seq)` | Meta | Immutable revision number |
| `final_semester_outcomes` | `outcome_event_type` | `VARCHAR(28)` | NO | `initial_declaration`/`revaluation`/`post_supplementary`/`correction` | Meta/Filter | Revision trigger |
| `final_semester_outcomes` | `is_initial_declaration` | `BOOLEAN` | NO | Partial UNIQUE `WHERE true`; `CHECK (NOT true OR (rev_seq=1 AND type='initial_declaration'))` | Meta/Filter | Original declaration flag |
| `final_semester_outcomes` | `sgpa`, `cgpa_after_term` | `DECIMAL(5,3)` | YES | `0..scale_max` | **Target (Reg)** | Official GPA |
| `final_semester_outcomes` | `credits_registered`, `credits_earned` | `DECIMAL(5,2)` | NO | `0 <= earned <= registered` | **Target/Meta** | Term credit totals |
| `final_semester_outcomes` | `subjects_passed`, `subjects_failed`, `new_backlogs_count`, `cumulative_backlogs_after_term` | `INTEGER` | NO | `>= 0` | **Target (Clf/Cnt)** | Term outcome counts |
| `final_semester_outcomes` | `semester_result_status` | `VARCHAR(28)` | NO | `promoted`/`pass_all`/`pass_with_backlogs`/`detained`/`withdrawn`/`incomplete` | **Target (Clf)** | Official term result |
| `final_semester_outcomes` | `detention_reason` | `VARCHAR(28)` | YES | `attendance_shortage`/`credit_deficit`/`disciplinary` | Audit/Target | Optional detention cause |
| `final_semester_outcomes` | `outcome_recorded_at` | `TIMESTAMPTZ` | NO | UTC ISO-8601 | LeakGuard | **Gates future `prior_*` features!** |
| `final_semester_outcomes` | `academic_rule_version` | `VARCHAR(32)` | NO | Non-empty | Audit | Applied grading rules |
| `data_ingestion_batches` | `institution_id`, `ingestion_batch_id` | `VARCHAR(36)` | NO | PK | Audit | Upload batch UUID |
| `data_ingestion_batches` | `template_type`, `template_version`, `source_system` | `VARCHAR(32)` | NO | Non-empty | Audit | Template & origin provenance |
| `data_ingestion_batches` | `original_filename_sanitized` | `VARCHAR(120)` | NO | Path-sanitized | Audit | Uploaded filename |
| `data_ingestion_batches` | `file_sha256` | `CHAR(64)` | NO | `^[a-f0-9]{64}$` | Audit | Source file integrity hash |
| `data_ingestion_batches` | `deidentification_version`, `ethics_approval_ref` | `VARCHAR(32)` / `VARCHAR(64)` | YES | Optional in draft; recommended for active | Governance | DPDP/ethics audit trail (`L-1`) |
| `data_ingestion_batches` | `row_count`, `valid_row_count`, `rejected_row_count` | `INTEGER` | NO | `>= 0`; `valid + rejected == row_count` | Audit | Ingestion reconciliation |
| `data_ingestion_batches` | `validation_report_json` | `JSONB`/`TEXT` | NO | Valid JSON | Audit | Detailed validator output |
| `data_ingestion_batches` | `ingested_by_role` | `VARCHAR(48)` | NO | Non-empty | Audit | Submitter role |
| `data_ingestion_batches` | `ingested_at`, `retention_expires_at` | `TIMESTAMPTZ` / `DATE` | NO | UTC / ISO date | Governance | Timestamp & purge deadline |

### 6.11 Deferred Entities (#21–#26)
| Entity | Core Fields & Types (Key Highlights) |
| :--- | :--- |
| `programme_departments` (#21) | `(institution_id, programme_id, department_id)` PK + composite FKs |
| `student_academic_assignments` (#22) | `institution_id`, `assignment_id` PK; `student_key`, `programme_id`, `department_id`, `batch_id`, `regulation_id`, `effective_from_semester_id`, `effective_to_semester_id` (null), `effective_from_seq` (int), `effective_to_seq` (int null), `change_reason` (`initial_admission`/`branch_change`/`programme_transfer`/`readmission_new_regulation`/`other`), `recorded_at` |
| `prediction_checkpoints` (#23) | `institution_id`, `checkpoint_id` PK; `regulation_id`, `checkpoint_code`, `scope`, `sequence_order`, `timing_mode`, `offset_value`, `milestone_label`, `min_data_completeness_warning_pct` |
| `prediction_snapshots_subject` (#24) | `institution_id`, `subject_snapshot_id` PK; `subject_enrollment_id`, `checkpoint_id`, `cutoff_timestamp`, `cohort_eligible_at_cutoff`, `feature_payload_json`, `missing_reason_mask_json`, `data_completeness_tier`, `schema_version`, `provenance_summary_json`, `built_at` |
| `prediction_snapshots_semester` (#25) | `institution_id`, `semester_snapshot_id` PK; `semester_enrollment_id`, `checkpoint_id`, `cutoff_timestamp`, `cohort_eligible_at_cutoff`, `feature_payload_json`, `missing_reason_mask_json`, `data_completeness_tier`, `schema_version`, `provenance_summary_json`, `built_at` |
| `model_predictions_log` (#26) | `institution_id`, `prediction_id` PK; `subject_snapshot_id` (null FK `#24`), `semester_snapshot_id` (null FK `#25`), `scope` (`subject`/`semester`), `model_version`, `is_calibrated`, `predicted_risk_label`, `predicted_risk_score`, `predicted_numeric_target`, `predicted_at` |

---

## 7. Revised Empty Excel Template Specifications (v0.3.0 — Not Generated Yet)

Neither file contains fabricated student rows. Both enforce Row 1 headers, color-coded sections, and Excel dropdowns driven by hidden `_AllowedValues`.

### Template 1: `Subject_Level_Historical_Template_v0.3.xlsx`
| Sheet Name | Exact Row Grain | Uniqueness & Key Changes (`v0.3`) |
| :--- | :--- | :--- |
| `Instructions` | Documentation | Definitions, regexes (`^[A-Z0-9_-]{2,32}$` codes, `^[A-Za-z0-9_-]{4,64}$` `anonymous_student_id`), missing-status legend, multi-checkpoint export guidance |
| `Metadata` | 1 key-value block | `institution_code`, `regulation_code`, `academic_year`, `semester_label`, `template_version`, `export_mode` (`single_checkpoint`/`multi_checkpoint`), `cutoff_checkpoint_code` (blank if multi), `cutoff_date` (blank if multi), `missing_graded_at_policy`, `deidentification_version`, `ethics_approval_ref`, `exported_by_role` |
| `Subjects_Offerings` | 1 row per offering | `UNIQUE(offering_code)`; includes `curriculum_bucket`, `subject_type`, `credits`, `is_credit_bearing`, `blocks_promotion_if_failed`, `has_external_exam`, internal/external weights & max marks |
| `Assessment_Components` | 1 row per component × offering | `UNIQUE(offering_code, component_code)`; includes `is_external_final`, `is_mandatory`, `min_pass_pct`, `aggregation_rule`, `best_of_group`, `best_k`, `scaling_target`, `scheduled_date`, `publish_date` |
| `Student_Enrollments` | 1 row per student × offering | `UNIQUE(anonymous_student_id, offering_code)`; includes `programme_code`, `department_code`, `applicable_regulation_code`, `entry_type`, `starting_semester_index`, `attempt_number`, `enrollment_type`, `previous_offering_code` *(lookup: `(institution_id, anonymous_student_id, previous_offering_code)` across historical batches!)*, `enrollment_date`, `prior_cgpa`, `prior_last_sgpa`, `prior_active_backlogs`, `prior_outcomes_as_of_date`, `prior_missing_reason` |
| `Attendance_Snapshots` | 1 row per student × offering × `attendance_scope` × `as_of_date` × `condonation_status` | **`UNIQUE(anonymous_student_id, offering_code, attendance_scope, as_of_date, condonation_status)`**; uses `condonation_status` (`raw_pre_condonation`/`condoned_adjusted`/`unknown`) |
| `Assessment_Marks` | 1 row per student × offering × component × `attempt_seq` | **`UNIQUE(anonymous_student_id, offering_code, component_code, attempt_seq)`**; includes `is_initial_attempt`, `is_retake`, `retake_date`, `raw_score`, `max_score_at_entry`, `attempt_status`, `submitted_date`, `graded_date`; offering-scoped FK checks to `Student_Enrollments` AND `Assessment_Components` |
| `Enrollment_Status_Audit` | 1 row per subject status event | Audit/cohort-filter only (never on feature sheet!) |
| `Semester_Status_Audit` | 1 row per term-wide status event | Supports leave-of-absence/medical break/detention (`M-1`) |
| `Final_Outcomes_TargetOnly` | 1 row per student × offering × `outcome_type` × `outcome_attempt_seq` | Includes `is_primary_first_sit`, `grace_marks_added`, `moderation_adjustment`, `outcome_recorded_date` (strictly target-only!) |
| `_AllowedValues` *(hidden)* | Dropdown lookup columns | All controlled enums incl. `condonation_status`, `outcome_type`, `attempt_status`, `prior_missing_reason` |

### Template 2: `Semester_Level_Historical_Template_v0.3.xlsx`
| Sheet Name | Exact Row Grain | Uniqueness & Key Changes (`v0.3`) |
| :--- | :--- | :--- |
| `Instructions` | Documentation | Definitions, derivation rules, anonymization checklist, zero-fake-zero rule |
| `Metadata` | 1 key-value block | `institution_code`, `template_version`, `scale_type`, `scale_max`, `attendance_min_pct_applied`, `source_subject_batch_ref`, `derivation_mode` (`computed_from_subject_sheet`/`institution_supplied`), `deidentification_version`, `ethics_approval_ref` |
| `Semester_Snapshot_Inputs` | 1 row per student × semester × checkpoint | **`UNIQUE(anonymous_student_id, semester_label, cutoff_checkpoint_code)`** *(fixes `M-2`!)*; includes `regulation_code`, `batch_code`, `gap_semesters_count`, `backlog_repeat_credits`, `prior_outcomes_as_of_date`, `prior_missing_reason`, separate `due`/`scored`/`absent`/`pending`/`exempt` component counts, `subjects_below_condonation_min_count`, `subjects_missing_attendance_count`, `std_subject_internal_pct`, `data_completeness_tier` |
| `Semester_Status_Audit` | 1 row per term status event | Audit/cohort-filter only (`M-1`) |
| `Final_Semester_Outcomes` | 1 row per student × semester × `outcome_revision_seq` | **`UNIQUE(anonymous_student_id, semester_label, outcome_revision_seq)`**; includes `outcome_event_type`, `is_initial_declaration`, `detention_reason`, `outcome_recorded_date` (`F-3`) |
| `_AllowedValues` *(hidden)* | Dropdown lookup columns | All controlled enums incl. `outcome_event_type`, `detention_reason`, `derivation_mode`, `scale_type` |

---

## 8. Four Concrete Temporal Leakage Timelines (Verified Against v0.3.0)

1. **Timeline A — IA1 Makeup (`Day 30` IA1 absent → `Day 35` post-IA1 snapshot → `Day 65` makeup scored):** **PASS (`F-2` resolved).** `assessment_records` preserves `attempt_seq=1` (`absent`, `is_initial_attempt=true`) AND `attempt_seq=2` (`scored`, `is_retake=true`, `retake_timestamp=Day 65`). The `Day 35` snapshot queries `recorded/submitted/graded/retake <= Day 35` and sees **only** `attempt_seq=1` (`absent`).
2. **Timeline B — Late Odd-Sem Results + Later Supplementary (`Odd ends Dec 20`, `Even starts Jan 5`, `Even IA1 cutoff Feb 10`, `Odd initial results Feb 20`, `Even IA2 cutoff Mar 20`, `Odd supplementary May 10`):** **PASS (`F-3` resolved).** `final_semester_outcomes` keeps `outcome_revision_seq=1` (`outcome_recorded_at=Feb 20`) AND `outcome_revision_seq=2` (`outcome_recorded_at=May 10`). Filtering `outcome_recorded_at <= cutoff_timestamp` returns `NULL` (`late_result_not_published`) on `Feb 10`, returns `rev=1` on `Mar 20` (unchanged even after May!), and never leaks `May 10` supplementary resolution into March snapshots.
3. **Timeline C — Blank `graded_at` in Historical Excel (`scheduled_date = Day 30`, `cutoff = Day 35`):** **PASS (`F-8` resolved).** In `active` mode, JSON Schema permits **only** `missing_graded_at_policy = "exclude_from_cutoff_snapshot"`, blocking unverified marks from silently entering `Day 35` snapshots.
4. **Timeline D — Pre-Final Condonation (`Day 95` cutoff, condonation granted `Day 110`, or unlabelled ERP export):** **PASS (`F-8` resolved).** Raw attendance is `condonation_status='raw_pre_condonation'`; `Day 110` update appends `'condoned_adjusted'`. Unlabelled exports are tagged `'unknown'` and excluded from `active` feature snapshots (`unknown_condonation_feature_policy = "exclude_from_snapshot"`).
