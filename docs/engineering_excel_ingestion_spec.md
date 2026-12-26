# Channel A — Excel Workbook Ingestion Specification (v0.3.1)

**Parent Architecture:** [engineering_data_ingestion_architecture.md](engineering_data_ingestion_architecture.md)  
**Supported Templates:**
- `templates/engineering_college/Subject_Level_Historical_Template_v0.3.1.xlsx` (`11` sheets, `8` data sheets)
- `templates/engineering_college/Semester_Level_Historical_Template_v0.3.1.xlsx` (`6` sheets, `3` data sheets)  
**Schema Baseline:** `0.3.0-draft` (zero changes to template or schema files in this task)  
**Shared Error Contract:** [engineering_ingestion_error_contract.md](engineering_ingestion_error_contract.md)

> **Core Principle:** Excel dropdowns, serial date bounds, and alert popups in `v0.3.1` are a **user-experience aid only**. As proven by `test_adversarial_pasted_values_still_require_backend_validation`, pasted or programmatically exported data bypasses Excel rules entirely. Backend ingestion must **independently enforce every rule below**.

---

## 1. End-to-End Faculty Workflow

1. **Download template** (generic `v0.3.1` or institution-config-populated copy generated via `scripts/generate_engineering_templates.py --config ...`).
2. **Populate records** offline (`Metadata` first, then data sheets in tab order; leave unavailable optional cells blank).
3. **Upload workbook** (`.xlsx`, max configurable size e.g., `15 MB`, authenticated faculty session).
4. **Receive validation report** (file, sheet, row, field, cross-sheet, privacy, and leakage issues; record counts by state).
5. **Review warnings & errors** in the UI or download an annotated error report workbook/JSON.
6. **Correct invalid rows** offline and re-upload (creates a new validation run linking to the superseded batch) **or** edit staged cells in a future UI correction mode.
7. **Approve & submit** once blocking error count is `0` -> atomic commit into `engineering_college.db`.

---

## 2. Workbook Identification & Security Checks (Stages 1–2)

| Check | Rule | Error Code on Failure |
| :--- | :--- | :--- |
| File extension & magic bytes | Must be `.xlsx` (valid ZIP/OOXML archive); reject `.xls`, `.xlsm`, `.csv`, renamed executables | `FILE_UNSUPPORTED_TYPE` |
| Size & decompression bomb guard | Reject files exceeding configured max bytes (`15 MB` default) or excessive uncompressed XML ratio (`> 100x` / zip bomb protection) | `FILE_SIZE_OR_ZIP_LIMIT` |
| Active content / macro rejection | Reject any archive containing `vbaProject`, macros, embedded OLE objects, external links (`externalLink`), or untrusted XML entities (parse XML with `defusedxml`) | `FILE_UNSAFE_CONTENT` |
| Formula policy | Default **reject formulas** (`=...`) in data cells or require explicit static values (`data_only=True` mismatch -> block) to prevent cached stale/tampered values | `FILE_FORMULAS_NOT_ALLOWED` |
| Checksum calculation | Compute lowercase SHA-256 of raw upload bytes; check `data_ingestion_batches` for prior `COMMITTED` match | `DUP_BATCH_ALREADY_COMMITTED` |
| Template scope & version detection | Inspect sheet signature + `Metadata.template_version` + `Metadata.schema_version`: accept `0.3.1` (and explicitly flag `0.3.0` as deprecated-compatible if enabled); reject mixed subject+semester sheets or unknown templates | `FILE_TEMPLATE_UNRECOGNIZED` / `FILE_MIXED_SCOPE` |

---

## 3. Sheet & Column Validation (Stages 3–4)

### Expected Sheet Signatures

- **Subject-Level (`Subject_Level_Historical_Template_v0.3.1.xlsx`):**
  `Instructions`, `Metadata`, `Subjects_Offerings` (18 cols), `Assessment_Components` (16 cols), `Student_Enrollments` (16 cols), `Attendance_Snapshots` (12 cols), `Assessment_Marks` (12 cols), `Enrollment_Status_Audit` (5 cols), `Semester_Status_Audit` (5 cols), `Final_Outcomes_TargetOnly` (16 cols), `_AllowedValues` *(hidden; ignored as data)*.
- **Semester-Level (`Semester_Level_Historical_Template_v0.3.1.xlsx`):**
  `Instructions`, `Metadata`, `Semester_Snapshot_Inputs` (43 cols), `Semester_Status_Audit` (5 cols), `Final_Semester_Outcomes` (16 cols), `_AllowedValues` *(hidden; ignored as data)*.

### Header Rules
- Row 1 headers must match exact canonical column names (case-sensitive after stripping leading/trailing whitespace).
- **Missing required sheet** -> `SHEET_MISSING` (blocking).
- **Unexpected extra sheet** (e.g., faculty scratch tab containing PII) -> `SHEET_UNEXPECTED` (blocking by default; warn only if explicitly empty).
- **Missing column** -> `COLUMN_MISSING` (blocking).
- **Extra/renamed column** -> `COLUMN_UNEXPECTED` (blocking; checked against PII blacklist first!).
- **Empty data sheet** (headers only, 0 data rows): allowed for optional event/audit sheets (`Enrollment_Status_Audit`, `Semester_Status_Audit`, `Final_Outcomes_TargetOnly` during mid-term ingestion); warning emitted.

### Normalization Rules (Never Invent Zeros!)
- Completely blank rows (`all cells None/""`) are skipped and counted as `blank_rows_skipped`.
- `""`, `" "`, `"NA"`, `"N/A"`, `"null"`, `"-"` -> normalized to `None` **only** where configured, emitting a normalization warning (strict default: keep exact blank as `None`; reject arbitrary placeholder strings like `"TBD"` or `"?"`).
- **Booleans:** accept native Excel `bool` (`True`/`False`) or exact case-insensitive `"TRUE"`/`"FALSE"`; reject `"MAYBE"`, `"1"/"0"`, `"Y"/"N"`.
- **Dates:** accept native Excel `datetime`/`date` (using workbook 1900/1904 epoch) or strict ISO-8601 `"YYYY-MM-DD"`; reject `"2026-02-30"`, `"NOT-A-DATE"`, and ambiguous locale strings (`"03/04/2026"`).
- **Codes & IDs:** strip surrounding whitespace; enforce exact regex (`^[A-Z0-9_-]{2,32}$` for codes, `^[A-Za-z0-9_-]{4,64}$` for `anonymous_student_id`).

---

## 4. Institution Configuration Compatibility (Stage 5)

1. Match `Metadata.institution_code` against authenticated faculty's authorized `institution_id` (mismatch -> `CFG_TENANT_MISMATCH`, HTTP `403`).
2. Load `academic_regulations` matching `Metadata.regulation_code` (or row-level `applicable_regulation_code` / `regulation_code`) and verify it passes `validate_institution_config()` (`config_validator.py`).
3. Verify `config_checksum_sha256` matches stored active regulation checksum (drift -> `CFG_CHECKSUM_MISMATCH`).
4. For `active` historical snapshots: reject `config_mode == "draft"` (`CFG_DRAFT_NOT_ALLOWED_ACTIVE`) and require `Metadata.missing_graded_at_policy == "exclude_from_cutoff_snapshot"`.
5. Validate every `subject_type`, `checkpoint_code`, `attendance_data_status`, `condonation_status`, `attempt_status`, `scale_type`, and `term_type` against the **institution's active config**, not just the generic default `_AllowedValues` sheet.

---

## 5. Cross-Sheet, Cross-Batch & Academic Rule Validation (Stages 6–8)

### Subject-Level Workbook Rules
- `Subjects_Offerings`: `UNIQUE(offering_code)`; `internal_weight_pct + external_weight_pct == 100` (`0` for `audit`).
- `Assessment_Components`: `UNIQUE(offering_code, component_code)`; FK `offering_code -> Subjects_Offerings`; `is_external_final=TRUE => weight_within_internal_pct == 0`; `best_k_of_n` / `drop_lowest` require `best_of_group` (and `1 <= best_k <= group_size`); `max_score` blank allowed **only** for ungraded audit.
- `Student_Enrollments`: `UNIQUE(anonymous_student_id, offering_code)`; FK `offering_code -> Subjects_Offerings`; optional `previous_offering_code` validated against historical committed batches for `(institution_id, anonymous_student_id, previous_offering_code)`; zero attendance/outcome columns allowed.
- `Attendance_Snapshots`: `UNIQUE(anonymous_student_id, offering_code, attendance_scope, as_of_date, condonation_status)`; composite FK `(anonymous_student_id, offering_code) -> Student_Enrollments`; `classes_attended <= classes_conducted`; `classes_approved_leave <= conducted - attended`; `condonation_status` required non-null (`unknown` blocked from active feature snapshots).
- `Assessment_Marks`: `UNIQUE(anonymous_student_id, offering_code, component_code, attempt_seq)`; **two offering-scoped composite FKs**: `(anonymous_student_id, offering_code) -> Student_Enrollments` AND `(offering_code, component_code) -> Assessment_Components`; `is_initial_attempt=TRUE` implies `attempt_seq == 1` and `is_retake == FALSE`; `is_retake=TRUE` requires `retake_date`; `raw_score` non-null iff `attempt_status == "scored"`; `0 <= raw_score <= max_score_at_entry`; `max_score_at_entry > 0` (blank only for ungraded audit).
- `Enrollment_Status_Audit` / `Semester_Status_Audit`: append-only cohort-filter logs (never mapped to feature tables).
- `Final_Outcomes_TargetOnly`: `UNIQUE(anonymous_student_id, offering_code, outcome_type, outcome_attempt_seq)`; composite FK -> `Student_Enrollments`; at most one `is_primary_first_sit=TRUE` per enrollment and only when `outcome_type == "initial_regular"`; `grade_point <= scale_max`.

### Semester-Level Workbook Rules
- `Semester_Snapshot_Inputs`: `UNIQUE(anonymous_student_id, semester_label, cutoff_checkpoint_code)`; `prior_sgpa_last_term` / `prior_cgpa <= Metadata.scale_max`; `scored + absent + pending <= due` (when all non-null); `exempt` excluded from denominator; zero outcome/target columns permitted.
- `Semester_Status_Audit`: FK `(anonymous_student_id, semester_label) -> Semester_Snapshot_Inputs` (or existing DB enrollment).
- `Final_Semester_Outcomes`: `UNIQUE(anonymous_student_id, semester_label, outcome_revision_seq)`; at most one `is_initial_declaration=TRUE` per `(student, semester_label)` and only when `rev == 1` and `outcome_event_type == "initial_declaration"`; `credits_earned <= credits_registered`; `sgpa` / `cgpa_after_term <= Metadata.scale_max`.
- If `Metadata.derivation_mode == "computed_from_subject_sheet"`, verify `Metadata.source_subject_batch_ref` points to a committed subject-level batch for the same `institution_id`.

---

## 6. Privacy & Temporal Leakage Checks (Stages 9–10)

- **PII header scan:** Block any column matching forbidden identifiers (`student_name`, `full_name`, `roll_no`, `reg_no`, `email`, `phone`, `mobile`, `aadhaar`, `pan`, `dob`, `address`, `photo`).
- **PII free-text scan:** Regex-scan `notes`, `missing_data_notes`, `reason_code`, `ethics_approval_ref` for email addresses, 10-digit phone numbers, or national ID patterns.
- **Temporal guards:**
  - `period_start_date <= as_of_date <= Metadata.cutoff_date` (when `single_checkpoint`)
  - `scheduled_date <= publish_date` (when `publish_date` non-null)
  - `submitted_date <= graded_date` (when both non-null)
  - `prior_outcomes_as_of_date <= cutoff_date` (and `<= Metadata.cutoff_date` for `single_checkpoint`)
  - `Metadata.export_mode == "single_checkpoint"` requires `cutoff_checkpoint_code` and `cutoff_date`; `"multi_checkpoint"` requires both blank.

---

## 7. Staging, Correction & Submission Flow (Stages 11–15)

1. Parsed & checked rows persist to ephemeral staging records (`ingestion_staging_batches`, `ingestion_staging_rows` — **not created yet**).
2. Faculty receives summary + structured `ValidationIssue[]` (with exact `sheet_name`, `row_number`, `field_path`, `suggested_correction`).
3. If `blocking_errors > 0`, batch status = `VALIDATION_FAILED` and approval button is disabled. Faculty downloads error report, fixes Excel, re-uploads -> old batch marked `SUPERSEDED`.
4. If `blocking_errors == 0`, batch status = `STAGED_READY`. Faculty reviews counts & warnings, optionally confirms warnings, and submits with an `idempotency_key`.
5. Backend executes single atomic transaction (`BEGIN IMMEDIATE` on SQLite) inserting into canonical MVP tables in FK Layer order (`0` → `5`), updates `data_ingestion_batches` to `COMMITTED`, and returns the final report.

