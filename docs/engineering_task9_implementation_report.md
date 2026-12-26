# Task 9 Implementation Report — Engineering SQLite Database Schema & Migrations

**Schema Baseline:** `v0.3.0-draft` ([engineering_college_data_schema.md](engineering_college_data_schema.md))  
**Target Database:** `backend/data/engineering_college.db` *(via `ENGINEERING_DB_PATH`)*  
**Protected OULAD / Legacy Database:** `backend/data/academic_risk.db` *(untouched, refused in code)*  
**Status:** Complete — all Task 9 acceptance criteria verified. Engineering prediction endpoints remain HTTP `503 MODEL_NOT_VALIDATED`.

---

## 1. Files Created & Modified

### Created
- `backend/src/data/engineering_college/db.py` — centralized SQLite connection manager (`PRAGMA foreign_keys=ON`, `WAL`, `busy_timeout=5000`, `isolation_level=None`, explicit `BEGIN`/`BEGIN IMMEDIATE`/`COMMIT`/`ROLLBACK`, runtime guard refusing `academic_risk.db`).
- `backend/src/data/engineering_college/migrator.py` — versioned, checksum-verified, atomic migration runner using safe statement splitting (avoids `executescript()` implicit commits).
- `backend/src/data/engineering_college/repository.py` — minimal zero-ORM repository foundation (explicit `institution_id` scoping; append-only inserts with zero update/overwrite/delete helpers on immutable academic records).
- `backend/src/data/engineering_college/migrations/0001_mvp_canonical_schema.sql` — `20` canonical MVP tables, composite PKs/FKs, partial unique indexes, `CHECK` constraints, targeted lookup indexes.
- `backend/src/data/engineering_college/migrations/0002_operational_staging_tables.sql` — `2` operational staging tables (`ingestion_staging_batches`, `ingestion_staging_rows`).
- `tests/data/test_engineering_database.py` — focused tests for creation, upgrades, rollback, tamper detection, FKs, immutability, temporal fields, staging, and OULAD isolation.
- `docs/engineering_sqlite_database.md` — developer schema & operations guide.
- `docs/engineering_task9_implementation_report.md` — this report.
- `backend/data/engineering_college.db` — fresh empty migrated SQLite DB (`458,752` bytes; ignored by `.gitignore`).

### Modified
- `backend/app/config.py` — added `ENGINEERING_DB_PATH` (default `DATA_DIR / "engineering_college.db"`); `DB_PATH` unchanged.
- `backend/requirements.txt` — pinned `jsonschema==4.23.0` (exact installed version; no unrelated upgrades).
- `backend/src/data/engineering_college/__init__.py` — exported `db` and `migrator` public symbols alongside existing Task 6 `config_validator` exports.

---

## 2. Migration & Schema Coverage

| Metric | Verified Value |
| :--- | :--- |
| Migration versions applied | `0001` (`mvp_canonical_schema`, SHA-256 `92d1e8802f9b272e924679ddfbf3cf53d3e6792644e78ddee16b13ae2028bce4`), `0002` (`operational_staging_tables`, SHA-256 `eedd78accb6e0782cbf4784df153dc2491b064951b0f6fe4a23dc65f116db244`) |
| Canonical MVP tables implemented | **`20`** (`#1`–`#20` exact match with `v0.3.0-draft`) |
| Operational staging tables implemented | **`2`** (`ingestion_staging_batches`, `ingestion_staging_rows`) |
| Migration tracking table | **`1`** (`schema_migrations`) |
| Total tables in `engineering_college.db` | **`23`** |
| Deferred tables implemented | **`0`** (`programme_departments`, `student_academic_assignments`, `prediction_checkpoints`, `prediction_snapshots_subject`, `prediction_snapshots_semester`, `model_predictions_log` remain deferred) |
| Foreign-key constraints | **`47`** across `21` tables (`PRAGMA foreign_key_check` = `[]`) |
| Explicit indexes | **`33`** (including `4` partial unique indexes: `uq_assessment_records_initial_attempt`, `uq_final_subject_outcomes_primary_first_sit`, `uq_final_semester_outcomes_initial_declaration`, `uq_staging_batches_idempotency`) |

### Operational Staging Clarification Applied
`DRAFT_UNSUBMITTED` is client/browser-only and **excluded** from `ingestion_staging_batches.lifecycle_status CHECK`. Server-side staging stores the `13` approved lifecycle states (`RECEIVED`, `PARSING`, `PARSE_FAILED`, `VALIDATING`, `VALIDATION_FAILED`, `STAGED_READY`, `APPROVED`, `COMMITTING`, `COMMITTED`, `COMMIT_FAILED`, `SUPERSEDED`, `CANCELLED`, `EXPIRED`), ownership metadata (`submitted_by_faculty_id`, `authorized_department_code`, `authorized_offering_id`, `approved_by_faculty_id`), `idempotency_key`, and `expires_at`.

---

## 3. Verification & Test Results

- **`python -m src.data.engineering_college.migrator`** (from `backend/`):
  - Run 1: `applied_now=['0001', '0002'] | already_applied=[] | current_version=0002`
  - Run 2: `applied_now=[] | already_applied=['0001', '0002'] | current_version=0002`
- **`python -m pytest tests/data/test_engineering_database.py tests/data/test_engineering_config_validator.py -v`:** **`19 passed in 13.43s`** (`6` DB/migration/FK/immutability/staging/isolation tests + `13` Task 6 validator tests).
- **`python -m pytest backend/tests/test_domain_separation.py -v`:** **`5 passed, 32 warnings in 35.84s`** (confirmed `/api/engineering/*/predict` remain HTTP `503 MODEL_NOT_VALIDATED`; warnings are pre-existing `starlette`/`joblib` deprecation notices).
- **`python -m pip show jsonschema`:** verified installed version `4.23.0` matches `backend/requirements.txt` pin (`jsonschema==4.23.0`). *(Note: clean fresh-venv install was not executed in this task to avoid modifying the local environment.)*

---

## 4. Database Isolation & Protected SHA-256 Verification

- `app.config.DB_PATH` → `backend/data/academic_risk.db`
- `app.config.ENGINEERING_DB_PATH` → `backend/data/engineering_college.db`
- Code-level guard `resolve_engineering_db_path()` raises `ValueError` if passed `academic_risk.db` (tested directly in `test_strict_isolation_from_oulad_database`).
- Full 64-hex SHA-256 comparison confirmed **12 / 12 MATCH** (`MISMATCH_COUNT: 0`):
  - `backend/data/academic_risk.db`: `832958FEEDB8061BA549424121E4BBB20D78CC74F34FBBAF067A0B2753C3943D`
  - All `11` files under `backend/models/oulad/` (`8` `.joblib` models + `3` metadata JSONs) matched baseline hashes verbatim.

---

## 5. Known Limitations & Schema Clarifications Requiring Future Sign-Off

1. **Prompt note vs deferred `prediction_snapshots`:** Task 9's high-level list mentioned "prediction snapshots" under "Preserve", while also instructing to implement *only* the `20` MVP canonical entities and keep the `6` deferred entities deferred. Following `v0.3.0-draft`, `prediction_snapshots_subject` (#24), `prediction_snapshots_semester` (#25), `prediction_checkpoints` (#23), and `model_predictions_log` (#26) remain deferred until Phase 4.
2. **`data_ingestion_batches.file_sha256` for `MANUAL_ENTRY`:** Kept `TEXT NOT NULL` to match `v0.3.0-draft` literally (`0001_mvp_canonical_schema.sql`). Before implementing Channel B manual-entry commits (Task 13), decide whether to allow `file_sha256` to be `NULL` via migration `0003` or store a canonical payload SHA-256 hash when no Excel file exists.
3. **Minor `runpy` warning:** Running `python -m src.data.engineering_college.migrator` emits a harmless Python `RuntimeWarning` because `__init__.py` pre-imports `migrator`. Execution succeeds cleanly.
4. **Offline `pip` resolution:** `jsonschema==4.23.0` was verified against the installed environment (`pip show jsonschema`) rather than creating a new virtual environment (no network calls inside sandbox).
5. **No ingestion APIs, auth/RBAC, academic-rule validation engine, AI/LLM, ML training, frontend changes, or Git commits/pushes were performed.**

