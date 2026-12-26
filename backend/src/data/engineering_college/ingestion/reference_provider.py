"""Read-only, institution-scoped reference data providers for Stage 5/7 validation."""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from ..db import resolve_engineering_db_path

_VER_NUM_RE = re.compile(r"\d+")


def _version_sort_key(version: str) -> tuple[int, ...]:
    """Natural numeric sort key so '10.0' sorts after '2.0' (fixes L-3)."""
    nums = _VER_NUM_RE.findall(version or "")
    return tuple(int(n) for n in nums) if nums else (0,)


@dataclass(frozen=True)
class ExistingAttempt:
    attempt_seq: int
    is_initial_attempt: bool
    attempt_status: str
    raw_score: float | None
    max_score_at_entry: float | None
    retake_date: str | None = None
    submitted_date: str | None = None
    graded_date: str | None = None


@dataclass(frozen=True)
class ExistingSubjectOutcome:
    outcome_type: str
    outcome_attempt_seq: int
    is_primary_first_sit: bool
    result_status: str
    total_score_raw: float | None
    letter_grade: str | None = None
    grade_point: float | None = None
    credits_earned: float | None = None
    grace_marks_added: float | None = None
    moderation_adjustment: float | None = None


@dataclass(frozen=True)
class ExistingSemesterOutcome:
    outcome_revision_seq: int
    outcome_event_type: str
    is_initial_declaration: bool
    semester_result_status: str
    sgpa: float | None
    cgpa_after_term: float | None = None
    credits_earned: float | None = None
    subjects_passed: int | None = None
    subjects_failed: int | None = None


class NaturalKeyResolver(Protocol):
    """Explicit tenant-scoped resolver mapping natural template keys to canonical UUID PKs.

    The approved v0.3.0-draft SQLite schema stores UUID PKs (`offering_id`, `semester_id`)
    without `offering_code` / `semester_label` columns. Never compare natural keys directly
    against UUID columns — supply an explicit resolver mapping until migration 0003 is approved.
    """

    def resolve_offering_id(self, institution_id: str, offering_code: str) -> str | None: ...
    def resolve_semester_id(self, institution_id: str, semester_label: str) -> str | None: ...


@dataclass
class ExplicitMappingKeyResolver:
    """Explicit in-memory tenant-scoped mapping from (institution_id, natural_key) -> UUID."""

    offering_ids: dict[tuple[str, str], str] = field(default_factory=dict)
    semester_ids: dict[tuple[str, str], str] = field(default_factory=dict)

    def resolve_offering_id(self, institution_id: str, offering_code: str) -> str | None:
        return self.offering_ids.get((institution_id, offering_code))

    def resolve_semester_id(self, institution_id: str, semester_label: str) -> str | None:
        return self.semester_ids.get((institution_id, semester_label))


class ReferenceDataProvider(Protocol):
    """Read-only tenant-scoped lookup interface (zero writes allowed)."""

    def has_institution(self, institution_id: str) -> bool: ...
    def get_regulation_config(self, institution_id: str, regulation_code: str) -> tuple[dict[str, Any] | None, str | None]: ...
    def offering_exists(self, institution_id: str, offering_code: str) -> bool: ...
    def get_component_max_score(self, institution_id: str, offering_code: str, component_code: str) -> tuple[bool, float | None]: ...
    def enrollment_exists(self, institution_id: str, anonymous_student_id: str, offering_code: str) -> bool: ...
    def semester_enrollment_exists(self, institution_id: str, anonymous_student_id: str, semester_label: str) -> bool: ...
    def get_existing_attempts(
        self, institution_id: str, anonymous_student_id: str, offering_code: str, component_code: str
    ) -> list[ExistingAttempt]: ...
    def get_existing_subject_outcomes(
        self, institution_id: str, anonymous_student_id: str, offering_code: str
    ) -> list[ExistingSubjectOutcome]: ...
    def get_existing_semester_outcomes(
        self, institution_id: str, anonymous_student_id: str, semester_label: str
    ) -> list[ExistingSemesterOutcome]: ...
    def file_sha256_committed(self, institution_id: str, file_sha256: str) -> bool: ...


@dataclass
class InMemoryReferenceProvider:
    """Mockable tenant-scoped read-only provider for unit and parity tests."""

    institutions: set[str] = field(default_factory=set)
    regulations: dict[tuple[str, str], tuple[dict[str, Any], str | None]] = field(default_factory=dict)
    offerings: set[tuple[str, str]] = field(default_factory=set)
    components: dict[tuple[str, str, str], float | None] = field(default_factory=dict)
    enrollments: set[tuple[str, str, str]] = field(default_factory=set)
    semester_enrollments: set[tuple[str, str, str]] = field(default_factory=set)
    attempts: dict[tuple[str, str, str, str], list[ExistingAttempt]] = field(default_factory=dict)
    subject_outcomes: dict[tuple[str, str, str], list[ExistingSubjectOutcome]] = field(default_factory=dict)
    semester_outcomes: dict[tuple[str, str, str], list[ExistingSemesterOutcome]] = field(default_factory=dict)
    committed_file_hashes: set[tuple[str, str]] = field(default_factory=set)

    def has_institution(self, institution_id: str) -> bool:
        return institution_id in self.institutions

    def get_regulation_config(self, institution_id: str, regulation_code: str) -> tuple[dict[str, Any] | None, str | None]:
        return self.regulations.get((institution_id, regulation_code), (None, None))

    def offering_exists(self, institution_id: str, offering_code: str) -> bool:
        return (institution_id, offering_code) in self.offerings

    def get_component_max_score(self, institution_id: str, offering_code: str, component_code: str) -> tuple[bool, float | None]:
        key = (institution_id, offering_code, component_code)
        if key not in self.components:
            return False, None
        return True, self.components[key]

    def enrollment_exists(self, institution_id: str, anonymous_student_id: str, offering_code: str) -> bool:
        return (institution_id, anonymous_student_id, offering_code) in self.enrollments

    def semester_enrollment_exists(self, institution_id: str, anonymous_student_id: str, semester_label: str) -> bool:
        return (institution_id, anonymous_student_id, semester_label) in self.semester_enrollments

    def get_existing_attempts(
        self, institution_id: str, anonymous_student_id: str, offering_code: str, component_code: str
    ) -> list[ExistingAttempt]:
        return list(self.attempts.get((institution_id, anonymous_student_id, offering_code, component_code), []))

    def get_existing_subject_outcomes(
        self, institution_id: str, anonymous_student_id: str, offering_code: str
    ) -> list[ExistingSubjectOutcome]:
        return list(self.subject_outcomes.get((institution_id, anonymous_student_id, offering_code), []))

    def get_existing_semester_outcomes(
        self, institution_id: str, anonymous_student_id: str, semester_label: str
    ) -> list[ExistingSemesterOutcome]:
        return list(self.semester_outcomes.get((institution_id, anonymous_student_id, semester_label), []))

    def file_sha256_committed(self, institution_id: str, file_sha256: str) -> bool:
        return (institution_id, file_sha256) in self.committed_file_hashes


def _iso_date_prefix(ts: str | None) -> str | None:
    if not ts:
        return None
    return ts[:10] if len(ts) >= 10 else ts


class SQLiteReferenceProvider:
    """Strictly read-only SQLite provider scoped to ENGINEERING_DB_PATH (refuses academic_risk.db).

    Resolves natural template keys (`offering_code`, `semester_label`) strictly through the
    supplied `NaturalKeyResolver` — never compares natural keys directly against UUID PKs.
    Uses contextlib.closing() so every SQLite connection is deterministically closed (L-4).
    """

    def __init__(
        self,
        db_path: Path | str | None = None,
        *,
        key_resolver: NaturalKeyResolver | None = None,
    ) -> None:
        self.db_path = resolve_engineering_db_path(db_path)
        self.key_resolver = key_resolver or ExplicitMappingKeyResolver()

    def _connect_ro(self) -> sqlite3.Connection:
        uri = f"{self.db_path.as_uri()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only = ON;")
        return conn

    def has_institution(self, institution_id: str) -> bool:
        with closing(self._connect_ro()) as conn:
            row = conn.execute(
                "SELECT 1 FROM institutions WHERE institution_id = ?",
                (institution_id,),
            ).fetchone()
            return row is not None

    def get_regulation_config(self, institution_id: str, regulation_code: str) -> tuple[dict[str, Any] | None, str | None]:
        with closing(self._connect_ro()) as conn:
            rows = conn.execute(
                """
                SELECT version, config_json, config_checksum_sha256
                FROM academic_regulations
                WHERE institution_id = ? AND regulation_code = ? AND is_active = 1
                """,
                (institution_id, regulation_code),
            ).fetchall()
            if not rows:
                return None, None
            best = max(rows, key=lambda r: _version_sort_key(r["version"]))
            return json.loads(best["config_json"]), best["config_checksum_sha256"]

    def offering_exists(self, institution_id: str, offering_code: str) -> bool:
        offering_id = self.key_resolver.resolve_offering_id(institution_id, offering_code)
        if not offering_id:
            return False
        with closing(self._connect_ro()) as conn:
            row = conn.execute(
                "SELECT 1 FROM course_offerings WHERE institution_id = ? AND offering_id = ?",
                (institution_id, offering_id),
            ).fetchone()
            return row is not None

    def get_component_max_score(self, institution_id: str, offering_code: str, component_code: str) -> tuple[bool, float | None]:
        offering_id = self.key_resolver.resolve_offering_id(institution_id, offering_code)
        if not offering_id:
            return False, None
        with closing(self._connect_ro()) as conn:
            row = conn.execute(
                """
                SELECT max_score FROM assessment_components
                WHERE institution_id = ? AND offering_id = ? AND component_code = ?
                """,
                (institution_id, offering_id, component_code),
            ).fetchone()
            if not row:
                return False, None
            return True, row["max_score"]

    def enrollment_exists(self, institution_id: str, anonymous_student_id: str, offering_code: str) -> bool:
        offering_id = self.key_resolver.resolve_offering_id(institution_id, offering_code)
        if not offering_id:
            return False
        with closing(self._connect_ro()) as conn:
            row = conn.execute(
                """
                SELECT 1
                FROM subject_enrollments se
                JOIN student_records sr
                  ON sr.institution_id = se.institution_id AND sr.student_key = se.student_key
                WHERE se.institution_id = ? AND sr.anonymous_student_id = ? AND se.offering_id = ?
                """,
                (institution_id, anonymous_student_id, offering_id),
            ).fetchone()
            return row is not None

    def semester_enrollment_exists(self, institution_id: str, anonymous_student_id: str, semester_label: str) -> bool:
        semester_id = self.key_resolver.resolve_semester_id(institution_id, semester_label)
        if not semester_id:
            return False
        with closing(self._connect_ro()) as conn:
            row = conn.execute(
                """
                SELECT 1
                FROM semester_enrollments se
                JOIN student_records sr
                  ON sr.institution_id = se.institution_id AND sr.student_key = se.student_key
                WHERE se.institution_id = ? AND sr.anonymous_student_id = ? AND se.semester_id = ?
                """,
                (institution_id, anonymous_student_id, semester_id),
            ).fetchone()
            return row is not None

    def get_existing_attempts(
        self, institution_id: str, anonymous_student_id: str, offering_code: str, component_code: str
    ) -> list[ExistingAttempt]:
        offering_id = self.key_resolver.resolve_offering_id(institution_id, offering_code)
        if not offering_id:
            return []
        with closing(self._connect_ro()) as conn:
            rows = conn.execute(
                """
                SELECT ar.attempt_seq, ar.is_initial_attempt, ar.attempt_status,
                       ar.raw_score, ar.max_score_at_entry,
                       ar.retake_timestamp, ar.submitted_at, ar.graded_at
                FROM assessment_records ar
                JOIN subject_enrollments se
                  ON se.institution_id = ar.institution_id AND se.subject_enrollment_id = ar.subject_enrollment_id
                JOIN student_records sr
                  ON sr.institution_id = se.institution_id AND sr.student_key = se.student_key
                JOIN assessment_components ac
                  ON ac.institution_id = ar.institution_id AND ac.component_id = ar.component_id
                WHERE ar.institution_id = ? AND sr.anonymous_student_id = ?
                  AND ar.offering_id = ? AND ac.component_code = ?
                ORDER BY ar.attempt_seq ASC
                """,
                (institution_id, anonymous_student_id, offering_id, component_code),
            ).fetchall()
            return [
                ExistingAttempt(
                    attempt_seq=r["attempt_seq"],
                    is_initial_attempt=bool(r["is_initial_attempt"]),
                    attempt_status=r["attempt_status"],
                    raw_score=r["raw_score"],
                    max_score_at_entry=r["max_score_at_entry"],
                    retake_date=_iso_date_prefix(r["retake_timestamp"]),
                    submitted_date=_iso_date_prefix(r["submitted_at"]),
                    graded_date=_iso_date_prefix(r["graded_at"]),
                )
                for r in rows
            ]

    def get_existing_subject_outcomes(
        self, institution_id: str, anonymous_student_id: str, offering_code: str
    ) -> list[ExistingSubjectOutcome]:
        offering_id = self.key_resolver.resolve_offering_id(institution_id, offering_code)
        if not offering_id:
            return []
        with closing(self._connect_ro()) as conn:
            rows = conn.execute(
                """
                SELECT fso.outcome_type, fso.outcome_attempt_seq, fso.is_primary_first_sit,
                       fso.result_status, fso.total_score_raw, fso.letter_grade,
                       fso.grade_point, fso.credits_earned, fso.grace_marks_added,
                       fso.moderation_adjustment
                FROM final_subject_outcomes fso
                JOIN subject_enrollments se
                  ON se.institution_id = fso.institution_id AND se.subject_enrollment_id = fso.subject_enrollment_id
                JOIN student_records sr
                  ON sr.institution_id = se.institution_id AND sr.student_key = se.student_key
                WHERE fso.institution_id = ? AND sr.anonymous_student_id = ? AND se.offering_id = ?
                ORDER BY fso.outcome_type, fso.outcome_attempt_seq
                """,
                (institution_id, anonymous_student_id, offering_id),
            ).fetchall()
            return [
                ExistingSubjectOutcome(
                    outcome_type=r["outcome_type"],
                    outcome_attempt_seq=r["outcome_attempt_seq"],
                    is_primary_first_sit=bool(r["is_primary_first_sit"]),
                    result_status=r["result_status"],
                    total_score_raw=r["total_score_raw"],
                    letter_grade=r["letter_grade"],
                    grade_point=r["grade_point"],
                    credits_earned=r["credits_earned"],
                    grace_marks_added=r["grace_marks_added"],
                    moderation_adjustment=r["moderation_adjustment"],
                )
                for r in rows
            ]

    def get_existing_semester_outcomes(
        self, institution_id: str, anonymous_student_id: str, semester_label: str
    ) -> list[ExistingSemesterOutcome]:
        semester_id = self.key_resolver.resolve_semester_id(institution_id, semester_label)
        if not semester_id:
            return []
        with closing(self._connect_ro()) as conn:
            rows = conn.execute(
                """
                SELECT fso.outcome_revision_seq, fso.outcome_event_type, fso.is_initial_declaration,
                       fso.semester_result_status, fso.sgpa, fso.cgpa_after_term,
                       fso.credits_earned, fso.subjects_passed, fso.subjects_failed
                FROM final_semester_outcomes fso
                JOIN semester_enrollments se
                  ON se.institution_id = fso.institution_id AND se.semester_enrollment_id = fso.semester_enrollment_id
                JOIN student_records sr
                  ON sr.institution_id = se.institution_id AND sr.student_key = se.student_key
                WHERE fso.institution_id = ? AND sr.anonymous_student_id = ? AND se.semester_id = ?
                ORDER BY fso.outcome_revision_seq
                """,
                (institution_id, anonymous_student_id, semester_id),
            ).fetchall()
            return [
                ExistingSemesterOutcome(
                    outcome_revision_seq=r["outcome_revision_seq"],
                    outcome_event_type=r["outcome_event_type"],
                    is_initial_declaration=bool(r["is_initial_declaration"]),
                    semester_result_status=r["semester_result_status"],
                    sgpa=r["sgpa"],
                    cgpa_after_term=r["cgpa_after_term"],
                    credits_earned=r["credits_earned"],
                    subjects_passed=r["subjects_passed"],
                    subjects_failed=r["subjects_failed"],
                )
                for r in rows
            ]

    def file_sha256_committed(self, institution_id: str, file_sha256: str) -> bool:
        with closing(self._connect_ro()) as conn:
            row = conn.execute(
                """
                SELECT 1 FROM data_ingestion_batches
                WHERE institution_id = ? AND file_sha256 = ? LIMIT 1
                """,
                (institution_id, file_sha256),
            ).fetchone()
            return row is not None
