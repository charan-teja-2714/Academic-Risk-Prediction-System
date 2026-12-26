# Engineering Academic Data Ingestion — Shared Error Contract

**Parent Architecture:** [engineering_data_ingestion_architecture.md](engineering_data_ingestion_architecture.md)  
**Applies To:** Channel A (`EXCEL_UPLOAD`), Channel B (`MANUAL_ENTRY`), Channel C (`AI_ASSISTED` — future)  
**Consistency Goal:** Every validation failure from any channel returns the **exact same JSON envelope and issue schema**.

---

## 1. Validation Issue Object Schema

| Field | Type | Required | Description |
| :--- | :--- | :---: | :--- |
| `error_code` | `string` | Yes | Stable machine-readable code (`CATEGORY_SPECIFIC_REASON`) |
| `severity` | `"error" \| "warning" \| "info"` | Yes | `"error"` blocks submission; `"warning"` requires review/ack; `"info"` is informational |
| `category` | `string` | Yes | `FILE` · `SHEET` · `SCHEMA` · `CONFIG` · `REFERENCE` · `ACADEMIC` · `DUPLICATE` · `PRIVACY` · `TEMPORAL` · `SYSTEM` |
| `field_path` | `string \| null` | Yes | Dot/JSON path or column name (e.g., `Assessment_Marks.raw_score` or `records[2].raw_score`) |
| `sheet_name` | `string \| null` | Yes | Excel worksheet name (`null` for manual/AI entries) |
| `row_number` | `integer \| null` | Yes | 1-indexed Excel row number (`>= 2` for data rows) or 0/1-indexed grid row (`null` for file/sheet errors) |
| `student_reference` | `string \| null` | Yes | Safe pseudonymized `anonymous_student_id` **only** (never raw name, roll number, email, or phone!) |
| `message` | `string` | Yes | Clear, plain-English faculty-readable explanation (redacted of PII/secrets) |
| `suggested_correction` | `string` | Yes | Concrete actionable step to resolve the issue |
| `blocks_submission` | `boolean` | Yes | `true` iff this issue prevents Stage 12 approval / Stage 13 commit |

### Batch Validation Response Envelope

```json
{
  "ingestion_batch_id": "b7f2c9a1-4e6d-4b88-9e12-8b3d7a104f22",
  "source_type": "EXCEL_UPLOAD",
  "status": "VALIDATION_FAILED",
  "can_submit": false,
  "batch_policy": "all_or_nothing",
  "schema_version": "0.3.0-draft",
  "config_checksum_sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
  "counts": {
    "parsed": 120,
    "structurally_valid": 116,
    "academically_valid": 114,
    "faculty_approved": 0,
    "persisted": 0,
    "blocking_errors": 4,
    "warnings": 2,
    "skipped_identical": 0
  },
  "issues": [ /* ValidationIssue[] */ ],
  "issues_truncated": false,
  "total_issue_count": 6
}
```

---

## 2. Canonical Error Code Catalog

| Category | Error Code | Default Severity | Blocks? | Covers |
| :--- | :--- | :---: | :---: | :--- |
| **File** | `FILE_UNSUPPORTED_TYPE` | `error` | Yes | Wrong extension / invalid OOXML ZIP |
| **File** | `FILE_SIZE_OR_ZIP_LIMIT` | `error` | Yes | Exceeds max upload size or zip-bomb ratio |
| **File** | `FILE_UNSAFE_CONTENT` | `error` | Yes | Macros (`vbaProject`), OLE objects, external links, bad XML |
| **File** | `FILE_FORMULAS_NOT_ALLOWED` | `error` | Yes | Formula cell (`=...`) found in uploaded data sheet |
| **File** | `FILE_TEMPLATE_UNRECOGNIZED` | `error` | Yes | Missing/unknown `template_version` or unrecognized sheet signature |
| **File** | `FILE_MIXED_SCOPE` | `error` | Yes | Subject-level and semester-level sheets mixed in one file |
| **Sheet** | `SHEET_MISSING` | `error` | Yes | Required sheet absent |
| **Sheet** | `SHEET_UNEXPECTED` | `error` | Yes | Extra unrecognized sheet (e.g., possible scratch tab with PII) |
| **Sheet** | `SHEET_EMPTY_OPTIONAL` | `warning` | No | Optional audit/outcome sheet contains headers only |
| **Schema** | `COLUMN_MISSING` | `error` | Yes | Required header column missing |
| **Schema** | `COLUMN_UNEXPECTED` | `error` | Yes | Extra or renamed header column |
| **Schema** | `SCHEMA_REQUIRED_FIELD_MISSING` | `error` | Yes | Required cell/field is blank or `null` |
| **Schema** | `SCHEMA_CONDITIONAL_REQUIRED` | `error` | Yes | Conditional field missing (e.g., `retake_date` when `is_retake=TRUE`, `raw_score` when `scored`) |
| **Schema** | `SCHEMA_INVALID_ENUM` | `error` | Yes | Value not in active allowed enum set |
| **Schema** | `SCHEMA_INVALID_FORMAT` | `error` | Yes | Regex mismatch (`anonymous_student_id`, code pattern) or bad boolean |
| **Schema** | `SCHEMA_INVALID_DATE` | `error` | Yes | Non-calendar date (`2026-02-30`), invalid string, ambiguous locale format |
| **Schema** | `SCHEMA_VALUE_OUT_OF_RANGE` | `error` | Yes | Negative marks, `max_score_at_entry <= 0`, attendance `> 100%`, GPA `> scale_max` |
| **Config** | `CFG_TENANT_MISMATCH` | `error` | Yes | `institution_code` does not match authenticated faculty tenant (HTTP `403`) |
| **Config** | `CFG_DRAFT_NOT_ALLOWED_ACTIVE` | `error` | Yes | `draft` regulation config used for `active` ingestion |
| **Config** | `CFG_VALIDATION_FAILED` | `error` | Yes | Regulation JSON fails `validate_institution_config()` |
| **Config** | `CFG_CHECKSUM_MISMATCH` | `error` | Yes | `config_checksum_sha256` differs from stored regulation checksum |
| **Config** | `CFG_UNKNOWN_CHECKPOINT` | `error` | Yes | `checkpoint_code` not defined in active regulation config |
| **Reference** | `REF_COMPOSITE_FK_NOT_FOUND` | `error` | Yes | Missing parent `(anonymous_student_id, offering_code)` or offering |
| **Reference** | `REF_COMPONENT_OFFERING_MISMATCH` | `error` | Yes | `(offering_code, component_code)` does not exist in `Assessment_Components` |
| **Reference** | `REF_PREVIOUS_OFFERING_NOT_FOUND` | `warning` / `error` | Config | `previous_offering_code` not found in historical committed batches |
| **Academic** | `ACAD_SCORE_EXCEEDS_MAX` | `error` | Yes | `raw_score > max_score_at_entry` |
| **Academic** | `ACAD_MAX_SCORE_MISMATCH` | `error` | Yes | Submitted `max_score_at_entry` (from Excel, manual entry, or future AI extraction) differs from the component's active configured `max_score` on `assessment_components` without an approved component-level override. Suggested correction: align `max_score_at_entry` with the configured component maximum or update/override the component configuration through authorized workflow before resubmitting. |
| **Academic** | `ACAD_SCORE_ON_NON_SCORED_STATUS` | `error` | Yes | Non-null `raw_score` supplied when `attempt_status != "scored"` |
| **Academic** | `ACAD_ATTENDANCE_INCONSISTENT` | `error` | Yes | `attended > conducted` or `approved_leave > conducted - attended` |
| **Academic** | `ACAD_WEIGHT_SUM_INVALID` | `error` | Yes | Internal + external weights != `100` (or `!= 0` for `audit`) |
| **Academic** | `ACAD_CREDITS_EXCEED_REGISTERED` | `error` | Yes | `credits_earned > credits_registered` |
| **Academic** | `ACAD_COMPONENT_COUNTS_MISMATCH` | `error` | Yes | `scored + absent + pending > due` on `Semester_Snapshot_Inputs` |
| **Duplicate** | `DUP_BATCH_ALREADY_COMMITTED` | `error` | Yes | Identical file SHA-256 already committed for tenant/scope (HTTP `409`) |
| **Duplicate** | `DUP_INTRA_BATCH_KEY` | `error` | Yes | Duplicate natural key within the same upload/grid |
| **Duplicate** | `DUP_IMMUTABLE_CONFLICT` | `error` | Yes | Attempt to overwrite existing `attempt_seq` / `outcome_revision_seq` with different values |
| **Duplicate** | `DUP_SKIPPED_IDENTICAL` | `warning` | No | Exact same natural key and identical values already persisted (no-op) |
| **Duplicate** | `DUP_SINGLE_PRIMARY_VIOLATION` | `error` | Yes | More than one `is_primary_first_sit=TRUE` or `is_initial_declaration=TRUE` |
| **Privacy** | `PRIV_PII_COLUMN_FORBIDDEN` | `error` | Yes | Forbidden PII column header detected (e.g., `student_name`, `email`, `roll_no`) |
| **Privacy** | `PRIV_PII_DETECTED` | `error` | Yes | Email/phone/ID pattern detected in free-text field or ID token |
| **Temporal** | `TEMP_REVERSED_DATE_RANGE` | `error` | Yes | `period_start > as_of`, `scheduled > publish`, `submitted > graded` |
| **Temporal** | `TEMP_POST_CUTOFF_LEAKAGE` | `error` | Yes | `graded_date > cutoff_date`, `as_of_date > cutoff_date`, or `prior_outcomes_as_of_date > cutoff_date` |
| **Temporal** | `TEMP_MISSING_GRADED_AT_EXCLUDED` | `warning` | No | Row lacks `graded_date`; excluded from active cutoff snapshot (`F-8`) |
| **Temporal** | `TEMP_UNKNOWN_CONDONATION_EXCLUDED` | `warning` | No | `condonation_status == "unknown"`; excluded from active snapshot (`F-8`) |
| **System** | `SYS_TX_ROLLBACK` | `error` | Yes | Unexpected DB constraint or write failure; entire transaction rolled back |

> Note: Severity for `REF_PREVIOUS_OFFERING_NOT_FOUND` may be `warning` when historical earlier-batch data has not yet been imported, and `error` when institutional policy mandates complete lineage.

---

## 3. Example 1 — Excel Upload Validation Response

```json
{
  "ingestion_batch_id": "2c8d1f77-8a1e-49d0-b122-9f44d0c5a101",
  "source_type": "EXCEL_UPLOAD",
  "status": "VALIDATION_FAILED",
  "can_submit": false,
  "batch_policy": "all_or_nothing",
  "schema_version": "0.3.0-draft",
  "config_checksum_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "counts": {
    "parsed": 64,
    "structurally_valid": 62,
    "academically_valid": 61,
    "faculty_approved": 0,
    "persisted": 0,
    "blocking_errors": 3,
    "warnings": 1,
    "skipped_identical": 0
  },
  "issues": [
    {
      "error_code": "REF_COMPONENT_OFFERING_MISMATCH",
      "severity": "error",
      "category": "REFERENCE",
      "field_path": "Assessment_Marks.component_code",
      "sheet_name": "Assessment_Marks",
      "row_number": 14,
      "student_reference": "ANON_0012",
      "message": "Component 'LAB_02' does not exist for offering 'OFFER_DBMS_A'.",
      "suggested_correction": "Verify offering_code and component_code against the Assessment_Components sheet.",
      "blocks_submission": true
    },
    {
      "error_code": "TEMP_POST_CUTOFF_LEAKAGE",
      "severity": "error",
      "category": "TEMPORAL",
      "field_path": "Attendance_Snapshots.as_of_date",
      "sheet_name": "Attendance_Snapshots",
      "row_number": 9,
      "student_reference": "ANON_0007",
      "message": "Attendance snapshot as_of_date (2026-10-12) is after Metadata cutoff_date (2026-09-30).",
      "suggested_correction": "Export an attendance snapshot closed on or before 2026-09-30, or switch export_mode to 'multi_checkpoint'.",
      "blocks_submission": true
    },
    {
      "error_code": "PRIV_PII_DETECTED",
      "severity": "error",
      "category": "PRIVACY",
      "field_path": "Student_Enrollments.anonymous_student_id",
      "sheet_name": "Student_Enrollments",
      "row_number": 22,
      "student_reference": null,
      "message": "Student identifier appears to contain a prohibited email address.",
      "suggested_correction": "Replace the value with a pseudonymized anonymous_student_id token before re-uploading.",
      "blocks_submission": true
    },
    {
      "error_code": "TEMP_MISSING_GRADED_AT_EXCLUDED",
      "severity": "warning",
      "category": "TEMPORAL",
      "field_path": "Assessment_Marks.graded_date",
      "sheet_name": "Assessment_Marks",
      "row_number": 31,
      "student_reference": "ANON_0029",
      "message": "graded_date is blank; under 'exclude_from_cutoff_snapshot', this mark cannot be used in active ML cutoff snapshots.",
      "suggested_correction": "Supply the verified grading date if known, or acknowledge that this mark will be excluded from snapshot features.",
      "blocks_submission": false
    }
  ],
  "issues_truncated": false,
  "total_issue_count": 4
}
```

---

## 4. Example 2 — Manual Entry Grid Validation Response

```json
{
  "ingestion_batch_id": "9f10b3a4-3321-4c77-8e52-77ab1d900f15",
  "source_type": "MANUAL_ENTRY",
  "status": "VALIDATION_FAILED",
  "can_submit": false,
  "batch_policy": "all_or_nothing",
  "schema_version": "0.3.0-draft",
  "config_checksum_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "counts": {
    "parsed": 3,
    "structurally_valid": 2,
    "academically_valid": 1,
    "faculty_approved": 0,
    "persisted": 0,
    "blocking_errors": 2,
    "warnings": 0,
    "skipped_identical": 0
  },
  "issues": [
    {
      "error_code": "ACAD_SCORE_EXCEEDS_MAX",
      "severity": "error",
      "category": "ACADEMIC",
      "field_path": "records[0].raw_score",
      "sheet_name": null,
      "row_number": 1,
      "student_reference": "ANON_0104",
      "message": "raw_score (28) exceeds max_score_at_entry (25).",
      "suggested_correction": "Enter a score between 0 and 25, or correct max_score_at_entry if the component configuration changed.",
      "blocks_submission": true
    },
    {
      "error_code": "DUP_IMMUTABLE_CONFLICT",
      "severity": "error",
      "category": "DUPLICATE",
      "field_path": "records[1].attempt_seq",
      "sheet_name": null,
      "row_number": 2,
      "student_reference": "ANON_0109",
      "message": "An initial attempt (attempt_seq=1) already exists for offering 'OFFER_DBMS_A' and component 'IA1' with a different score.",
      "suggested_correction": "Do not overwrite Attempt 1. Use 'Record Retake / Makeup Attempt' with attempt_seq=2 and a retake_date.",
      "blocks_submission": true
    }
  ],
  "issues_truncated": false,
  "total_issue_count": 2
}
```

---

## 5. Safe Error Reporting & Log Redaction Rules

- **Never echo raw PII values** in `message`, `student_reference`, or server logs (`PRIV_PII_DETECTED` sets `student_reference: null`!).
- **Never expose SQL tracebacks, file paths, or secret env vars** in API responses (`SYS_TX_ROLLBACK` returns an opaque `ingestion_batch_id` correlation key for admin debugging).
- **Large uploads:** Cap inline JSON `issues` array (e.g., first `500` issues with `issues_truncated: true` and `total_issue_count`), and provide full downloadable error workbook/JSON.

