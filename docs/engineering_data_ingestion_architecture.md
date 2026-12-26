# Engineering Academic Data Ingestion Architecture (v0.3.0-draft)

**Project:** Enhancing Student Academic Performance Through Explainable AI-Based Prediction and Learning Resource Recommendations  
**Document Type:** Architecture Specification (Design Only — Not Implemented)  
**Target Domain:** `engineering_college` (isolated from `oulad_research` and `legacy_synthetic_demo`)  
**Aligned Schema:** [engineering_college_data_schema.md](engineering_college_data_schema.md) (`v0.3.0-draft`, `20` MVP + `6` deferred tables)  
**Aligned Config Validator:** [config_validator.py](../backend/src/data/engineering_college/config_validator.py) (`Draft202012Validator` + `FormatChecker()` + `INV-01`–`INV-16`)  
**Aligned Templates:** `templates/engineering_college/*_v0.3.1.xlsx` (`v0.3.1`, schema `0.3.0-draft`)  
**Database Decision:** SQLite (`engineering_college.db`, separate from `backend/data/academic_risk.db`) for initial development; PostgreSQL migration path preserved.  
**ML Gating Status:** Engineering prediction endpoints remain HTTP `503` (`MODEL_NOT_VALIDATED`) until real institutional data is collected and validated.

---

## 1. Architectural Principles

1. **Single canonical ingestion pipeline:** All three input channels — **Excel Upload** (initial), **Structured Manual Entry** (initial), and **AI-Assisted Natural-Language Entry** (future) — produce identical canonical typed records and pass through the exact same 15-stage validation, staging, approval, and persistence pipeline.
2. **Domain isolation:** Zero imports, schemas, tables, models, or fallbacks shared with `oulad_research` (`backend/models/oulad/`, `oulad_batches`, `oulad_results`) or `legacy_synthetic_demo` (`ml_pipeline/`, `prediction_batches`, `student_predictions`).
3. **Institution neutrality:** Zero Vignan-, JNTU-, or university-specific assessment structures, credit systems, attendance rules, or grade bands are hardcoded. Rules load dynamically from validated `academic_regulations.config_json`.
4. **Immutable academic history:** Legitimate retakes (`attempt_seq >= 2`), revaluations, supplementary results, and corrections append immutable rows — never overwriting prior attempts or declarations.
5. **Fail-closed privacy & leakage protection:** Prohibited PII is rejected before staging persistence; future academic outcomes cannot enter earlier prediction snapshots.
6. **Human approval before persistence:** Neither an uploaded spreadsheet nor a future AI extraction can write directly to canonical tables without passing backend validation and explicit faculty submission approval.
7. **Honest capability labeling:** Any future deterministic/rule-based academic indicator must be explicitly labeled as rule-based — never presented as a trained ML prediction.

---

## 2. Three Data Entry Channels

| Channel | Phase | Primary Use Case | Input Adapter Responsibility | Direct DB Write? |
| :--- | :---: | :--- | :--- | :---: |
| **Channel A — Excel Upload** | Initial | Historical bulk exports (`.xlsx`, `v0.3.1`) | Parse workbook, detect version/scope, map rows to canonical DTOs — see [engineering_excel_ingestion_spec.md](engineering_excel_ingestion_spec.md) | **No** |
| **Channel B — Structured Manual Entry** | Initial | Single-student or editable-grid ongoing faculty entry | Render dynamic config-driven forms, serialize submissions to canonical DTOs — see [engineering_manual_entry_spec.md](engineering_manual_entry_spec.md) | **No** |
| **Channel C — AI-Assisted Natural-Language Entry** | Future | Conversational updates translated into structured previews | Extract entities, detect ambiguity, ask follow-ups, emit canonical DTO preview for confirmation — see [engineering_ai_ingestion_future_design.md](engineering_ai_ingestion_future_design.md) | **No** |

---

## 3. Unified 15-Stage Canonical Ingestion Pipeline

```mermaid
flowchart TD
    A["Channel A: Excel Upload (v0.3.1)"] --> S1["1. Input Acquisition"]
    B["Channel B: Manual Entry (Form / Grid)"] --> S1
    C["Channel C: Future AI-Assisted Entry (No LLM Yet)"] --> S1

    S1 --> S2["2. Source Identification & Provenance Init"]
    S2 --> S3["3. Parsing & Normalization -> Canonical DTOs"]
    S3 --> S4["4. Schema & Type Validation"]
    S4 --> S5["5. Institution Config Compatibility Check"]
    S5 --> S6["6. Reference & Composite FK Validation"]
    S6 --> S7["7. Academic Rule Validation"]
    S7 --> S8["8. Duplicate, Retake & Revision Detection"]
    S8 --> S9["9. Privacy & PII Screening"]
    S9 --> S10["10. Temporal Consistency & Leakage Checks"]
    S10 --> S11["11. Staging & Faculty Review Preview"]
    S11 --> S12["12. Explicit Faculty Submission Approval"]
    S12 --> S13["13. Transactional Persistence (engineering_college.db)"]
    S13 --> S14["14. Immutable Audit & Provenance Logging"]
    S14 --> S15["15. Ingestion Result Report & Error Export"]
```

### Stage-by-Stage Responsibilities

| Stage | Name | Input -> Output | Key Checks / Failure Behavior |
| :-: | :--- | :--- | :--- |
| **1** | Input Acquisition | Upload bytes / JSON payload / future NL request -> raw envelope | Size limits, MIME/extension check, auth/tenant check (`institution_id`), rate limits, temp encrypted storage |
| **2** | Source Identification | Raw envelope -> provenance header | Assign `ingestion_batch_id`, `source_type` (`EXCEL_UPLOAD` / `MANUAL_ENTRY` / `AI_ASSISTED`), `submitted_by_faculty_id`, `file_sha256` (if file), `template_version`, `idempotency_key` |
| **3** | Parsing & Normalization | Raw input -> **Parsed Records** (canonical DTOs) | Exact header matching, trim whitespace, normalize Excel booleans/dates to ISO-8601, **preserve blanks as `null`** (never coerce missing to `0`), keep source coordinates (`sheet_name`, `row_number`) |
| **4** | Schema Validation | Parsed Records -> **Structurally Valid Records** | Required vs optional presence, types, regexes (`^[A-Z0-9_-]{2,32}$` codes, `^[A-Za-z0-9_-]{4,64}$` `anonymous_student_id`), allowed enums, baseline numeric/date bounds |
| **5** | Institution Config Validation | DTOs + `academic_regulations.config_json` -> config-checked DTOs | Run `validate_institution_config()` (`Draft202012Validator` + `FormatChecker()` + `INV-01`–`INV-15`); block `draft` or invalid configs for `active` ingestion; verify `config_checksum_sha256` and `checkpoint_code` |
| **6** | Reference & Composite FK Validation | DTOs + staged/DB keys -> FK-verified DTOs | Resolve `institution_id`-scoped composite FKs: `(offering_code, component_code)`, `(anonymous_student_id, offering_code)`, cross-batch `previous_offering_code`, `semester_id` consistency |
| **7** | Academic Rule Validation | FK-verified DTOs -> **Academically Valid Records** | `raw_score <= max_score_at_entry`, `classes_attended <= classes_conducted`, `classes_approved_leave <= conducted - attended`, `credits_earned <= credits_registered`, GPA `<= scale_max`, conditional requiredness (`retake_date`, `best_of_group`, `raw_score` iff `attempt_status == "scored"`), weight sums |
| **8** | Duplicate & Revision Detection | Valid DTOs + existing DB rows -> classified events | Distinguish exact duplicate uploads/idempotent retries, intra-batch duplicate keys, conflicting overwrites of immutable records, and legitimate new `attempt_seq >= 2` / `outcome_revision_seq >= 2` events |
| **9** | Privacy & PII Checks | DTOs + headers -> PII-screened DTOs | Reject prohibited column names (`name`, `email`, `phone`, `aadhaar`, `dob`, `roll_no`, `address`, `photo`), regex-scan free-text notes (`reason_code`, `missing_data_notes`, `notes`) for emails/phones/IDs, verify `deidentification_version` |
| **10** | Temporal & Leakage Checks | Screened DTOs -> leakage-safe DTOs | Validate `period_start_date <= as_of_date`, `scheduled_date <= publish_date`, `submitted_date <= graded_date`, `graded_date <= cutoff_date`, `prior_outcomes_as_of_date <= cutoff_date`, reject `unknown` condonation in `active` snapshots, enforce `missing_graded_at_policy == "exclude_from_cutoff_snapshot"`, block target columns on feature sheets |
| **11** | Staging & Faculty Review | Checked DTOs + `ValidationIssue[]` -> `STAGED` batch | Persist validated preview in staging tables with full row-level error report (`docs/engineering_ingestion_error_contract.md`); allow faculty download/correction/re-upload or grid edit |
| **12** | Explicit Submission Approval | `STAGED` batch + faculty approval action -> **Faculty-Approved Records** | Verify zero blocking errors remain (under batch-atomicity policy), matching `idempotency_key`, faculty authorization for target `institution_id`/`department`/`offering`, optional acknowledgment of non-blocking warnings |
| **13** | Transactional Persistence | Approved DTOs -> **Persisted Records** | Single atomic DB transaction (`BEGIN IMMEDIATE` on SQLite); insert into canonical MVP tables in FK layer order (Layers 0→5); rollback completely on any constraint error |
| **14** | Audit & Provenance Logging | Transaction result -> immutable audit log | Record `data_ingestion_batches` final status (`COMMITTED` / `FAILED`), counts, `config_checksum_sha256`, `approved_by`, timestamps, redacted diagnostics |
| **15** | Ingestion Result Reporting | Final batch + issues -> API/UI summary | Return structured report: batch status, counts by record state, blocking errors, warnings, downloadable error workbook/JSON |

### Five Distinct Record States (Never Conflated)

| Record State | Definition | Persisted to Canonical Tables? |
| :--- | :--- | :---: |
| **1. Parsed** | Extracted from source into canonical DTO; original values preserved (`null` = missing) | No (memory/staging) |
| **2. Structurally Valid** | Passes Stage 4 (headers, types, regexes, required fields, enums) | No (staging) |
| **3. Academically Valid** | Passes Stages 5–10 (config, composite FKs, academic rules, dedup, PII, temporal leakage) | No (staging) |
| **4. Faculty-Approved** | Explicitly reviewed and approved by authorized faculty with zero blocking errors | Pending TX |
| **5. Persisted** | Atomically committed to `engineering_college.db` with full provenance row | **Yes** |

> Uploading a file or submitting a form only creates **Parsed** records — it never implies academic validity or persistence.

---

## 4. Duplicate, Revision & Idempotency Strategy

| Scenario | Classification | Behavior |
| :--- | :--- | :--- |
| Same file SHA-256 + same `(institution_id, scope)` already `COMMITTED` | **Duplicate Upload** | Reject as `DUP_BATCH_ALREADY_COMMITTED` (HTTP `409`) unless explicitly flagged as supplemental/diff batch |
| Repeated HTTP `POST /approve` with same `idempotency_key` | **Idempotent Retry** | Return original `COMMITTED` batch summary with HTTP `200`; perform zero duplicate writes |
| Exact same natural key & identical payload already in DB | **No-Op Duplicate Row** | Mark `SKIPPED_IDENTICAL` (warning, non-blocking) |
| Same natural key (e.g., `(student, offering, component, attempt_seq=1)`) with **different** score/status | **Conflicting Overwrite** | **BLOCK** (`DUP_IMMUTABLE_CONFLICT`): existing record is immutable — instruct faculty to append `attempt_seq = 2` (retake) or `outcome_revision_seq = 2` (reval/correction) |
| Same `(student, offering, component)` with incremented `attempt_seq >= 2` and `is_retake = TRUE` + `retake_date` | **Legitimate Retake** | **ALLOW** (append new immutable row; keep `attempt_seq = 1` intact) |
| Same `(student, offering)` with new `outcome_type` (`revaluation`, `supplementary`, `improvement`) or higher `outcome_attempt_seq` | **Legitimate Outcome Revision** | **ALLOW** (append row; enforce at most one `is_primary_first_sit = TRUE` per enrollment) |
| Same `(student, semester_label)` with `outcome_revision_seq >= 2` (`revaluation`, `post_supplementary`, `correction`) | **Legitimate Semester Revision** | **ALLOW** (append row; keep `rev = 1`, `is_initial_declaration = TRUE` intact) |
| Duplicate key **within the same uploaded batch** | **Intra-Batch Duplicate** | **BLOCK** all colliding rows (`DUP_INTRA_BATCH_KEY`) showing both row numbers |
| Same `offering_code` or `previous_offering_code` from an earlier committed batch/term | **Cross-Batch Reference** | Resolve via `(institution_id, anonymous_student_id, previous_offering_code)` in DB; warn/block per scope if absent |

---

## 5. Temporal Leakage Prevention

The ingestion pipeline enforces strict separation between:
- **Academic event date:** when the class, exam, submission, or enrollment occurred (`scheduled_date`, `submitted_date`, `period_start_date`, `enrollment_date`).
- **System availability date:** when the information officially became known/published (`graded_date`, `publish_date`, `as_of_date`, `outcome_recorded_date`, `prior_outcomes_as_of_date`).

**Core invariant:** A record is eligible as a prediction feature at cutoff `T` **only if its system availability date is non-null and `<= T`**.

- Missing `graded_date` under `active` mode is governed by `missing_graded_at_policy == "exclude_from_cutoff_snapshot"` (`F-8`).
- `condonation_status == "unknown"` is excluded from `active` feature snapshots (`unknown_condonation_feature_policy == "exclude_from_snapshot"`).
- `Final_Outcomes_TargetOnly`, `Final_Semester_Outcomes`, `Enrollment_Status_Audit`, and `Semester_Status_Audit` are structurally separated from feature sheets/snapshots.
- Relative-grading cohort curve statistics (`cohort_mean`, `cohort_std`, end-term cut scores) are strictly forbidden as features (`M-4`).

---

## 6. Batch Acceptance Policy, Staging & Transactions

### Batch Acceptance Recommendation: **All-or-Nothing Atomic Commit (Initial Default)**
| Policy | Pros | Cons | Verdict |
| :--- | :--- | :--- | :--- |
| **All-or-Nothing (Recommended Default)** | Guarantees referential consistency across sheets (e.g., no `Assessment_Marks` committed without its `Assessment_Components` or `Student_Enrollments`); simple rollback; matches academic audit expectations | One bad row blocks the whole batch until corrected | **Use as initial default** for Excel uploads and multi-row submissions |
| **Partial Accept (Valid Rows Only)** | Higher throughput for noisy legacy CSVs | Risks orphaned references, split cohort counts, confusing partial retries | Defer as an optional **single-sheet draft import** flag only after Phase 1 stabilizes |

### Batch Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> DRAFT_UNSUBMITTED : manual draft saved
    [*] --> RECEIVED : upload or direct validate
    DRAFT_UNSUBMITTED --> VALIDATING : run validation
    DRAFT_UNSUBMITTED --> CANCELLED : faculty cancels
    DRAFT_UNSUBMITTED --> EXPIRED : TTL elapses
    RECEIVED --> PARSING
    PARSING --> PARSE_FAILED
    PARSING --> VALIDATING
    VALIDATING --> VALIDATION_FAILED : blocking_errors > 0
    VALIDATING --> STAGED_READY : blocking_errors == 0
    VALIDATION_FAILED --> SUPERSEDED : corrected upload or re-validate
    VALIDATION_FAILED --> CANCELLED : faculty cancels
    VALIDATION_FAILED --> EXPIRED : TTL elapses
    STAGED_READY --> SUPERSEDED : edited and re-validated
    STAGED_READY --> APPROVED : explicit faculty approval
    STAGED_READY --> CANCELLED : faculty cancels
    STAGED_READY --> EXPIRED : TTL elapses
    APPROVED --> COMMITTING : BEGIN IMMEDIATE
    COMMITTING --> COMMITTED : TX success
    COMMITTING --> COMMIT_FAILED : TX rolled back
    COMMIT_FAILED --> STAGED_READY : retry with same idempotency_key
    COMMIT_FAILED --> CANCELLED : faculty abandons
```

**Draft & staging isolation rule:** Faculty-visible uncommitted states (`DRAFT_UNSUBMITTED`, `VALIDATION_FAILED`, `STAGED_READY`, `COMMIT_FAILED`, `CANCELLED`, `EXPIRED`) and internal operational states (`RECEIVED`, `PARSING`, `PARSE_FAILED`, `VALIDATING`, `SUPERSEDED`, `COMMITTING`) live **exclusively** in ephemeral staging/client storage and **never** enter canonical academic tables. Only `APPROVED` batches completing an atomic `COMMITTED` transaction persist canonical records. See [engineering_manual_entry_spec.md](engineering_manual_entry_spec.md#31-draft-staging--operational-lifecycle-aligned-with-parent-architecture) for editability, cancellation, retry, and expiry rules.

---

## 7. SQLite Initial Database Strategy & PostgreSQL Migration Path

### Why SQLite Is Appropriate Now
- Zero external server overhead for single-institution development and offline validation.
- Supports `PRAGMA foreign_keys = ON`, WAL mode (`PRAGMA journal_mode = WAL`), composite PKs/FKs, partial unique indexes (SQLite 3.8+), JSON1, and atomic `BEGIN IMMEDIATE` transactions.
- Matches the repository's existing local setup — while using a **strictly separate database file**:
  - **Existing OULAD / Legacy DB (DO NOT TOUCH):** `backend/data/academic_risk.db`
  - **Future Engineering DB (Separate):** `backend/data/engineering_college.db` (env override: `ENGINEERING_DB_PATH`)

### SQLite Limitations & Mitigations
| Limitation | Mitigation |
| :--- | :--- |
| Single concurrent writer | WAL mode, `busy_timeout = 5000`, `BEGIN IMMEDIATE` for approval commits, short transactions (validate outside TX, write inside TX) |
| No Row-Level Security (RLS) | Enforce `institution_id` scoping in a mandatory repository layer + composite FKs on every table |
| No `EXCLUDE USING gist` | Enforce deferred `INV-16` (`student_academic_assignments`) via Python validator `validate_assignment_ranges_non_overlapping()` (or trigger) |
| Loose column typing (`TEXT` dates/JSON) | Enforce ISO-8601 strings, typed Python DTOs, and strict validation before DB writes |
| No `ALTER TABLE` flexibility for complex constraints | Use versioned migration scripts (e.g., Alembic with batch mode or numbered SQL files) from day one |

### Conditions Triggering PostgreSQL Migration
1. Onboarding `>= 2` active institutions requiring database-enforced **Row-Level Security (RLS)**.
2. Concurrent multi-faculty bulk uploads or live manual entry causing SQLite lock contention.
3. Enabling deferred `student_academic_assignments` with native `EXCLUDE USING gist`.
4. Regulated production backups, point-in-time recovery, and read replicas.

### Avoiding SQLite Lock-In
- Use SQLAlchemy Core/ORM or parameterized ANSI SQL repository interfaces with **dialect-neutral** types (`VARCHAR`, `INTEGER`, `NUMERIC`, `TEXT` JSON / `JSONB` adapter).
- Never write business validation rules inside SQLite-specific triggers or `rowid` logic.
- Keep `PRAGMA` statements isolated inside the SQLite connection factory only.

---

## 8. Privacy, Security & Access Control

- **Pseudonymization first:** Canonical tables store `anonymous_student_id` (`^[A-Za-z0-9_-]{4,64}$`) only — never student names, roll numbers, emails, phone numbers, photos, or government IDs.
- **PII detection & rejection:** Reject unauthorized columns and flag regex PII matches in free-text fields before staging persistence.
- **Authorized name matching (future):** Names, if ever required for Channel B/C UI convenience, must live strictly in an isolated institutional identity-mapping directory (separate auth scope/encryption), never copied into canonical analytics/ML tables or logs.
- **RBAC & tenant isolation:** Every endpoint derives `institution_id` and authorized `(department_code, offering_code)` scope from the authenticated faculty session — never trusting a client-supplied `institution_id` alone.
- **Raw workbook & staging retention:** Encrypted temp storage with configurable TTL (`institutions.data_retention_days`; staging rows purged after commit or configurable expiry, e.g., 7–30 days). Keep `file_sha256` permanently for duplicate/audit detection even after raw file deletion.
- **Redacted logging:** Log `ingestion_batch_id`, `error_code`, counts, and anonymized token hashes — never raw uploaded cell values containing suspected PII, API keys, or raw future AI prompts.

---

## 9. Source & Provenance Tracking (`data_ingestion_batches` Metadata)

Every persisted record links via `(institution_id, ingestion_batch_id)` to a provenance row containing:

| Field | Excel Upload | Manual Entry | Future AI-Assisted |
| :--- | :---: | :---: | :---: |
| `ingestion_batch_id` (UUID) | Required | Required | Required |
| `source_type` | `EXCEL_UPLOAD` | `MANUAL_ENTRY` | `AI_ASSISTED` |
| `institution_id` | Required | Required | Required |
| `submitted_by_faculty_id` (opaque auth ID) | Required | Required | Required |
| `submitted_at` / `approved_at` (UTC ISO-8601) | Required | Required | Required |
| `file_sha256` (lowercase 64-hex) | Required | `NULL` | `NULL` (or attachment hash) |
| `template_version` | Required (`0.3.1`) | `NULL` | `NULL` |
| `config_version` & `config_checksum_sha256` | Required | Required | Required |
| `deidentification_version` & `ethics_approval_ref` | Required / Opt. | Required / Opt. | Required / Opt. |
| `approval_status` | Required | Required | Required |
| `idempotency_key` | Required | Required | Required |
| `record_revision_or_event_ref` | Per-row | Per-row | Per-row |
| `ai_extraction_provenance_json` *(redacted, no raw PII prompt)* | `NULL` | `NULL` | Required (model/extractor version, confidence flags, ambiguity resolution IDs, confirmation timestamp) |

---

## 10. Companion Documents

- [engineering_excel_ingestion_spec.md](engineering_excel_ingestion_spec.md) — Channel A specification.
- [engineering_manual_entry_spec.md](engineering_manual_entry_spec.md) — Channel B specification.
- [engineering_ai_ingestion_future_design.md](engineering_ai_ingestion_future_design.md) — Channel C future architecture.
- [engineering_ingestion_error_contract.md](engineering_ingestion_error_contract.md) — Shared error contract & examples.
- [engineering_ingestion_architecture_review.md](engineering_ingestion_architecture_review.md) — Compatibility review, gaps, risks, and implementation roadmap.

