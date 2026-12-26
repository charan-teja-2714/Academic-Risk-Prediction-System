# Engineering College SQLite Database Schema & Operations Guide

**Schema Baseline:** [engineering_college_data_schema.md](engineering_college_data_schema.md) (`v0.3.0-draft`)  
**Database Path:** `backend/data/engineering_college.db` *(configurable via `ENGINEERING_DB_PATH`)*  
**Protected OULAD / Legacy DB:** `backend/data/academic_risk.db` *(strictly isolated and refused by code)*  
**Modules:**
- [db.py](../backend/src/data/engineering_college/db.py) — connection factory & transaction context manager
- [migrator.py](../backend/src/data/engineering_college/migrator.py) — transactional versioned migration runner
- [repository.py](../backend/src/data/engineering_college/repository.py) — minimal append-only repository foundation
- Migrations:
  - [0001_mvp_canonical_schema.sql](../backend/src/data/engineering_college/migrations/0001_mvp_canonical_schema.sql) (`20` canonical MVP tables)
  - [0002_operational_staging_tables.sql](../backend/src/data/engineering_college/migrations/0002_operational_staging_tables.sql) (`2` operational staging tables)

---

## 1. Running Migrations

```powershell
Set-Location "backend"
python -m src.data.engineering_college.migrator
```

Or programmatically:

```python
from src.data.engineering_college.migrator import run_migrations

result = run_migrations()  # defaults to ENGINEERING_DB_PATH
print(result.applied_now, result.already_applied, result.current_version)
```

### Key Guarantees
- Every connection enforces `PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`, and `PRAGMA busy_timeout = 5000`.
- Connections use `isolation_level = None` for explicit `BEGIN` / `BEGIN IMMEDIATE` / `COMMIT` / `ROLLBACK`.
- Each migration runs inside a single atomic `BEGIN IMMEDIATE` transaction (splitting statements without `executescript()`'s implicit commit) and records its SHA-256 checksum in `schema_migrations`.
- Modifying an already-applied migration raises a checksum mismatch error instead of silently drifting.
- `resolve_engineering_db_path()` refuses `academic_risk.db` with `ValueError`.

---

## 2. Implemented Tables (`23` Total)

- **`20` Canonical MVP Tables (`0001_mvp_canonical_schema.sql`):**
  `institutions`, `academic_regulations`, `programmes`, `departments`, `batches`, `academic_years`, `semesters`, `student_records`, `subjects`, `course_offerings`, `semester_enrollments`, `semester_status_events`, `subject_enrollments`, `enrollment_status_events`, `assessment_components`, `attendance_records`, `assessment_records`, `final_subject_outcomes`, `final_semester_outcomes`, `data_ingestion_batches`.
- **`2` Operational Staging Tables (`0002_operational_staging_tables.sql`):**
  `ingestion_staging_batches`, `ingestion_staging_rows` *(server-side states only: `RECEIVED`..`EXPIRED`; client-only `DRAFT_UNSUBMITTED` is excluded by `CHECK`)*.
- **`1` Migration Tracking Table:** `schema_migrations`.

### Strictly Deferred Tables (`6` — NOT Implemented)
`programme_departments`, `student_academic_assignments`, `prediction_checkpoints`, `prediction_snapshots_subject`, `prediction_snapshots_semester`, `model_predictions_log`.

---

## 3. SQLite-to-PostgreSQL Portability Notes

| SQLite (`v0.3.0-draft` MVP) | PostgreSQL Equivalent |
| :--- | :--- |
| `TEXT` (UUIDs, codes, ISO-8601 dates/timestamps, JSON) | `VARCHAR(36)` / `VARCHAR` / `DATE` / `TIMESTAMPTZ` / `JSONB` |
| `INTEGER` `CHECK (col IN (0, 1))` | `BOOLEAN` |
| `REAL` | `NUMERIC(p, s)` / `DECIMAL` |
| `GLOB '*[^a-f0-9]*'` SHA-256 check | Regex `~ '^[a-f0-9]{64}$'` |
| App-enforced `institution_id` repository scope | Native Row-Level Security (RLS) on `institution_id` |
| Deferred `INV-16` via Python validator | Native `EXCLUDE USING gist` with `int4range` |

---

## 4. Testing

```powershell
python -m pytest tests/data/test_engineering_database.py -v
```

