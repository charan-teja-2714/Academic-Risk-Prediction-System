# Channel B — Structured Manual Entry Specification

**Parent Architecture:** [engineering_data_ingestion_architecture.md](engineering_data_ingestion_architecture.md)  
**Shared Validation Pipeline:** Stages 1–15 (identical to Excel Upload — zero relaxed rules!)  
**Shared Error Contract:** [engineering_ingestion_error_contract.md](engineering_ingestion_error_contract.md)  
**Configuration Source:** `academic_regulations.config_json` validated via [config_validator.py](../backend/src/data/engineering_college/config_validator.py)

---

## 1. Objective & Scope

Allow authorized faculty members to enter or update engineering-college academic records directly in the web application — **without downloading Excel** — while guaranteeing 100% parity with the canonical schema (`v0.3.0-draft`), institution configuration rules, immutable history rules, and backend validation pipeline.

Supports two entry modes sharing one canonical payload format:
1. **Single-Student Entry:** Focused form for adding one assessment attempt, attendance snapshot, status event, or outcome revision.
2. **Bulk Editable Table / Grid:** Spreadsheet-like browser grid for entering marks, assignments, quizzes, labs, or attendance across a full section/student group in one submission batch.

> **No Hardcoded University Rules:** Dropdowns, score caps, attendance scopes, assessment categories, and conditional fields render dynamically from the selected institution's validated `academic_regulations.config_json` and `course_offerings` / `assessment_components` metadata.

---

## 2. Guided 10-Step Faculty Workflow

| Step | UI Action | Dynamic Data Source / Constraint |
| :-: | :--- | :--- |
| **1** | Select **Institution & Academic Year** | Pre-scoped to authenticated faculty's authorized `institution_id`; active `academic_years` only |
| **2** | Select **Programme, Department & Semester** | Scoped to faculty RBAC permissions; shows active `regulation_code` + `config_mode` badge (warns if `draft`) |
| **3** | Select **Context Scope** | Choose `Subject-Level` (`course_offering`) or `Semester-Level` (`semester` + `checkpoint_code`) |
| **4** | Select **Student or Student Group** | Load authorized enrolled `anonymous_student_id` roster for that offering/term (single or section grid) |
| **5** | Select **Assessment Component / Record Type** | Load `assessment_components` for the chosen offering only (`marks`, `attendance`, `status_event`, `final_outcome`) |
| **6** | Enter **Marks & Maximum Marks** | Pre-populate active `max_score_at_entry` from component (locked or overrideable with justification); keep blank when status != `scored` |
| **7** | Record **Attendance** *(where applicable)* | Choose `attendance_scope` (`classroom_theory`/`laboratory`/`tutorial`/`combined`), `period_start_date`, `as_of_date`, `classes_conducted`, `classes_attended`, `classes_approved_leave`, `condonation_status`, `attendance_data_status` |
| **8** | Record **Assignment / Quiz / Lab Performance** | Dynamically surfaced from components whose `category` matches `assignment`, `quiz`, `lab`, `practical`, `project`, `viva`, etc. |
| **9** | Record **Academic Statuses & Event Metadata** | `attempt_status`, `is_retake` + `retake_date`, `enrollment_status` / `semester_status` (audit-only tab), `submitted_date`, `graded_date` |
| **10** | **Review, Validate & Submit** | Server executes Stages 1–11 -> displays preview & row/field errors -> faculty explicitly approves (Stage 12) -> atomic commit (Stage 13) |

---

## 3. Dynamic Form Rendering Contract

Rather than hardcoding forms for IA1/IA2/Lab, the UI fetches a **form descriptor** assembled from the database + active regulation `config_json`:

```json
{
  "institution_id": "uuid",
  "regulation_code": "REG_EXAMPLE",
  "config_mode": "active",
  "config_checksum_sha256": "<64 lowercase hex>",
  "offering_code": "OFFER_CODE_01",
  "entry_type": "assessment_marks",
  "fields": [
    { "name": "anonymous_student_id", "type": "select_enrolled", "required": true },
    { "name": "component_code", "type": "select_component", "required": true },
    { "name": "attempt_seq", "type": "integer", "min": 1, "required": true },
    { "name": "attempt_status", "type": "enum", "allowed_values": ["scored", "absent", "exempt", "pending_grading", "not_yet_conducted", "missing_unrecorded"], "required": true },
    { "name": "raw_score", "type": "decimal", "min": 0, "max_from_field": "max_score_at_entry", "required_if": "attempt_status == 'scored'" },
    { "name": "max_score_at_entry", "type": "decimal", "min": 0.01, "default_from_component": true, "nullable_only_for_audit": true },
    { "name": "is_retake", "type": "boolean", "required": true },
    { "name": "retake_date", "type": "date", "required_if": "is_retake == true" },
    { "name": "submitted_date", "type": "date", "required": false },
    { "name": "graded_date", "type": "date", "required_for_active_snapshot": true }
  ]
}
```

> **`attempt_seq` Upper Bound Note:** Do **not** hardcode an arbitrary universal maximum (e.g., `20`) or placeholder descriptor flag in `attempt_seq`. Enforce `attempt_seq >= 1` per canonical schema `v0.3.0-draft`, plus any explicitly documented institutional restriction.

### Bulk Editable Grid Workflow (No Separate Validation or Persistence Path)
1. **Select offering** (within faculty's authorized `offering:access` scope).
2. **Select assessment component** (loaded from that offering's `assessment_components`).
3. **Load authorized student roster** (pseudonymized `anonymous_student_id` tokens via `roster:read`).
4. **Enter marks in editable grid** (pre-filled component `max_score_at_entry`; non-scored statuses keep `raw_score` blank).
5. **Clipboard paste & keyboard navigation** (multi-cell paste, `Tab`/`Enter`/arrow navigation).
6. **Immediate UI feedback** (client-side advisory highlights for type/range/blank issues; **never** authoritative).
7. **Run complete backend validation** (`POST /api/engineering/ingestion/manual/validate` -> Stages 1–11).
8. **Preview & explicit faculty approval** (review row counts, warnings, and errors; approve with `idempotency_key`).
9. **Persist through the common ingestion pipeline** (Stage 13 atomic commit to `engineering_college.db`).

> The grid **must not** introduce a separate backend validation engine or direct persistence endpoint.

### UI Guardrails (UX Aids Only — Always Re-Validated Server-Side)
- Changing `attempt_status` to `absent`, `exempt`, `pending_grading`, `not_yet_conducted`, or `missing_unrecorded` **clears and disables `raw_score`** (prevents accidental `0` entries).
- Changing `is_retake` to `TRUE` automatically exposes required `retake_date` and prompts for `attempt_seq >= 2` rather than overwriting `attempt_seq = 1`.
- Target-only outcome forms (`final_subject_outcomes`, `final_semester_outcomes`) live on a **visually distinct tab** (requiring `exam_outcomes:manage`) and never appear inside in-progress marks/attendance grids.
- Unsubmitted edits save only as `DRAFT_UNSUBMITTED` (never written to canonical academic tables).

## 3.1 Draft, Staging & Operational Lifecycle (Aligned with Parent Architecture)

| State | Visibility | Meaning | Editable? | Cancellable? | Valid Transitions / Expiry / Retry |
| :--- | :---: | :--- | :---: | :---: | :--- |
| **`DRAFT_UNSUBMITTED`** | Faculty-visible | Work-in-progress manual form/grid saved before validation | **Yes** (resume anytime) | **Yes** | → `VALIDATING` (run validation); → `CANCELLED` (user cancel); → `EXPIRED` (TTL elapses without activity) |
| **`VALIDATION_FAILED`** | Faculty-visible | Stages 1–11 completed with `>= 1` blocking error | Via correction / re-validate | **Yes** | → `SUPERSEDED` (corrected submission re-validated); → `CANCELLED` (user cancel); → `EXPIRED` (staging TTL elapses) |
| **`STAGED_READY`** | Faculty-visible | Stages 1–11 passed with `0` blocking errors (warnings allowed) | Via re-validate | **Yes** | → `APPROVED` (explicit faculty approval + `idempotency_key`); → `SUPERSEDED` (edited & re-validated); → `CANCELLED` (user cancel); → `EXPIRED` (staging TTL elapses) |
| **`APPROVED`** | Faculty-visible | Faculty explicitly approved staged snapshot | **No** | **No** | → `COMMITTING` (immediate atomic TX dispatch) |
| **`COMMITTING`** | Internal operational *(shown as "Submitting…")* | Active `BEGIN IMMEDIATE` DB transaction in progress | **No** | **No** | → `COMMITTED` (TX success); → `COMMIT_FAILED` (TX rolled back on error) |
| **`COMMITTED`** | Faculty-visible | Atomically persisted into canonical `engineering_college.db` tables | **No** (immutable) | **No** | Terminal; future changes require a **new** batch appending `attempt_seq >= 2` or `outcome_revision_seq >= 2` |
| **`COMMIT_FAILED`** | Faculty-visible *(technical details redacted)* | Persistence transaction rolled back; zero canonical rows written | **No** | **Yes** (if abandoned) | → `STAGED_READY` (safe retry with same `idempotency_key`); → `CANCELLED` (user abandons failed commit) |
| **`SUPERSEDED`** | Internal operational *(audit history)* | Replaced by a newer validation run / corrected upload | **No** | **No** | Terminal; retained for audit traceability, purged per staging TTL |
| **`CANCELLED`** | Faculty-visible | Explicitly cancelled by faculty prior to commit | **No** | **No** | Terminal; staged rows purged per TTL; audit metadata retained without canonical data |
| **`EXPIRED`** | Faculty-visible *(when viewing history)* | Abandoned draft/staged batch passed configured TTL without commit | **No** | **No** | Terminal; staged rows purged automatically; faculty starts a new draft/upload to continue |

> **Why uncommitted states never become canonical records:** Canonical MVP tables represent **validated, approved, atomically committed academic history** only. Keeping `DRAFT_UNSUBMITTED`, `VALIDATION_FAILED`, `STAGED_READY`, `COMMIT_FAILED`, `SUPERSEDED`, `CANCELLED`, and `EXPIRED` strictly outside canonical tables prevents incomplete, invalid, or abandoned data from polluting analytics, audit histories, or future ML training sets.

---

## 4. Validation Behavior (Identical to Excel Upload)

Every manual submission serializes to the **same canonical DTO schema** and hits Stages 4–10 of the common pipeline:

| Condition | Backend Behavior | Blocking? |
| :--- | :--- | :---: |
| Marks exceeding maximum (`raw_score > max_score_at_entry`) or `< 0` | Reject with `ACAD_SCORE_EXCEEDS_MAX` / `SCHEMA_VALUE_OUT_OF_RANGE` pointing to exact grid row & field | Yes |
| `max_score_at_entry <= 0` (non-audit) | Reject (`SCHEMA_VALUE_OUT_OF_RANGE`) | Yes |
| Invalid or missing student (`anonymous_student_id` not enrolled in offering) | Reject (`REF_COMPOSITE_FK_NOT_FOUND`) | Yes |
| Incorrect assessment component (belongs to a different offering) | Reject (`REF_COMPONENT_OFFERING_MISMATCH`) | Yes |
| Duplicate assessment attempt (`attempt_seq` already exists with different values) | Reject (`DUP_IMMUTABLE_CONFLICT`); suggest creating retake (`attempt_seq + 1`) | Yes |
| Invalid dates (`2026-02-30`, `period_start > as_of`, `submitted > graded`, `retake_date` missing when `is_retake=TRUE`) | Reject (`SCHEMA_INVALID_DATE` / `TEMP_REVERSED_DATE_RANGE` / `SCHEMA_CONDITIONAL_REQUIRED`) | Yes |
| Incompatible academic config (`draft` config in `active` mode, stale `config_checksum_sha256`, unknown `checkpoint_code`) | Reject (`CFG_DRAFT_NOT_ALLOWED_ACTIVE` / `CFG_CHECKSUM_MISMATCH` / `CFG_UNKNOWN_CHECKPOINT`) | Yes |
| Missing required fields | Reject (`SCHEMA_REQUIRED_FIELD_MISSING`) | Yes |
| Invalid attendance (`classes_attended > classes_conducted`, `classes_approved_leave > conducted - attended`, `> 100%`, blank `condonation_status`) | Reject (`ACAD_ATTENDANCE_INCONSISTENT` / `SCHEMA_VALUE_OUT_OF_RANGE` / `SCHEMA_REQUIRED_FIELD_MISSING`) | Yes |
| Retake / revaluation / supplementary revision | **Allow** only as a **new immutable row** (`attempt_seq >= 2` or `outcome_revision_seq >= 2`); reject overwriting `attempt_seq = 1` or `is_primary_first_sit = TRUE` | Conditional |
| Attempted PII entry in free-text note or student ID field | Reject (`PRIV_PII_DETECTED`) | Yes |
| Duplicate form click / network retry with same `idempotency_key` | Return original `COMMITTED` result (zero duplicate rows) | Safe No-Op |

---

## 5. Revisions, Retakes & Audit Flow

- When a faculty member opens an existing student-component record that already has `attempt_seq = 1`, the UI renders Attempt 1 as **read-only history** and offers an explicit **"Record Retake / Makeup Attempt (Attempt 2)"** action rather than an overwrite button.
- Similarly, final outcome screens display `initial_regular` / `rev = 1` as **immutable** and provide explicit actions for `revaluation`, `supplementary` / `post_supplementary`, `improvement`, or `correction` revisions.
- Every approved manual batch sets `source_type = "MANUAL_ENTRY"`, `template_version = NULL`, `file_sha256 = NULL`, `submitted_by_faculty_id`, `config_checksum_sha256`, and `idempotency_key`.

---

## 6. Two-Phase Preview & Commit Endpoints (Conceptual Contract — Not Implemented)

- `GET  /api/engineering/ingestion/manual/form-descriptor` — returns dynamic config-driven field definitions (no OULAD fields).
- `POST /api/engineering/ingestion/manual/validate` — runs Stages 1–11 (dry-run + staging), returns `staging_batch_id` + `ValidationIssue[]`.
- `POST /api/engineering/ingestion/batches/{batch_id}/approve` — runs Stages 12–15 atomically using `idempotency_key`.
- `DELETE /api/engineering/ingestion/batches/{batch_id}` — cancels any eligible uncommitted batch/draft where server-side staging is used (`DRAFT_UNSUBMITTED`, `VALIDATION_FAILED`, `STAGED_READY`, or abandoned `COMMIT_FAILED`). Returns HTTP `409` for `APPROVED`, `COMMITTING`, `COMMITTED`, `SUPERSEDED`, `CANCELLED`, or `EXPIRED`.

> Note: None of these endpoints are implemented in Task 8. All existing `/api/engineering/*/predict` routes remain HTTP `503 MODEL_NOT_VALIDATED`.

