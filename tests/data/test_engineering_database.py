"""Focused tests for Engineering College SQLite schema, migrations, integrity, staging, and isolation."""

from __future__ import annotations

import hashlib
import shutil
import sqlite3
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import config as app_config  # noqa: E402
from src.data.engineering_college import repository as repo  # noqa: E402
from src.data.engineering_college.db import (  # noqa: E402
    DEFAULT_ENGINEERING_DB_PATH,
    engineering_db_session,
    get_engineering_connection,
    resolve_engineering_db_path,
)
from src.data.engineering_college.migrator import (  # noqa: E402
    MIGRATIONS_DIR,
    discover_migrations,
    get_applied_migrations,
    run_migrations,
)

EXPECTED_MVP_TABLES = {
    "institutions",
    "academic_regulations",
    "programmes",
    "departments",
    "batches",
    "academic_years",
    "semesters",
    "student_records",
    "subjects",
    "course_offerings",
    "semester_enrollments",
    "semester_status_events",
    "subject_enrollments",
    "enrollment_status_events",
    "assessment_components",
    "attendance_records",
    "assessment_records",
    "final_subject_outcomes",
    "final_semester_outcomes",
    "data_ingestion_batches",
}

EXPECTED_STAGING_TABLES = {
    "ingestion_staging_batches",
    "ingestion_staging_rows",
}

DEFERRED_TABLES = {
    "programme_departments",
    "student_academic_assignments",
    "prediction_checkpoints",
    "prediction_snapshots_subject",
    "prediction_snapshots_semester",
    "model_predictions_log",
}

FAKE_SHA = "a" * 64


def _table_names(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall()
    return {r["name"] for r in rows}


def _seed_minimal_hierarchy(conn: sqlite3.Connection, inst_id: str = "inst-1") -> None:
    """Seed minimal structural keys (no real/personal student data)."""
    repo.insert_institution(
        conn,
        {
            "institution_id": inst_id,
            "institution_code": f"CODE_{inst_id.upper().replace('-', '_')}",
            "display_name": "Test Institution",
            "country_code": "IN",
            "timezone": "Asia/Kolkata",
            "status": "active",
            "data_retention_days": 365,
            "created_at": "2026-01-01T00:00:00Z",
        },
    )
    conn.execute(
        """
        INSERT INTO academic_regulations (
            institution_id, regulation_id, regulation_code, version,
            config_mode, config_json, is_active
        ) VALUES (?, ?, ?, ?, 'draft', '{}', 1)
        """,
        (inst_id, f"reg-{inst_id}", "REG_TEST", "1.0"),
    )
    conn.execute(
        "INSERT INTO programmes VALUES (?, ?, 'PROG_T', 'Test Programme', 'ug', 8, 1)",
        (inst_id, f"prog-{inst_id}"),
    )
    conn.execute(
        "INSERT INTO departments VALUES (?, ?, 'DEPT_T', 'Test Department', NULL, 1)",
        (inst_id, f"dept-{inst_id}"),
    )
    conn.execute(
        "INSERT INTO batches VALUES (?, ?, ?, ?, 'BATCH_T', 2025, 2029, 0)",
        (inst_id, f"batch-{inst_id}", f"prog-{inst_id}", f"reg-{inst_id}"),
    )
    conn.execute(
        "INSERT INTO academic_years VALUES (?, ?, '2025-26', '2025-07-01', '2026-06-30', 1)",
        (inst_id, f"ay-{inst_id}"),
    )
    conn.execute(
        "INSERT INTO semesters VALUES (?, ?, ?, 1, 'odd', 1, '2025-07-01', '2025-11-15', '2025-11-20', '2025-12-20')",
        (inst_id, f"sem1-{inst_id}", f"ay-{inst_id}"),
    )
    conn.execute(
        "INSERT INTO semesters VALUES (?, ?, ?, 2, 'even', 2, '2026-01-05', '2026-04-30', '2026-05-05', '2026-06-05')",
        (inst_id, f"sem2-{inst_id}", f"ay-{inst_id}"),
    )
    conn.execute(
        """
        INSERT INTO student_records VALUES (?, ?, 'ANON_TEST_0001', 'regular', 1, 2025, 'v1', 1, '2025-07-01T00:00:00Z')
        """,
        (inst_id, f"stu-{inst_id}"),
    )
    repo.insert_ingestion_batch(
        conn,
        {
            "institution_id": inst_id,
            "ingestion_batch_id": f"ing-{inst_id}",
            "template_type": "subject_level",
            "template_version": "0.3.1",
            "source_system": "EXCEL_UPLOAD",
            "original_filename_sanitized": "upload.xlsx",
            "file_sha256": FAKE_SHA,
            "row_count": 1,
            "valid_row_count": 1,
            "rejected_row_count": 0,
            "validation_report_json": "{}",
            "ingested_by_role": "faculty",
            "ingested_at": "2025-08-01T00:00:00Z",
            "retention_expires_at": "2026-08-01",
        },
    )
    conn.execute(
        """
        INSERT INTO subjects (
            institution_id, subject_id, regulation_id, department_id,
            subject_code, subject_name, curriculum_bucket, credits, subject_type
        ) VALUES (?, ?, ?, ?, 'SUBJ_101', 'Test Subject', 'core', 4.0, 'theory')
        """,
        (inst_id, f"subj-{inst_id}", f"reg-{inst_id}", f"dept-{inst_id}"),
    )
    for off_sfx, sem_sfx in (("off1", "sem1"), ("off2", "sem2")):
        conn.execute(
            """
            INSERT INTO course_offerings (
                institution_id, offering_id, subject_id, semester_id, department_id,
                batch_id, ingestion_batch_id, offering_start_date, offering_end_date
            ) VALUES (?, ?, ?, ?, ?, ?, ?, '2025-07-01', '2025-12-20')
            """,
            (
                inst_id,
                f"{off_sfx}-{inst_id}",
                f"subj-{inst_id}",
                f"{sem_sfx}-{inst_id}",
                f"dept-{inst_id}",
                f"batch-{inst_id}",
                f"ing-{inst_id}",
            ),
        )
    conn.execute(
        """
        INSERT INTO semester_enrollments VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 5, 20.0, 0, 0)
        """,
        (
            inst_id,
            f"semenr-{inst_id}",
            f"stu-{inst_id}",
            f"sem1-{inst_id}",
            f"prog-{inst_id}",
            f"dept-{inst_id}",
            f"batch-{inst_id}",
            f"reg-{inst_id}",
            f"ing-{inst_id}",
        ),
    )
    conn.execute(
        """
        INSERT INTO subject_enrollments VALUES (?, ?, ?, ?, ?, ?, NULL, ?, 1, 'regular', '2025-07-05')
        """,
        (
            inst_id,
            f"subenr-{inst_id}",
            f"stu-{inst_id}",
            f"sem1-{inst_id}",
            f"off1-{inst_id}",
            f"reg-{inst_id}",
            f"ing-{inst_id}",
        ),
    )
    for comp_sfx, off_sfx, code in (("comp1", "off1", "C1"), ("comp2", "off2", "C1")):
        conn.execute(
            """
            INSERT INTO assessment_components (
                institution_id, component_id, offering_id, component_code, component_label,
                category, max_score, aggregation_rule, scheduled_date, sequence_order
            ) VALUES (?, ?, ?, ?, 'Internal Exam', 'internal_exam', 25.0, 'sum', '2025-08-10', 1)
            """,
            (inst_id, f"{comp_sfx}-{inst_id}", f"{off_sfx}-{inst_id}", code),
        )


def test_fresh_db_creation_exact_tables_and_pragmas(tmp_path: Path) -> None:
    db_path = tmp_path / "eng.db"
    res = run_migrations(db_path)
    assert res.applied_now == ["0001", "0002"]
    assert res.current_version == "0002"

    conn = get_engineering_connection(db_path)
    try:
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 5000

        tables = _table_names(conn)
        assert EXPECTED_MVP_TABLES.issubset(tables)
        assert EXPECTED_STAGING_TABLES.issubset(tables)
        assert "schema_migrations" in tables
        assert tables == EXPECTED_MVP_TABLES | EXPECTED_STAGING_TABLES | {"schema_migrations"}
        assert tables.isdisjoint(DEFERRED_TABLES)

        applied = get_applied_migrations(conn)
        assert list(applied.keys()) == ["0001", "0002"]
    finally:
        conn.close()


def test_migrations_idempotent_upgrade_atomic_rollback_and_tamper_guard(tmp_path: Path) -> None:
    mig_dir = tmp_path / "migs"
    mig_dir.mkdir()
    src_migs = discover_migrations(MIGRATIONS_DIR)
    shutil.copy2(src_migs[0].path, mig_dir / src_migs[0].path.name)

    db_path = tmp_path / "upgrade.db"
    # Step 1: Apply only 0001
    r1 = run_migrations(db_path, migrations_dir=mig_dir)
    assert r1.applied_now == ["0001"]
    assert r1.current_version == "0001"

    # Step 2: Add 0002 -> upgrade existing DB
    shutil.copy2(src_migs[1].path, mig_dir / src_migs[1].path.name)
    r2 = run_migrations(db_path, migrations_dir=mig_dir)
    assert r2.applied_now == ["0002"]
    assert r2.already_applied == ["0001"]

    # Step 3: Re-run -> pure no-op
    r3 = run_migrations(db_path, migrations_dir=mig_dir)
    assert r3.applied_now == []
    assert r3.already_applied == ["0001", "0002"]

    # Step 4: Failing 0003 migration rolls back completely (zero partial table or history entry)
    bad_sql = mig_dir / "0003_broken.sql"
    bad_sql.write_text(
        "CREATE TABLE should_not_exist (id TEXT PRIMARY KEY);\n"
        "INVALID SQL STATEMENT HERE;\n",
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError, match="rolled back cleanly"):
        run_migrations(db_path, migrations_dir=mig_dir)
    conn = get_engineering_connection(db_path)
    try:
        assert "should_not_exist" not in _table_names(conn)
        assert list(get_applied_migrations(conn).keys()) == ["0001", "0002"]
    finally:
        conn.close()

    # Step 5: Modifying an already-applied migration triggers checksum mismatch error
    bad_sql.unlink()
    m1 = mig_dir / src_migs[0].path.name
    m1.write_text(m1.read_text(encoding="utf-8") + "\n-- tampered\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="checksum mismatch"):
        run_migrations(db_path, migrations_dir=mig_dir)


def test_foreign_keys_and_composite_constraints(tmp_path: Path) -> None:
    db_path = tmp_path / "fk.db"
    run_migrations(db_path)
    with engineering_db_session(db_path, immediate=True) as conn:
        _seed_minimal_hierarchy(conn, "inst-1")
        _seed_minimal_hierarchy(conn, "inst-2")

        # Cross-tenant FK rejected
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO subjects (
                    institution_id, subject_id, regulation_id, subject_code,
                    subject_name, curriculum_bucket, credits, subject_type
                ) VALUES ('inst-1', 'bad-subj', 'reg-inst-2', 'SUB_X', 'Bad', 'core', 3.0, 'theory')
                """
            )

        # Offering-semester mismatch on subject_enrollments rejected (sem1 vs off2 in sem2)
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO subject_enrollments VALUES (
                    'inst-1', 'bad-enr', 'stu-inst-1', 'sem1-inst-1', 'off2-inst-1',
                    'reg-inst-1', NULL, 'ing-inst-1', 1, 'regular', '2025-07-06'
                )
                """
            )

        # Cross-offering component mismatch on assessment_records rejected (off1 vs comp2 belonging to off2)
        with pytest.raises(sqlite3.IntegrityError):
            repo.insert_assessment_record(
                conn,
                {
                    "institution_id": "inst-1",
                    "assessment_record_id": "bad-ar",
                    "offering_id": "off1-inst-1",
                    "subject_enrollment_id": "subenr-inst-1",
                    "component_id": "comp2-inst-1",
                    "ingestion_batch_id": "ing-inst-1",
                    "attempt_seq": 1,
                    "is_initial_attempt": True,
                    "max_score_at_entry": 25.0,
                    "attempt_status": "absent",
                    "recorded_at": "2025-08-12T00:00:00Z",
                    "source_system": "EXCEL_UPLOAD",
                },
            )


def test_immutable_attempts_revisions_and_temporal_separation(tmp_path: Path) -> None:
    db_path = tmp_path / "academic.db"
    run_migrations(db_path)

    # Confirm repository exposes NO update/overwrite/delete helpers for immutable academic records.
    repo_names = [n for n in dir(repo) if not n.startswith("_")]
    assert not any(n.startswith(("update_", "overwrite_", "delete_")) for n in repo_names)

    with engineering_db_session(db_path, immediate=True) as conn:
        _seed_minimal_hierarchy(conn, "inst-1")

        # Attempt 1: absent on Day 30 (raw_score NULL)
        repo.insert_assessment_record(
            conn,
            {
                "institution_id": "inst-1",
                "assessment_record_id": "ar-1",
                "offering_id": "off1-inst-1",
                "subject_enrollment_id": "subenr-inst-1",
                "component_id": "comp1-inst-1",
                "ingestion_batch_id": "ing-inst-1",
                "attempt_seq": 1,
                "is_initial_attempt": True,
                "is_retake": False,
                "raw_score": None,
                "max_score_at_entry": 25.0,
                "attempt_status": "absent",
                "submitted_at": None,
                "graded_at": "2025-08-11T10:00:00Z",
                "recorded_at": "2025-08-11T12:00:00Z",
                "source_system": "EXCEL_UPLOAD",
            },
        )
        # Attempt 2: makeup retake on Day 65
        repo.insert_assessment_record(
            conn,
            {
                "institution_id": "inst-1",
                "assessment_record_id": "ar-2",
                "offering_id": "off1-inst-1",
                "subject_enrollment_id": "subenr-inst-1",
                "component_id": "comp1-inst-1",
                "ingestion_batch_id": "ing-inst-1",
                "attempt_seq": 2,
                "is_initial_attempt": False,
                "is_retake": True,
                "retake_timestamp": "2025-09-15T09:00:00Z",
                "raw_score": 19.0,
                "max_score_at_entry": 25.0,
                "normalized_score_pct": 76.0,
                "attempt_status": "scored",
                "submitted_at": "2025-09-15T10:00:00Z",
                "graded_at": "2025-09-16T10:00:00Z",
                "recorded_at": "2025-09-16T12:00:00Z",
                "source_system": "MANUAL_ENTRY",
            },
        )
        # Attempt 25: proves NO arbitrary max=20 cap exists in DB
        repo.insert_assessment_record(
            conn,
            {
                "institution_id": "inst-1",
                "assessment_record_id": "ar-25",
                "offering_id": "off1-inst-1",
                "subject_enrollment_id": "subenr-inst-1",
                "component_id": "comp1-inst-1",
                "ingestion_batch_id": "ing-inst-1",
                "attempt_seq": 25,
                "is_initial_attempt": False,
                "is_retake": True,
                "retake_timestamp": "2025-10-01T09:00:00Z",
                "raw_score": 21.0,
                "max_score_at_entry": 25.0,
                "normalized_score_pct": 84.0,
                "attempt_status": "scored",
                "recorded_at": "2025-10-01T12:00:00Z",
                "source_system": "MANUAL_ENTRY",
            },
        )
        attempts = repo.list_assessment_attempts(conn, "inst-1", "subenr-inst-1", "comp1-inst-1")
        assert [a["attempt_seq"] for a in attempts] == [1, 2, 25]
        assert attempts[1]["retake_timestamp"] != attempts[1]["graded_at"] != attempts[1]["recorded_at"]

        # Duplicate attempt_seq rejected
        with pytest.raises(sqlite3.IntegrityError):
            repo.insert_assessment_record(
                conn,
                {
                    "institution_id": "inst-1",
                    "assessment_record_id": "ar-dup",
                    "offering_id": "off1-inst-1",
                    "subject_enrollment_id": "subenr-inst-1",
                    "component_id": "comp1-inst-1",
                    "ingestion_batch_id": "ing-inst-1",
                    "attempt_seq": 1,
                    "is_initial_attempt": False,
                    "is_retake": True,
                    "retake_timestamp": "2025-09-20T09:00:00Z",
                    "max_score_at_entry": 25.0,
                    "attempt_status": "absent",
                    "recorded_at": "2025-09-20T12:00:00Z",
                    "source_system": "MANUAL_ENTRY",
                },
            )

        # Second is_initial_attempt=1 rejected by partial unique index
        with pytest.raises(sqlite3.IntegrityError):
            repo.insert_assessment_record(
                conn,
                {
                    "institution_id": "inst-1",
                    "assessment_record_id": "ar-init2",
                    "offering_id": "off1-inst-1",
                    "subject_enrollment_id": "subenr-inst-1",
                    "component_id": "comp1-inst-1",
                    "ingestion_batch_id": "ing-inst-1",
                    "attempt_seq": 3,
                    "is_initial_attempt": True,
                    "is_retake": False,
                    "max_score_at_entry": 25.0,
                    "attempt_status": "absent",
                    "recorded_at": "2025-09-21T12:00:00Z",
                    "source_system": "MANUAL_ENTRY",
                },
            )

        # raw_score on non-scored status rejected
        with pytest.raises(sqlite3.IntegrityError):
            repo.insert_assessment_record(
                conn,
                {
                    "institution_id": "inst-1",
                    "assessment_record_id": "ar-bad-score",
                    "offering_id": "off1-inst-1",
                    "subject_enrollment_id": "subenr-inst-1",
                    "component_id": "comp1-inst-1",
                    "ingestion_batch_id": "ing-inst-1",
                    "attempt_seq": 4,
                    "is_initial_attempt": False,
                    "is_retake": True,
                    "retake_timestamp": "2025-09-22T09:00:00Z",
                    "raw_score": 0.0,
                    "max_score_at_entry": 25.0,
                    "attempt_status": "absent",
                    "recorded_at": "2025-09-22T12:00:00Z",
                    "source_system": "MANUAL_ENTRY",
                },
            )

        # Final semester outcomes: preserve initial + revaluation revisions
        repo.insert_final_semester_outcome(
            conn,
            {
                "institution_id": "inst-1",
                "semester_outcome_id": "fso-1",
                "semester_enrollment_id": "semenr-inst-1",
                "ingestion_batch_id": "ing-inst-1",
                "outcome_revision_seq": 1,
                "outcome_event_type": "initial_declaration",
                "is_initial_declaration": True,
                "sgpa": 7.5,
                "cgpa_after_term": 7.5,
                "credits_registered": 20.0,
                "credits_earned": 16.0,
                "subjects_passed": 4,
                "subjects_failed": 1,
                "new_backlogs_count": 1,
                "cumulative_backlogs_after_term": 1,
                "semester_result_status": "pass_with_backlogs",
                "outcome_recorded_at": "2026-02-20T00:00:00Z",
                "academic_rule_version": "REG_TEST:1.0",
            },
        )
        repo.insert_final_semester_outcome(
            conn,
            {
                "institution_id": "inst-1",
                "semester_outcome_id": "fso-2",
                "semester_enrollment_id": "semenr-inst-1",
                "ingestion_batch_id": "ing-inst-1",
                "outcome_revision_seq": 2,
                "outcome_event_type": "revaluation",
                "is_initial_declaration": False,
                "sgpa": 8.2,
                "cgpa_after_term": 8.2,
                "credits_registered": 20.0,
                "credits_earned": 20.0,
                "subjects_passed": 5,
                "subjects_failed": 0,
                "new_backlogs_count": 0,
                "cumulative_backlogs_after_term": 0,
                "semester_result_status": "pass_all",
                "outcome_recorded_at": "2026-05-10T00:00:00Z",
                "academic_rule_version": "REG_TEST:1.0",
            },
        )
        revs = repo.list_final_semester_outcomes(conn, "inst-1", "semenr-inst-1")
        assert [r["outcome_revision_seq"] for r in revs] == [1, 2]
        assert revs[0]["outcome_event_type"] == "initial_declaration"
        assert revs[1]["outcome_event_type"] == "revaluation"

        # Second is_initial_declaration=1 rejected
        with pytest.raises(sqlite3.IntegrityError):
            repo.insert_final_semester_outcome(
                conn,
                {
                    "institution_id": "inst-1",
                    "semester_outcome_id": "fso-dup-init",
                    "semester_enrollment_id": "semenr-inst-1",
                    "ingestion_batch_id": "ing-inst-1",
                    "outcome_revision_seq": 3,
                    "outcome_event_type": "correction",
                    "is_initial_declaration": True,
                    "credits_registered": 20.0,
                    "credits_earned": 20.0,
                    "subjects_passed": 5,
                    "subjects_failed": 0,
                    "new_backlogs_count": 0,
                    "cumulative_backlogs_after_term": 0,
                    "semester_result_status": "pass_all",
                    "outcome_recorded_at": "2026-05-11T00:00:00Z",
                    "academic_rule_version": "REG_TEST:1.0",
                },
            )


def test_staging_tables_lifecycle_ownership_and_expiry(tmp_path: Path) -> None:
    db_path = tmp_path / "staging.db"
    run_migrations(db_path)
    with engineering_db_session(db_path, immediate=True) as conn:
        _seed_minimal_hierarchy(conn, "inst-1")

        # Valid staging batch
        repo.create_staging_batch(
            conn,
            {
                "institution_id": "inst-1",
                "staging_batch_id": "sb-1",
                "source_type": "EXCEL_UPLOAD",
                "template_type": "subject_level",
                "template_version": "0.3.1",
                "file_sha256": FAKE_SHA,
                "submitted_by_faculty_id": "fac-001",
                "idempotency_key": "idem-1",
                "validation_status": "FAILED",
                "lifecycle_status": "VALIDATION_FAILED",
                "created_at": "2026-01-01T00:00:00Z",
                "updated_at": "2026-01-01T00:05:00Z",
                "expires_at": "2026-01-08T00:00:00Z",
            },
        )
        repo.add_staging_row(
            conn,
            {
                "institution_id": "inst-1",
                "staging_row_id": "sr-1",
                "staging_batch_id": "sb-1",
                "target_entity": "Assessment_Marks",
                "sheet_name": "Assessment_Marks",
                "source_row_number": 2,
                "anonymous_student_id": "ANON_TEST_0001",
                "raw_payload_json": "{}",
                "record_state": "INVALID",
                "validation_status": "ERROR",
                "blocking_error_count": 1,
                "created_at": "2026-01-01T00:05:00Z",
            },
        )
        loaded = repo.get_staging_batch(conn, "inst-1", "sb-1")
        assert loaded is not None and loaded["submitted_by_faculty_id"] == "fac-001"

        # Client-only DRAFT_UNSUBMITTED is rejected by server-side CHECK constraint
        with pytest.raises(sqlite3.IntegrityError):
            repo.create_staging_batch(
                conn,
                {
                    "institution_id": "inst-1",
                    "staging_batch_id": "sb-draft",
                    "source_type": "MANUAL_ENTRY",
                    "submitted_by_faculty_id": "fac-001",
                    "validation_status": "PENDING",
                    "lifecycle_status": "DRAFT_UNSUBMITTED",
                    "created_at": "2026-01-01T00:00:00Z",
                    "updated_at": "2026-01-01T00:00:00Z",
                    "expires_at": "2026-01-08T00:00:00Z",
                },
            )

        # Duplicate idempotency key rejected
        with pytest.raises(sqlite3.IntegrityError):
            repo.create_staging_batch(
                conn,
                {
                    "institution_id": "inst-1",
                    "staging_batch_id": "sb-dup-idem",
                    "source_type": "MANUAL_ENTRY",
                    "submitted_by_faculty_id": "fac-001",
                    "idempotency_key": "idem-1",
                    "validation_status": "PENDING",
                    "lifecycle_status": "RECEIVED",
                    "created_at": "2026-01-01T00:00:00Z",
                    "updated_at": "2026-01-01T00:00:00Z",
                    "expires_at": "2026-01-08T00:00:00Z",
                },
            )

        # Invalid batch FK on staging row rejected
        with pytest.raises(sqlite3.IntegrityError):
            repo.add_staging_row(
                conn,
                {
                    "institution_id": "inst-1",
                    "staging_row_id": "sr-orphan",
                    "staging_batch_id": "no-such-batch",
                    "target_entity": "Assessment_Marks",
                    "raw_payload_json": "{}",
                    "record_state": "PARSED",
                    "validation_status": "PENDING",
                    "created_at": "2026-01-01T00:00:00Z",
                },
            )

        # Expired batch detection works
        expired = repo.list_expired_staging_batches(conn, "inst-1", "2026-01-09T00:00:00Z")
        assert [b["staging_batch_id"] for b in expired] == ["sb-1"]


def test_strict_isolation_from_oulad_database() -> None:
    assert app_config.DB_PATH.name == "academic_risk.db"
    assert app_config.ENGINEERING_DB_PATH.name == "engineering_college.db"
    assert app_config.DB_PATH.resolve() != app_config.ENGINEERING_DB_PATH.resolve()
    assert DEFAULT_ENGINEERING_DB_PATH.resolve() == app_config.ENGINEERING_DB_PATH.resolve()

    with pytest.raises(ValueError, match="protected OULAD/legacy database"):
        resolve_engineering_db_path(app_config.DB_PATH)
    with pytest.raises(ValueError, match="protected OULAD/legacy database"):
        run_migrations(app_config.DB_PATH)

