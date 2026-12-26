# Engineering College Excel Templates Report (v0.3.0)

**Schema Version:** `0.3.0-draft`  
**Template Version:** `0.3.0`  
**Generator Script:** `scripts/generate_engineering_templates.py`  
**Test Suite:** `tests/data/test_engineering_templates.py`

## 1. Generated Artifacts

| Template | Path | Size (bytes) | Data Sheets | Total Sheets |
| --- | --- | ---: | ---: | ---: |
| Subject-Level | `templates/engineering_college/Subject_Level_Historical_Template_v0.3.xlsx` | 28,005 | 8 | 11 |
| Semester-Level | `templates/engineering_college/Semester_Level_Historical_Template_v0.3.xlsx` | 19,080 | 3 | 6 |

Both templates ship **completely empty** (Row 1 headers only on every data sheet, `max_row == 1`, zero fabricated student rows or sample personal information). All sheets and cells remain **unprotected** (`ws.protection.sheet == False`) for practical faculty/ERP data entry.

## 2. Workbook Structure & Validation Coverage

### `Subject_Level_Historical_Template_v0.3.xlsx`

| Sheet | Max Row | Columns | Data Validations | Purpose / Grain |
| --- | ---: | ---: | ---: | --- |
| `Instructions` | 123 | 6 | 0 | Usage guide, privacy/missing-value warnings, unique-key & duplicate-detection rules, field dictionary |
| `Metadata` | 15 | 4 | 4 | Batch/institution/cutoff provenance (`14` key-value fields) |
| `Subjects_Offerings` | 1 | 18 | 10 | One row per course offering |
| `Assessment_Components` | 1 | 16 | 13 | One row per assessment component within an offering |
| `Student_Enrollments` | 1 | 16 | 11 | One row per `(anonymous_student_id, offering_code)` enrollment |
| `Attendance_Snapshots` | 1 | 12 | 12 | One row per checkpoint-scoped classroom/lab attendance snapshot |
| `Assessment_Marks` | 1 | 12 | 11 | One row per student assessment **attempt** (`attempt_seq`, `is_initial_attempt`, `graded_date`) |
| `Enrollment_Status_Audit` | 1 | 5 | 4 | Subject-level enrollment status change history (audit-only) |
| `Semester_Status_Audit` | 1 | 5 | 3 | Semester-level enrollment status change history (audit-only) |
| `Final_Outcomes_TargetOnly` | 1 | 16 | 15 | Target-only final subject outcomes and revisions (`outcome_type`, `is_primary_first_sit`, `grace_marks_added`) |
| `_AllowedValues` *(hidden)* | 11 | 27 | 0 | 27 controlled enum lookup lists driving dropdowns |

**Total sheet data validations:** 83 (including `list`, `whole`, `decimal`, `date`).

### `Semester_Level_Historical_Template_v0.3.xlsx`

| Sheet | Max Row | Columns | Data Validations | Purpose / Grain |
| --- | ---: | ---: | ---: | --- |
| `Instructions` | 82 | 6 | 0 | Usage guide, privacy/missing-value warnings, unique-key & duplicate-detection rules, field dictionary |
| `Metadata` | 12 | 4 | 4 | Batch/scale/attendance-threshold provenance (`11` key-value fields) |
| `Semester_Snapshot_Inputs` | 1 | 43 | 36 | Point-in-time feature snapshot per `(anonymous_student_id, semester_label, cutoff_checkpoint_code)` |
| `Semester_Status_Audit` | 1 | 5 | 3 | Semester-level enrollment status change history (audit-only) |
| `Final_Semester_Outcomes` | 1 | 16 | 15 | Target-only semester outcome declarations and revisions (`outcome_revision_seq`, `outcome_event_type`, `is_initial_declaration`) |
| `_AllowedValues` *(hidden)* | 11 | 27 | 0 | 27 controlled enum lookup lists driving dropdowns |

**Total sheet data validations:** 58 (including `list`, `whole`, `decimal`, `date`).

### Metadata Keys

- **Subject-Level (`14`):** `institution_code`, `regulation_code`, `academic_year`, `semester_label`, `template_version`, `schema_version`, `export_mode`, `cutoff_checkpoint_code`, `cutoff_date`, `missing_graded_at_policy`, `deidentification_version`, `ethics_approval_ref`, `exported_by_role`, `notes`.
- **Semester-Level (`11`):** `institution_code`, `template_version`, `schema_version`, `scale_type`, `scale_max`, `attendance_min_pct_applied`, `source_subject_batch_ref`, `derivation_mode`, `deidentification_version`, `ethics_approval_ref`, `notes`.

## 3. Data-Grain, Privacy & Institution Neutrality Guarantees

- **Strict separation:** Assessment attempts (`Assessment_Marks`), attendance snapshots (`Attendance_Snapshots`), status audits (`*_Status_Audit`), and final outcomes (`Final_Outcomes_TargetOnly` / `Final_Semester_Outcomes`) live on separate sheets. Subject-level and semester-level workbooks remain separate.
- **Multiple attempts & outcome revisions preserved:** Supports `attempt_seq`, `is_initial_attempt`, `outcome_type`, `outcome_revision_seq`, `outcome_event_type`, and `is_initial_declaration`.
- **Explicit missing values:** Optional marks/attendance stay blank with explicit status/reason enums (`attendance_data_status`, `condonation_status`, `attempt_status`, `prior_missing_reason`). Zero is never substituted for missing or pending data.
- **Privacy warnings:** `Instructions` directs users to enter pseudonymized `anonymous_student_id` tokens only and explicitly forbids student names, roll numbers, emails, phone numbers, photos, or government IDs.
- **No hardcoded Vignan/JNTU rules:** Default workbooks derive all 27 dropdown lists from the generic `v0.3.0-draft` JSON Schema via `load_config_schema()`. Institution-specific enums and metadata are injected only via `--config` after validation through `validate_institution_config()`.
- **Formatting & usability:** Frozen header panes (`B2` on data sheets, `A2` on `Metadata`), auto-filters on `A1:<last_col>5001`, readable column widths, explicit Excel number/date formats (`yyyy-mm-dd`, `0`, `0.00`, `@`), and validation rules covering rows `2:5001`.
- **Reproducibility:** Fixed workbook timestamps (`2026-12-24 00:00:00`) and sorted `_AllowedValues` keys are set in `_init_workbook()` / `_build_allowed_values_sheet()`.

## 4. Schema v0.3.0 Clarifications Applied

1. **`Semester_Status_Audit` on Template 1:** Because Template 1 has no separate `Semester_Enrollments` sheet, rows key the term via `semester_label` + `anonymous_student_id`.
2. **`Attendance_Snapshots` checkpoint column:** Includes optional `checkpoint_code` (from DB entity `#16`) alongside `as_of_date` and `condonation_status`.
3. **`Semester_Snapshot_Inputs` key column:** Explicitly includes `semester_label` so `UNIQUE(anonymous_student_id, semester_label, cutoff_checkpoint_code)` refers to columns present on the sheet.
4. **Composite foreign keys:** Multi-column offering-scoped FKs (such as `(anonymous_student_id, offering_code)` and `(offering_code, component_code)` on `Assessment_Marks`) cannot be reliably enforced with Excel-only dropdowns across Excel/LibreOffice. Single-column assistive dropdowns use `showErrorMessage=False` so valid ERP paste order is not blocked, and full composite FK rules are documented on `Instructions` for downstream ingestion checks.

## 5. Regenerating With an Institution Config

```powershell
# Default generic v0.3.0-draft templates
python scripts/generate_engineering_templates.py

# Pre-populated with a validated institution configuration JSON
python scripts/generate_engineering_templates.py --config path\to\institution_config.json --out-dir path\to\output
```

Invalid configs fail fast with non-zero exit code and error codes from `validate_institution_config()`.

## 6. Verification Results

- `python scripts/generate_engineering_templates.py` — exit code `0`, generated both `.xlsx` files cleanly.
- `python -m pytest tests/data/test_engineering_templates.py -v` — **`4 passed in 3.98s`**:
  - `test_generator_has_zero_oulad_or_ml_imports` — `PASSED`
  - `test_subject_template_structure_validations_and_empty_rows` — `PASSED` (after fixing an openpyxl test quirk where inspecting `ws.cell(row=2, column=1)` before `assert ws.max_row == 1` materialized an empty cell on Row 2; test now checks `ws.max_row == 1` first and iterates `values_only=True`)
  - `test_semester_template_structure_validations_and_empty_rows` — `PASSED`
  - `test_generator_accepts_validated_draft_config` — `PASSED`
- CLI `--config` smoke test against `config/engineering_institution_config.example.json` into a temporary directory — exit code `0`, generated `Subject_Level_Historical_Template_v0.3.xlsx` (`27,987` bytes) and `Semester_Level_Historical_Template_v0.3.xlsx` (`19,057` bytes); temporary directory removed afterward.

## 7. Scope & Safety Confirmation

- Zero database tables or migrations created.
- Zero OULAD code, datasets, or trained model artifacts modified (`test_generator_has_zero_oulad_or_ml_imports` verified via AST inspection).
- Zero ML models trained.
- Zero frontend, API, or `MODEL_NOT_VALIDATED` gating changes made.
- No Git commit or push performed.

