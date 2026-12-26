# Task 10 / 10.1 Implementation Report — Canonical Ingestion DTOs & Shared Validation Pipeline

**Schema Baseline:** `v0.3.0-draft` ([engineering_college_data_schema.md](engineering_college_data_schema.md))  
**Template Baseline:** `v0.3.1` (`Subject_Level_Historical_Template_v0.3.1.xlsx`, `Semester_Level_Historical_Template_v0.3.1.xlsx`)  
**Validation Framework:** Pydantic v2 (`2.9.2`) + Task 6 `config_validator.py` (`Draft202012Validator` + `FormatChecker()`)  
**Status:** Task 10.1 Remediation Complete — all `4` High, `M-1`, `M-2`, `M-4`, `M-6`, and `L-1`–`L-5` resolved with dedicated regression tests. Zero migrations added, zero canonical writes, zero HTTP/auth/frontend/ML/AI/OULAD changes.

---

## 1. Files Created / Modified

### Package Files (`backend/src/data/engineering_college/ingestion/`)
- `__init__.py` *(updated to export `NaturalKeyResolver`, `ExplicitMappingKeyResolver`)*
- `enums.py`, `error_codes.py`, `dto.py`, `normalization.py`, `adapters/__init__.py`
- `validation_result.py` *(updated: `M-1`, `M-6`)*
- `reference_provider.py` *(updated: `H-1`, `M-2` expanded dataclasses, `L-3`, `L-4`)*
- `adapters/excel_adapter.py` *(updated: `H-3` 15 MB & 100× ZIP-bomb guards)*
- `adapters/manual_adapter.py` *(updated: `H-2` `entity_type` vs `template_scope` check)*
- `validators.py` *(updated: `H-3`, `H-4`, `M-2`, `M-4`, `L-2`)*
- `pipeline.py` *(updated: `H-2` empty batch, `M-6` `canonical_payload_sha256`, `L-1` verified checksum)*

### Tests & Docs
- `tests/data/test_engineering_ingestion_pipeline.py` *(updated with `6` comprehensive Task 10.1 regression test functions = `14` total in file; `L-5` cleaned)*
- `docs/engineering_task10_implementation_report.md` *(this report)*

---

## 2. Task 10.1 Finding-by-Finding Resolution Table

| Finding | Severity | Status | Fix Summary | Regression Test |
| :--- | :---: | :---: | :--- | :--- |
| **`H-1`** | HIGH | **Fixed** | Added `NaturalKeyResolver` + `ExplicitMappingKeyResolver` on `SQLiteReferenceProvider`; resolves `(institution_id, offering_code)` → `offering_id` and `(institution_id, semester_label)` → `semester_id` explicitly. Never compares natural keys to UUIDs. | `test_h1_l3_sqlite_provider_populated_uuid_schema_and_version_sort` |
| **`H-2`** | HIGH | **Fixed** | `pipeline.py` rejects `len(batch.records) == 0` as blocking error. `manual_adapter.py` enforces `entity_type` ↔ `template_scope` compatibility (allows `Semester_Status_Audit` on both scopes; rejects mismatches with `FILE_MIXED_SCOPE`). | `test_h2_empty_batch_rejected_and_manual_scope_enforced` |
| **`H-3`** | HIGH | **Fixed** | Added `AADHAAR_RE` & `PAN_RE`; tightened word/underscore boundaries on `PHONE_RE`/`AADHAAR_RE`/`PAN_RE` so `ANON_9876543210` never false-positives; kept allowlisted field scanning (no brittle name heuristics). Added `15 MB` upload limit and `100×` ZIP expansion-ratio guard in `parse_xlsx_to_sheets()`. | `test_h3_pii_aadhaar_pan_no_false_positive_and_xlsx_security_limits` |
| **`H-4`** | HIGH | **Fixed** | Emits `CFG_CHECKSUM_MISMATCH` on declared or DB-stored checksum mismatch; verifies `reference_provider.has_institution(institution_id)`; rejects missing `institution_id`/`authorized_institution_code` in active mode (`CFG_TENANT_MISMATCH`); enforces blank cutoff fields for `export_mode='multi_checkpoint'`. | `test_h4_checksum_has_institution_auth_context_and_multi_checkpoint` |
| **`M-1`** | MEDIUM | **Fixed** | `IngestionIssue.to_contract_dict()` now preserves both `entity_type` and `item_id`. | `test_m1_m2_m4_m6_contract_academic_immutability_and_digest` |
| **`M-2`** | MEDIUM | **Fixed** | Enforced `outcome_revision_seq=1` ⇔ `initial_declaration`; added `Attendance_Snapshots` `%`-vs-counts warning (leave-aware); warned on `prior_missing_reason='none'` with nulls; checked `Final_Outcomes_TargetOnly` scores/credits vs intra-batch offering; added `retake_date <= submitted_date/graded_date` & `graded_date >= scheduled_date`; expanded immutable-conflict equality across attempt dates, subject outcome grades/credits/adjustments, and semester outcome GPA/credits/counts. | `test_m1_m2_m4_m6_contract_academic_immutability_and_digest` |
| **`M-3`** | MEDIUM | Documented | Retained reusable `parse_xlsx_to_sheets()` helper in `excel_adapter.py` (zero DB writes) to avoid breaking public imports; upload HTTP/orchestration remains in Task 12. | Existing adapter parity tests |
| **`M-4`** | MEDIUM | **Fixed** | Replaced `O(N²)` `issues` scan in `validators.py` with `O(1)` per-row blocking flag (`_emit()`), safe even when `item_id`s collide. | `test_m1_m2_m4_m6_contract_academic_immutability_and_digest` |
| **`M-5`** | MEDIUM | Documented | Kept strict `normalize_int("25.0")` & `normalize_date("2025-09-15T10:00:00Z")` rejection intentionally (no silent coercion). | `test_l5_normalize_timestamp_and_strict_number_date_behavior` |
| **`M-6`** | MEDIUM | **Fixed** | `pipeline.py` computes and exposes `canonical_payload_sha256` on `BatchValidationResult` & `to_contract_dict()`, distinct from raw `file_sha256` (`None` on manual entry). | `test_m1_m2_m4_m6_contract_academic_immutability_and_digest` |
| **`L-1`** | LOW | **Fixed** | `BatchValidationResult.config_checksum_sha256` uses verified `res.checksum_computed` (Task 6), never raw untrusted input JSON. | `test_h4_checksum_has_institution_auth_context_and_multi_checkpoint` |
| **`L-2`** | LOW | **Fixed** | Moved `Enum` and `typing` imports to module top level of `validators.py`. | Import/AST checks |
| **`L-3`** | LOW | **Fixed** | Natural numeric version sorting in `SQLiteReferenceProvider.get_regulation_config()` (`"10.0"` > `"2.0"`). | `test_h1_l3_sqlite_provider_populated_uuid_schema_and_version_sort` |
| **`L-4`** | LOW | **Fixed** | Wrapped every `SQLiteReferenceProvider` connection in `contextlib.closing(...)` so file descriptors always close. | `test_h1_l3_sqlite_provider_populated_uuid_schema_and_version_sort` |
| **`L-5`** | LOW | **Fixed** | Removed unused imports from `test_engineering_ingestion_pipeline.py` and added `normalize_timestamp()` tests. | `test_l5_normalize_timestamp_and_strict_number_date_behavior` |

---

## 3. Complete Engineering Test Suite Results

```text
python -m pytest tests/data/test_engineering_ingestion_pipeline.py tests/data/test_engineering_database.py tests/data/test_engineering_config_validator.py tests/data/test_engineering_templates.py tests/data/test_engineering_templates_qa.py -v
46 passed in 13.82s (exit code 0)
```

- `test_engineering_ingestion_pipeline.py`: **`14 passed`**
- `test_engineering_database.py`: **`6 passed`**
- `test_engineering_config_validator.py`: **`13 passed`**
- `test_engineering_templates.py`: **`4 passed`**
- `test_engineering_templates_qa.py`: **`9 passed`**

---

## 4. Integrity & Isolation Verification

All **6 / 6** protected baseline hashes verified exact (`MISMATCH_COUNT: 0`):
- `backend/data/academic_risk.db`: `832958FEEDB8061BA549424121E4BBB20D78CC74F34FBBAF067A0B2753C3943D`
- `backend/data/engineering_college.db`: `66842FAE95CCAB0A898EF6219187B20A229F4C9792F26E2CC68F482DB96D4A22`
- `templates/engineering_college/Subject_Level_Historical_Template_v0.3.xlsx`: `A4ECFE635DE3966B2C7844C92DFC177ADDB1A60DBC71B280F36082A21E03B75A`
- `templates/engineering_college/Semester_Level_Historical_Template_v0.3.xlsx`: `D9524320A1B1C6189D322F1A48068EF6D218B7E528C18719FEE8DC5A40D5730F`
- `templates/engineering_college/Subject_Level_Historical_Template_v0.3.1.xlsx`: `D5E224618B627112A7020C592FB5BC3507608759A303B7659528F61B7562B218`
- `templates/engineering_college/Semester_Level_Historical_Template_v0.3.1.xlsx`: `9496837B36DB3D33A079E9F3248539695574432CD0859B31D1BA2FD859C932B1`

- Migrations directory unchanged (`0001_mvp_canonical_schema.sql`, `0002_operational_staging_tables.sql` only).
- Zero OULAD, ML, or AI/LLM imports (`test_ingestion_package_has_zero_oulad_ai_or_ml_imports` passed).
- Zero HTTP endpoints, auth/RBAC, frontend code, DB writes, or Git commits/pushes performed.

---

## 5. Remaining Limitations & Unresolved Schema Decisions

1. **Migration `0003` decision for natural keys (`offering_code`, `semester_label`):** `H-1` is cleanly resolved in code via `NaturalKeyResolver` / `ExplicitMappingKeyResolver` with zero silent UUID aliasing. Before live DB commit services are built, decide whether migration `0003` should add `course_offerings.offering_code` and `semesters.semester_label` columns with tenant-scoped `UNIQUE` constraints.
2. **Migration `0003` decision for `MANUAL_ENTRY` digest:** `M-6` cleanly exposes `canonical_payload_sha256` separately from `file_sha256`. Before live manual-entry commits are built, decide whether `data_ingestion_batches` should make `file_sha256` nullable and add a dedicated `payload_sha256` column.
3. **Downstream stages out of scope:** Auth/RBAC (Task 11), HTTP Excel upload & manual endpoints (Tasks 12–13), UI (Task 14), and atomic commit/staging service remain future tasks.
