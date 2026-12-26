"""Minimal SQLite repository foundation for the Engineering College domain.

Design boundaries:
- Zero ORM framework and zero academic business-rule validation logic here.
- Every operation is explicitly scoped by `institution_id`.
- Append-only immutability on `assessment_records`, `attendance_records`,
  `final_subject_outcomes`, and `final_semester_outcomes`: NO update/overwrite methods exist.
- Explicit transaction control via caller-supplied sqlite3.Connection (inside engineering_db_session).
"""

from __future__ import annotations

import sqlite3
from typing import Any


def insert_institution(conn: sqlite3.Connection, row: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO institutions (
            institution_id, institution_code, display_name, country_code,
            timezone, status, data_retention_days, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            row["institution_id"],
            row["institution_code"],
            row["display_name"],
            row["country_code"],
            row["timezone"],
            row["status"],
            row["data_retention_days"],
            row["created_at"],
        ),
    )


def get_institution(conn: sqlite3.Connection, institution_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM institutions WHERE institution_id = ?",
        (institution_id,),
    ).fetchone()


def insert_ingestion_batch(conn: sqlite3.Connection, row: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO data_ingestion_batches (
            institution_id, ingestion_batch_id, template_type, template_version,
            source_system, original_filename_sanitized, file_sha256,
            deidentification_version, ethics_approval_ref,
            row_count, valid_row_count, rejected_row_count,
            validation_report_json, ingested_by_role, ingested_at, retention_expires_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            row["institution_id"],
            row["ingestion_batch_id"],
            row["template_type"],
            row["template_version"],
            row["source_system"],
            row["original_filename_sanitized"],
            row["file_sha256"],
            row.get("deidentification_version"),
            row.get("ethics_approval_ref"),
            row["row_count"],
            row["valid_row_count"],
            row["rejected_row_count"],
            row["validation_report_json"],
            row["ingested_by_role"],
            row["ingested_at"],
            row["retention_expires_at"],
        ),
    )


def insert_assessment_record(conn: sqlite3.Connection, row: dict[str, Any]) -> None:
    """Append-only insert for assessment_records (never overwrites prior attempts)."""
    conn.execute(
        """
        INSERT INTO assessment_records (
            institution_id, assessment_record_id, offering_id, subject_enrollment_id,
            component_id, ingestion_batch_id, attempt_seq, is_initial_attempt,
            is_retake, retake_timestamp, raw_score, max_score_at_entry,
            normalized_score_pct, attempt_status, submitted_at, graded_at,
            recorded_at, source_system
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            row["institution_id"],
            row["assessment_record_id"],
            row["offering_id"],
            row["subject_enrollment_id"],
            row["component_id"],
            row["ingestion_batch_id"],
            row["attempt_seq"],
            int(bool(row["is_initial_attempt"])),
            int(bool(row.get("is_retake", False))),
            row.get("retake_timestamp"),
            row.get("raw_score"),
            row["max_score_at_entry"],
            row.get("normalized_score_pct"),
            row["attempt_status"],
            row.get("submitted_at"),
            row.get("graded_at"),
            row["recorded_at"],
            row["source_system"],
        ),
    )


def list_assessment_attempts(
    conn: sqlite3.Connection,
    institution_id: str,
    subject_enrollment_id: str,
    component_id: str,
) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT * FROM assessment_records
        WHERE institution_id = ?
          AND subject_enrollment_id = ?
          AND component_id = ?
        ORDER BY attempt_seq ASC
        """,
        (institution_id, subject_enrollment_id, component_id),
    ).fetchall()


def insert_final_subject_outcome(conn: sqlite3.Connection, row: dict[str, Any]) -> None:
    """Append-only insert for final_subject_outcomes (preserves all outcome types/attempts)."""
    conn.execute(
        """
        INSERT INTO final_subject_outcomes (
            institution_id, outcome_id, subject_enrollment_id, ingestion_batch_id,
            outcome_type, outcome_attempt_seq, is_primary_first_sit,
            internal_final_score, internal_final_max, external_final_score, external_final_max,
            grace_marks_added, moderation_adjustment, total_score_raw, total_score_pct,
            letter_grade, grade_point, credits_earned, result_status,
            outcome_recorded_at, academic_rule_version
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            row["institution_id"],
            row["outcome_id"],
            row["subject_enrollment_id"],
            row["ingestion_batch_id"],
            row["outcome_type"],
            row["outcome_attempt_seq"],
            int(bool(row["is_primary_first_sit"])),
            row.get("internal_final_score"),
            row.get("internal_final_max"),
            row.get("external_final_score"),
            row.get("external_final_max"),
            row.get("grace_marks_added", 0.0),
            row.get("moderation_adjustment", 0.0),
            row.get("total_score_raw"),
            row.get("total_score_pct"),
            row.get("letter_grade"),
            row.get("grade_point"),
            row["credits_earned"],
            row["result_status"],
            row["outcome_recorded_at"],
            row["academic_rule_version"],
        ),
    )


def insert_final_semester_outcome(conn: sqlite3.Connection, row: dict[str, Any]) -> None:
    """Append-only insert for final_semester_outcomes (preserves all revision history)."""
    conn.execute(
        """
        INSERT INTO final_semester_outcomes (
            institution_id, semester_outcome_id, semester_enrollment_id, ingestion_batch_id,
            outcome_revision_seq, outcome_event_type, is_initial_declaration,
            sgpa, cgpa_after_term, credits_registered, credits_earned,
            subjects_passed, subjects_failed, new_backlogs_count,
            cumulative_backlogs_after_term, semester_result_status, detention_reason,
            outcome_recorded_at, academic_rule_version
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            row["institution_id"],
            row["semester_outcome_id"],
            row["semester_enrollment_id"],
            row["ingestion_batch_id"],
            row["outcome_revision_seq"],
            row["outcome_event_type"],
            int(bool(row["is_initial_declaration"])),
            row.get("sgpa"),
            row.get("cgpa_after_term"),
            row["credits_registered"],
            row["credits_earned"],
            row["subjects_passed"],
            row["subjects_failed"],
            row["new_backlogs_count"],
            row["cumulative_backlogs_after_term"],
            row["semester_result_status"],
            row.get("detention_reason"),
            row["outcome_recorded_at"],
            row["academic_rule_version"],
        ),
    )


def list_final_semester_outcomes(
    conn: sqlite3.Connection,
    institution_id: str,
    semester_enrollment_id: str,
) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT * FROM final_semester_outcomes
        WHERE institution_id = ?
          AND semester_enrollment_id = ?
        ORDER BY outcome_revision_seq ASC
        """,
        (institution_id, semester_enrollment_id),
    ).fetchall()


def create_staging_batch(conn: sqlite3.Connection, row: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO ingestion_staging_batches (
            institution_id, staging_batch_id, source_type, template_type,
            template_version, original_filename_sanitized, file_sha256,
            regulation_id, config_checksum_sha256, submitted_by_faculty_id,
            authorized_department_code, authorized_offering_id,
            approved_by_faculty_id, approved_at, idempotency_key,
            validation_status, lifecycle_status, row_count, valid_row_count,
            blocking_error_count, warning_count, validation_summary_json,
            committed_ingestion_batch_id, superseded_by_batch_id,
            created_at, updated_at, expires_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            row["institution_id"],
            row["staging_batch_id"],
            row["source_type"],
            row.get("template_type"),
            row.get("template_version"),
            row.get("original_filename_sanitized"),
            row.get("file_sha256"),
            row.get("regulation_id"),
            row.get("config_checksum_sha256"),
            row["submitted_by_faculty_id"],
            row.get("authorized_department_code"),
            row.get("authorized_offering_id"),
            row.get("approved_by_faculty_id"),
            row.get("approved_at"),
            row.get("idempotency_key"),
            row["validation_status"],
            row["lifecycle_status"],
            row.get("row_count", 0),
            row.get("valid_row_count", 0),
            row.get("blocking_error_count", 0),
            row.get("warning_count", 0),
            row.get("validation_summary_json", "{}"),
            row.get("committed_ingestion_batch_id"),
            row.get("superseded_by_batch_id"),
            row["created_at"],
            row["updated_at"],
            row["expires_at"],
        ),
    )


def get_staging_batch(
    conn: sqlite3.Connection,
    institution_id: str,
    staging_batch_id: str,
) -> sqlite3.Row | None:
    return conn.execute(
        """
        SELECT * FROM ingestion_staging_batches
        WHERE institution_id = ? AND staging_batch_id = ?
        """,
        (institution_id, staging_batch_id),
    ).fetchone()


def add_staging_row(conn: sqlite3.Connection, row: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO ingestion_staging_rows (
            institution_id, staging_row_id, staging_batch_id, target_entity,
            sheet_name, source_row_number, anonymous_student_id, natural_key_hint,
            raw_payload_json, normalized_payload_json, record_state,
            validation_status, blocking_error_count, warning_count, issues_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            row["institution_id"],
            row["staging_row_id"],
            row["staging_batch_id"],
            row["target_entity"],
            row.get("sheet_name"),
            row.get("source_row_number"),
            row.get("anonymous_student_id"),
            row.get("natural_key_hint"),
            row["raw_payload_json"],
            row.get("normalized_payload_json"),
            row["record_state"],
            row["validation_status"],
            row.get("blocking_error_count", 0),
            row.get("warning_count", 0),
            row.get("issues_json", "[]"),
            row["created_at"],
        ),
    )


def list_expired_staging_batches(
    conn: sqlite3.Connection,
    institution_id: str,
    as_of_utc_iso: str,
) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT * FROM ingestion_staging_batches
        WHERE institution_id = ?
          AND expires_at <= ?
          AND lifecycle_status NOT IN ('COMMITTED', 'CANCELLED', 'EXPIRED', 'SUPERSEDED')
        ORDER BY expires_at ASC
        """,
        (institution_id, as_of_utc_iso),
    ).fetchall()

