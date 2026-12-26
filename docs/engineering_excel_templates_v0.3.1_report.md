# Engineering College Excel Templates — v0.3.1 QA Remediation Report

**Final Verdict: `APPROVE` (Ready for Backend Ingestion Spec & Institutional Pilot Review; Microsoft Excel GUI Not Executed)**

All five defects (`D-1` through `D-5`) reported in `docs/engineering_excel_templates_qa_report.md` have been resolved in `scripts/generate_engineering_templates.py`, verified in the serialized OOXML of both newly generated **`v0.3.1`** workbooks, and covered by passing regression tests with **zero `xfail` markers remaining**. Both original **`v0.3`** templates remain byte-identical.

---

## 1. Generated Artifacts & Baseline Preservation

| Artifact | Size (bytes) | SHA-256 | Status |
| --- | ---: | --- | --- |
| `templates/engineering_college/Subject_Level_Historical_Template_v0.3.1.xlsx` | 28,343 | `D5E224618B627112A7020C592FB5BC3507608759A303B7659528F61B7562B218` | **New (`v0.3.1`)** |
| `templates/engineering_college/Semester_Level_Historical_Template_v0.3.1.xlsx` | 19,249 | `9496837B36DB3D33A079E9F3248539695574432CD0859B31D1BA2FD859C932B1` | **New (`v0.3.1`)** |
| `templates/engineering_college/Subject_Level_Historical_Template_v0.3.xlsx` | 28,005 | `A4ECFE635DE3966B2C7844C92DFC177ADDB1A60DBC71B280F36082A21E03B75A` | **Unchanged (`v0.3`)** |
| `templates/engineering_college/Semester_Level_Historical_Template_v0.3.xlsx` | 19,080 | `D9524320A1B1C6189D322F1A48068EF6D218B7E528C18719FEE8DC5A40D5730F` | **Unchanged (`v0.3`)** |

**Schema version unchanged:** `0.3.0-draft` (no academic schema modifications; template version bumped to `0.3.1`).

---

## 2. QA Defect Resolution Summary

| ID | Fix Applied in `scripts/generate_engineering_templates.py` | Verified Result in `v0.3.1` OOXML |
| --- | --- | --- |
| **D-1** | Explicitly set `showErrorMessage=True`, `errorStyle="stop"`, `showInputMessage=False` on all blocking validations (`enum`, `bool`, `int`, `dec`, `pct`, `date`, and `Metadata`). On assistive FK dropdowns, set `showErrorMessage=False`, `errorStyle="information"`, `showInputMessage=True`. | **Subject (`84` total):** `72` blocking (`showErrorMessage="1"`, `errorStyle="stop"`), `12` assistive FK (`showErrorMessage="0"`, `errorStyle="information"`, `showInputMessage="1"`). **Semester (`58` total):** `56` blocking, `2` assistive FK. **`142 / 142`** verified (`showDropDown="0"` everywhere). |
| **D-2** | Updated `_apply_single_cell_validation()` to accept `field_name` and emit field-specific `errorTitle` (<= 32 chars) and `error` (<= 225 chars) with `showErrorMessage=True`, `errorStyle="stop"`. | All `8` `Metadata` validations (`4` Subject + `4` Semester) verified with non-empty, limit-compliant alert messages. |
| **D-3** | Changed `Assessment_Marks.max_score_at_entry` (`I2:I5001`) validation from `("dec", 0, 1000)` to `("dec", 0.01, 1000)` and clarified description for ungraded audit pass/fail rows (leave blank). | Reopened workbook verifies `type="decimal"`, `formula1="0.01"`, `showErrorMessage=True`, `errorStyle="stop"`. |
| **D-4** | Added `_normalize_xlsx_reproducibility()` post-save step: pins `<dcterms:created>` and `<dcterms:modified>` in `docProps/core.xml` to `2026-12-24T00:00:00Z`, sorts ZIP entries, and sets deterministic `ZipInfo.date_time=(2026, 12, 24, 0, 0, 0)`, `create_system=0`, and `external_attr=0o600 << 16`. | Two consecutive CLI runs and `pytest` runs separated by `1.2s` (both default and `--config`) produced **identical SHA-256 hashes**. |
| **D-5** | Added non-blocking assistive FK dropdown on `Assessment_Marks.component_code` (`'Assessment_Components'!$B$2:$B$5001`) with prompt noting downstream composite-FK `(offering_code, component_code)` enforcement. Replaced `DATE(1990,1,1)` / `DATE(2100,12,31)` with Excel 1900-date-system serial bounds computed via `openpyxl.utils.datetime.to_excel`: `"32874"` (`1990-01-01`) and `"73415"` (`2100-12-31`). | `Assessment_Marks!C2:C5001` verified (`showErrorMessage=False`, `errorStyle="information"`, `showInputMessage=True`). All `17` date validations (`13` Subject + `4` Semester) verified as `"32874"`..`"73415"` resolving back via `from_excel()` to `1990-01-01`..`2100-12-31`. |

> **Note on validation count (`141` → `142`):** Adding the assistive `Assessment_Marks.component_code` dropdown (`D-5`) increased Subject-Level validations from `83` to `84`; Semester-Level remains `58` (`84 + 58 = 142` total).

---

## 3. Schema Parity & Remaining Backend Responsibilities

- **Schema alignment:** Zero changes to the `v0.3.0-draft` academic schema. All `9/9` schema-bound enums in `_AllowedValues` (`27` lookup lists total) match `config/engineering_institution_config.schema.json`.
- **Mandatory backend ingestion checks remain required:** As proven by `test_adversarial_pasted_values_still_require_backend_validation`, programmatic/copy-paste writes bypass OOXML validations. The future backend ingestion pipeline must still enforce composite FKs (`(offering_code, component_code)`, `(anonymous_student_id, offering_code)`), cross-batch `previous_offering_code`, uniqueness/revision constraints, temporal leakage guards (`period_start <= as_of`, `graded_date <= cutoff`, `prior_outcomes_as_of_date <= cutoff`), scale-aware GPA bounds (`<= Metadata.scale_max`), and PII rejection.

---

## 4. Compatibility Scope (Honest Statement)

- **Tested — PASS:** `openpyxl` (`default`, `read_only=True`, `data_only=True`), `pandas.read_excel(..., engine="openpyxl")`, `defusedxml` / `zipfile` (`19` Subject + `14` Semester XML/rels entries).
- **NOT Tested:** LibreOffice headless (not installed) and Microsoft Excel interactive UI (`EXCEL.EXE` present on host, not executed in this automated run). Microsoft Excel GUI alert/tooltip rendering is **not claimed as tested**.

---

## 5. Automated Test & Reproducibility Verification

```text
python -m pytest tests/data/test_engineering_templates.py tests/data/test_engineering_templates_qa.py -v
13 passed in 18.94s (exit code 0; 0 xfailed)
```

Independent CLI check (`python scripts/generate_engineering_templates.py --out-dir <temp>`):
- `Subject_Level_Historical_Template_v0.3.1.xlsx`: `D5E224618B627112A7020C592FB5BC3507608759A303B7659528F61B7562B218` — **EXACT MATCH**
- `Semester_Level_Historical_Template_v0.3.1.xlsx`: `9496837B36DB3D33A079E9F3248539695574432CD0859B31D1BA2FD859C932B1` — **EXACT MATCH**

Both `v0.3.1` workbooks verified empty (`max_row == 1` on all `11` data sheets), PII-free (`0` email/phone hits), formula-free (`0`), macro-free, comment-free, and external-link-free.

## 6. Restrictions Confirmation

- Zero database tables or migrations created.
- Zero student records or synthetic data inserted.
- Zero ML training, OULAD changes, frontend/API changes, or prediction endpoint changes.
- Zero Git commit or push performed.

