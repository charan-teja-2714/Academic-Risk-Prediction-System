# Engineering College Excel Templates — Adversarial QA Audit Report (v0.3.0)

**Final Verdict: `APPROVE WITH CHANGES`**

The two `v0.3` templates are structurally sound, empty, PII-free, schema-aligned, and free of formulas/macros/external links. However, the raw OOXML audit identified **1 genuine high-severity validation UX defect (`D-1`)** where `openpyxl` silently emits `showErrorMessage="0"` and `showInputMessage="0"` on all `141 / 141` data validations, plus **4 medium/low defects (`D-2`–`D-5`)**. Original `v0.3` templates were **not modified** during this read-only audit; apply fixes when regenerating `v0.3.1` copies.

---

## 1. Audited Artifacts (Unchanged Read-Only Baselines)

| Artifact | Size (bytes) | SHA-256 |
| --- | ---: | --- |
| `templates/engineering_college/Subject_Level_Historical_Template_v0.3.xlsx` | 28,005 | `A4ECFE635DE3966B2C7844C92DFC177ADDB1A60DBC71B280F36082A21E03B75A` |
| `templates/engineering_college/Semester_Level_Historical_Template_v0.3.xlsx` | 19,080 | `D9524320A1B1C6189D322F1A48068EF6D218B7E528C18719FEE8DC5A40D5730F` |

Also inspected: `scripts/generate_engineering_templates.py`, `tests/data/test_engineering_templates.py`, `config/engineering_institution_config.schema.json`, and `docs/engineering_college_data_schema.md` (Section 7).

---

## 2. Workbook Integrity Audit

| Check | Subject-Level (`v0.3`) | Semester-Level (`v0.3`) | Status |
| --- | --- | --- | --- |
| XML/rels entries parsed via `defusedxml` | `19 / 19` OK (`0` errors) | `14 / 14` OK (`0` errors) | PASS |
| Sheets (all names `<= 31` chars) | `11` (max `25`: `Final_Outcomes_TargetOnly`) | `6` (max `24`: `Semester_Snapshot_Inputs`) | PASS |
| Hidden `_AllowedValues` sheet (last tab) | Hidden, `27` lookup lists, `0` dups, `0` bad refs | Hidden, `27` lookup lists, `0` dups, `0` bad refs | PASS |
| JSON Schema enum parity (`9` schema-bound enums) | `9 / 9` `MATCH` | `9 / 9` `MATCH` | PASS |
| Total OOXML `<dataValidation>` rules | `83` (`38` list, `9` whole, `23` decimal, `13` date) | `58` (`13` list, `22` whole, `19` decimal, `4` date) | PASS (`141` total) |
| `showDropDown` (OOXML: `'0'` = show arrow) | `83 / 83` `'0'` | `58 / 58` `'0'` | PASS |
| `allowBlank` | `83 / 83` `'1'` | `58 / 58` `'1'` | PASS (see Gap G-1) |
| `showErrorMessage` | **`83 / 83` `'0'` (disabled!)** | **`58 / 58` `'0'` (disabled!)** | **FAIL (`D-1`)** |
| `showInputMessage` | **`83 / 83` `'0'` (disabled!)** | **`58 / 58` `'0'` (disabled!)** | **FAIL (`D-1`)** |
| `errorTitle` / `error` / `promptTitle` / `prompt` length | `0` Excel limit (`32`/`225`) violations | `0` Excel limit (`32`/`225`) violations | PASS |
| Defined names | `8` `_xlnm._FilterDatabase` matching `auto_filter.ref` | `3` `_xlnm._FilterDatabase` matching `auto_filter.ref` | PASS |
| External links / `calcChain` / VBA / macros | `0` | `0` | PASS |
| Formulas / comments / hidden rows or cols | `0` / `0` / `0` | `0` / `0` / `0` | PASS |
| Data sheet rows (`max_row`) | `1` on all `8` data sheets | `1` on all `3` data sheets | PASS |
| Freeze panes & protection | `A2` (`Instructions`/`Metadata`), `B2` (data), all `protection.sheet == False`, `0` locked headers | `A2` (`Instructions`/`Metadata`), `B2` (data), all `protection.sheet == False`, `0` locked headers | PASS |
| Number formats | `yyyy-mm-dd` (custom `numFmtId=164`), `0`, `0.00`, `@` | `yyyy-mm-dd` (custom `numFmtId=164`), `0`, `0.00`, `@` | PASS |
| PII / hardcoded rules scan | `0` emails, `0` phones, `0` Vignan/JNTU rules | `0` emails, `0` phones; `1` disclaimer string only ("No Vignan-specific or JNTU-specific...") | PASS |

---

## 3. Defects Found (Require `v0.3.1` Patch)

| ID | Severity | Finding & Evidence | Recommended Fix for `v0.3.1` |
| --- | --- | --- | --- |
| **D-1** | **HIGH** | `openpyxl.worksheet.datavalidation.DataValidation` defaults `showErrorMessage=False` and `showInputMessage=False`, serializing `showErrorMessage="0"` and `showInputMessage="0"` on **all `141 / 141` rules**. In spreadsheet apps honoring OOXML defaults, invalid manual entries are silently accepted with zero alert popup, and all `13` FK `Cross-Sheet Reference` input tooltips (`11` Subject + `2` Semester) are suppressed. Verified directly via `DataValidation.to_tree().attrib`. | Pass `showErrorMessage=True` (with `errorStyle="stop"`) on enum/bool/int/dec/pct/date rules; keep `showErrorMessage=False` (or `errorStyle="warning"`) on FK rules while setting `showInputMessage=True` on all rules that define `prompt`. |
| **D-2** | **MEDIUM** | All `8` `Metadata` cell validations (`Subject` `B8:B11`, `Semester` `B5:B7`, `B9`) omit `errorTitle`/`error` text (`no_error_text`: `15` Subject = `11` FK + `4` Metadata; `6` Semester = `2` FK + `4` Metadata). | Add explicit `errorTitle`/`error` strings to `_apply_single_cell_validation()` alongside `showErrorMessage=True`. |
| **D-3** | **MEDIUM** | `Assessment_Marks.max_score_at_entry` (`I2:I5001`) uses `("dec", 0, 1000)` even though its description requires **`> 0`** (compare `scaling_target`, which uses `0.01`). | Change `max_score_at_entry` lower bound to `0.01` (or document `0` explicitly for ungraded audit, where blank is preferred). |
| **D-4** | **MEDIUM** | **Byte reproducibility gap:** `openpyxl` overwrites `docProps/core.xml` `<dcterms:modified>` during `wb.save()` with live UTC time (`2026-12-24T14:39:24Z` / `14:39:25Z`). Two runs 1.2s apart produced different SHA-256 hashes (`4156F1DC...` vs `C79BE3CF...`), differing **only** in `docProps/core.xml`. | Rewrite `docProps/core.xml` inside a post-save zip normalization step to pin `dcterms:modified` to `FIXED_TIMESTAMP` (and zip entry `date_time` tuples) if byte-identical builds are desired. |
| **D-5** | **LOW** | `Assessment_Marks.component_code` has no assistive dropdown (`spec=None`), and all `17` date validations use formula strings `DATE(1990,1,1)` / `DATE(2100,12,31)` rather than locale-independent Excel serial integers (`32874` / `73415`). | Optionally add an assistive non-blocking dropdown (`'Assessment_Components'!$B$2:$B$5001`, `showErrorMessage=False`) and consider serial date integers for maximum third-party tool compatibility. |

---

## 4. Adversarial Scenario Matrix (Temp-Copy Testing)

All adversarial rows were injected into **temporary copies** only (`tmp_path`). Both `openpyxl` and `pandas.read_excel(..., engine="openpyxl")` silently saved and reloaded every invalid row — proving that **copy-paste/ERP exports completely bypass Excel validation**, and even manual typing currently bypasses alerts due to `D-1`.

| Scenario | Spreadsheet Rule Exists? | Manual Typing Blocked Today? | Paste / ERP Import Caught? | Required Backend Enforcement |
| --- | --- | --- | --- | --- |
| Invalid enum values (`INVALID_BUCKET`, `lms_clicks`, `INVALID_COND`, `BAD_TIER`, `BAD_DET`) | Yes (`_AllowedValues` list) | **No (`D-1`: `showErrorMessage="0"`)** | No | Exact enum membership check vs active config |
| Negative marks / attendance `> 100%` (`-5`, `135.5%`, `115%`) | Yes (`decimal`/`whole` bounds) | **No (`D-1`)** | No | Range + cross-field bound checks (`raw_score <= max_score_at_entry`) |
| Invalid dates & reversed date ranges (`"NOT-A-DATE"`, `"2026-02-30"`, `period_start > as_of_date`, `scheduled > publish`) | Format/range only (`DATE(1990,1,1)`..`2100-12-31`) | **No (`D-1`)**; reversed ranges have **no rule** | No | Strict ISO-8601 parsing + `period_start <= as_of`, `scheduled <= publish`, `submitted <= graded <= cutoff` |
| Duplicate assessment attempts (`attempt_seq=1` twice) | Documented only | No | No | `UNIQUE(anonymous_student_id, offering_code, component_code, attempt_seq)` |
| Duplicate outcome revisions (`outcome_type`/`attempt_seq` or `outcome_revision_seq=1` twice) | Documented only | No | No | Composite uniqueness + single `is_primary_first_sit=TRUE` / `is_initial_declaration=TRUE` |
| Duplicate semester snapshots (`student, semester_label, cutoff_checkpoint_code`) | Documented only | No | No | `UNIQUE(anonymous_student_id, semester_label, cutoff_checkpoint_code)` |
| Missing required identifiers (`None` / `""` in `anonymous_student_id`) | No (`allowBlank="1"`) | No | No | Non-null + regex `^[A-Za-z0-9_-]{4,64}$` (no PII) |
| Assessment marks referencing nonexistent `component_code` | No (`spec=None`) | No | No | Offering-scoped composite FK `(offering_code, component_code)` |
| Attendance snapshots referencing invalid `(student, offering)` | Single-col assistive FK only | No (`showErrorMessage="0"`, `showInputMessage="0"`) | No | Composite FK `(anonymous_student_id, offering_code)` |
| Invalid checkpoint codes (`BAD_CP`) | Yes (`checkpoint_code` list) | **No (`D-1`)** | No | Exact match against active institution config checkpoints |
| Missing/blank or invalid `condonation_status` | Yes (`condonation_status` list) | **No (`D-1`)**; blank allowed | No | Required non-null; reject `'unknown'` in active feature snapshots (`F-8`) |
| Invalid `previous_offering_code` | No (cross-batch ref) | No | No | Lookup `(institution_id, anonymous_student_id, previous_offering_code)` across historical batches |
| Subject-level and semester-level records mixed incorrectly | Separate workbooks + docs only | No | No | Strict header-signature / schema matching per endpoint; reject unexpected columns |

---

## 5. Validation Gaps Requiring Future Backend Ingestion Pipeline

1. **Composite & cross-batch foreign keys:** `(offering_code, component_code)`, `(anonymous_student_id, offering_code)`, and cross-batch `previous_offering_code`.
2. **Row-grain uniqueness & single-flag rules:** Duplicate attempts, duplicate snapshots, duplicate outcome revisions, at most one `is_primary_first_sit=TRUE` per enrollment, at most one `is_initial_declaration=TRUE` per semester.
3. **Cross-column & temporal leakage invariants:** `internal_weight_pct + external_weight_pct == 100` (or `0` for audit), `is_external_final=TRUE => weight_within_internal_pct == 0`, `classes_attended <= classes_conducted`, `classes_approved_leave <= conducted - attended`, `credits_earned <= credits_registered`, `period_start_date <= as_of_date`, `prior_outcomes_as_of_date <= cutoff_date`, `graded_date <= cutoff_date` (and enforce `missing_graded_at_policy == "exclude_from_cutoff_snapshot"` in active mode).
4. **Required non-blank & regex checks:** `anonymous_student_id` (`^[A-Za-z0-9_-]{4,64}$`), entity codes (`^[A-Z0-9_-]{2,32}$`), conditional requiredness (`best_of_group`/`best_k`, `retake_date` when `is_retake=TRUE`, `raw_score` blank unless `attempt_status == "scored"`, `cutoff_date` for `single_checkpoint`).
5. **Scale-aware numeric bounds:** Enforce `grade_point`, `sgpa`, `cgpa` against `Metadata.scale_max` (template caps broadly at `100` for institution neutrality), and `raw_score <= max_score_at_entry`.
6. **Workbook header & type hygiene:** Exact header matching, reject mixed Excel/string dates, reject silent `0`-filling of missing marks/attendance, reject files containing unexpected PII columns or extra sheets.
7. **Component count arithmetic (`Semester_Snapshot_Inputs`):** Verify `scored + absent + pending <= due` and `exempt` excluded from completion denominator.
8. **Boolean normalization:** Normalize Excel booleans (`True`/`False`) and text strings (`"TRUE"`/`"FALSE"`) consistently without coercing arbitrary strings (`"MAYBE"`).

---

## 6. Compatibility Testing (Honest Scope)

| Tool / Library | Status | Details |
| --- | --- | --- |
| `openpyxl` (default, `read_only=True`, `data_only=True`) | **Tested — PASS** | Opens both files cleanly; identical sheet lists, `_AllowedValues` hidden, `0` formulas |
| `pandas.read_excel(..., engine="openpyxl")` | **Tested — PASS** | Opens all `8 + 3 = 11` data sheets with `(0, col_count)` shapes |
| `defusedxml` + `zipfile` | **Tested — PASS** | All `19 + 14 = 33` XML/rels parts parse cleanly with zero errors |
| LibreOffice headless (`soffice` / `libreoffice`) | **NOT Tested** | Not installed on this machine |
| Microsoft Excel GUI (`EXCEL.EXE`) | **NOT Tested** | Binary exists at `C:\Program Files\Microsoft Office\root\Office16\EXCEL.EXE`, but interactive Excel UI/dropdown alerts were **not executed** in this automated audit — Microsoft Excel compatibility is **not claimed as tested** |

---

## 7. Automated Test Results

Added read-only QA suite: `tests/data/test_engineering_templates_qa.py`.

```text
python -m pytest tests/data/test_engineering_templates.py tests/data/test_engineering_templates_qa.py -v
10 passed, 4 xfailed in 13.70s (exit code 0)
```

Strict `xfail` markers track the open defects (`D-1` × 2 workbooks, `D-3`, `D-4`) so they fail loudly the moment fixes are applied.

## 8. Restrictions & Integrity Confirmation

- Original `v0.3` templates remain **byte-identical** (SHA-256 unchanged).
- Zero database tables, migrations, student data, ML training, OULAD changes, frontend/API changes, or Git commits/pushes performed.

