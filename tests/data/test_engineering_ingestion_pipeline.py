"""Comprehensive tests for Task 10 canonical DTOs, adapters, and shared validation pipeline."""

from __future__ import annotations

import ast
import datetime as dt
import json
import sqlite3
import sys
import zipfile
from pathlib import Path

import openpyxl
import pytest
from pydantic import ValidationError

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import config as app_config  # noqa: E402
from src.data.engineering_college import (  # noqa: E402
    compute_canonical_config_checksum,
    migrator,
    repository as repo,
)
from src.data.engineering_college.db import engineering_db_session  # noqa: E402
from src.data.engineering_college.ingestion import (  # noqa: E402
    AssessmentMarkDTO,
    ExistingAttempt,
    ExistingSemesterOutcome,
    ExistingSubjectOutcome,
    ExplicitMappingKeyResolver,
    InMemoryReferenceProvider,
    SQLiteReferenceProvider,
    TemplateScope,
    adapt_excel_sheets,
    adapt_manual_records,
    compute_canonical_payload_hash,
    error_codes as ec,
    parse_xlsx_to_sheets,
    validate_ingestion_batch,
)
from src.data.engineering_college.ingestion.adapters.excel_adapter import (  # noqa: E402
    MAX_UPLOAD_BYTES,
    SEMESTER_SHEET_HEADERS,
    SUBJECT_SHEET_HEADERS,
)
from src.data.engineering_college.ingestion.enums import (  # noqa: E402
    AttemptStatus,
    BatchStatus,
)
from src.data.engineering_college.ingestion.normalization import (  # noqa: E402
    NormalizationError,
    normalize_academic_year,
    normalize_bool,
    normalize_date,
    normalize_int,
    normalize_number,
    normalize_timestamp,
)

SUBJECT_TPL = PROJECT_ROOT / "templates/engineering_college/Subject_Level_Historical_Template_v0.3.1.xlsx"
EXAMPLE_CFG = PROJECT_ROOT / "config/engineering_institution_config.example.json"


def _empty_subject_sheets() -> dict[str, tuple[list[str], list[tuple[int, list]]]]:
    return {s: (list(cols), []) for s, cols in SUBJECT_SHEET_HEADERS.items()}


def _base_meta(**overrides) -> dict:
    meta = {
        "institution_code": "INST_TEST",
        "regulation_code": "REG_TEST",
        "academic_year": "2025-26",
        "semester_label": "ODD_2025",
        "template_version": "0.3.1",
        "schema_version": "0.3.0-draft",
        "export_mode": "single_checkpoint",
        "cutoff_checkpoint_code": "CHECKPOINT_MID",
        "cutoff_date": "2025-09-30",
        "missing_graded_at_policy": "exclude_from_cutoff_snapshot",
    }
    meta.update(overrides)
    return meta


def _ref_provider() -> InMemoryReferenceProvider:
    p = InMemoryReferenceProvider()
    p.institutions.add("inst-1")
    p.offerings.add(("inst-1", "OFFER_01"))
    p.components[("inst-1", "OFFER_01", "IA1")] = 25.0
    p.enrollments.add(("inst-1", "ANON_0001", "OFFER_01"))
    p.semester_enrollments.add(("inst-1", "ANON_0001", "ODD_2025"))
    return p


def _valid_mark_dict(**overrides) -> dict:
    d = {
        "anonymous_student_id": "ANON_0001",
        "offering_code": "OFFER_01",
        "component_code": "IA1",
        "attempt_seq": 1,
        "is_initial_attempt": True,
        "is_retake": False,
        "retake_date": None,
        "raw_score": 0.0,  # explicit zero MUST be preserved, never treated as null
        "max_score_at_entry": 25.0,
        "attempt_status": "scored",
        "submitted_date": "2025-09-10",
        "graded_date": "2025-09-15",
    }
    d.update(overrides)
    return d


def test_ingestion_package_has_zero_oulad_ai_or_ml_imports() -> None:
    pkg_dir = BACKEND_DIR / "src/data/engineering_college/ingestion"
    forbidden = ("oulad", "ml_pipeline", "xgboost", "sklearn", "shap", "groq", "openrouter", "openai")
    for py_file in pkg_dir.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    assert not any(f in a.name.lower() for f in forbidden), (py_file.name, a.name)
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                assert not any(f in mod.lower() for f in forbidden), (py_file.name, mod)


def test_dto_strictness_null_vs_zero_and_unlimited_attempt_seq() -> None:
    m_zero = AssessmentMarkDTO(
        anonymous_student_id="ANON_0001",
        offering_code="OFFER_01",
        component_code="IA1",
        attempt_seq=1,
        is_initial_attempt=True,
        is_retake=False,
        raw_score=0.0,
        max_score_at_entry=25.0,
        attempt_status=AttemptStatus.SCORED,
    )
    assert m_zero.raw_score == 0.0 and m_zero.raw_score is not None

    m_null = AssessmentMarkDTO(
        anonymous_student_id="ANON_0001",
        offering_code="OFFER_01",
        component_code="IA1",
        attempt_seq=30,  # proves NO arbitrary max=20 cap
        is_initial_attempt=False,
        is_retake=True,
        retake_date=dt.date(2025, 9, 20),
        raw_score=None,
        max_score_at_entry=25.0,
        attempt_status=AttemptStatus.ABSENT,
    )
    assert m_null.raw_score is None and m_null.attempt_seq == 30

    # Extra unexpected fields rejected
    with pytest.raises(ValidationError):
        AssessmentMarkDTO(
            anonymous_student_id="ANON_0001",
            offering_code="OFFER_01",
            component_code="IA1",
            attempt_seq=1,
            is_initial_attempt=True,
            is_retake=False,
            max_score_at_entry=25.0,
            attempt_status=AttemptStatus.ABSENT,
            student_name="Forbidden",  # type: ignore[call-arg]
        )


def test_normalization_rules_and_payload_hash() -> None:
    assert normalize_date("2025-09-15") == dt.date(2025, 9, 15)
    assert normalize_date("") is None
    with pytest.raises(NormalizationError):
        normalize_date("2026-02-30")
    with pytest.raises(NormalizationError):
        normalize_date("15/09/2025")

    assert normalize_number("0") == 0.0
    assert normalize_number("  ") is None
    assert normalize_int("42") == 42
    assert normalize_bool("TRUE") is True
    assert normalize_bool("false") is False
    with pytest.raises(NormalizationError):
        normalize_bool("MAYBE")

    assert normalize_academic_year("2025-2026") == "2025-26"
    assert normalize_academic_year("2025 / 26") == "2025-26"
    with pytest.raises(NormalizationError):
        normalize_academic_year("2025-28")

    h1 = compute_canonical_payload_hash({"b": 1, "a": 0})
    h2 = compute_canonical_payload_hash({"a": 0, "b": 1})
    assert h1 == h2 and len(h1) == 64


def test_excel_parser_reads_v031_template_and_catches_bad_files(tmp_path: Path) -> None:
    sheets, meta, sha, issues = parse_xlsx_to_sheets(SUBJECT_TPL)
    assert not issues
    assert len(sha) == 64
    assert meta["template_version"] == "0.3.1"
    assert set(sheets.keys()) == set(SUBJECT_SHEET_HEADERS.keys())

    # Reject non-xlsx extension
    bad_ext = tmp_path / "data.csv"
    bad_ext.write_text("a,b\n1,2\n", encoding="utf-8")
    _, _, _, ext_issues = parse_xlsx_to_sheets(bad_ext)
    assert ext_issues[0].error_code == ec.FILE_UNSUPPORTED_TYPE

    # Reject unsupported template version
    bad_ver_sheets = _empty_subject_sheets()
    b_ver = adapt_excel_sheets(
        sheets=bad_ver_sheets,
        metadata=_base_meta(template_version="0.2.0"),
        template_scope=TemplateScope.SUBJECT_LEVEL,
    )
    res_ver = validate_ingestion_batch(b_ver)
    assert any(i.error_code == ec.FILE_TEMPLATE_UNRECOGNIZED for i in res_ver.issues)

    # Reject missing sheet, missing column, forbidden PII column, and mixed scope
    broken = _empty_subject_sheets()
    del broken["Attendance_Snapshots"]
    broken["Assessment_Marks"] = (list(SUBJECT_SHEET_HEADERS["Assessment_Marks"][:-1]) + ["student_email"], [])
    broken["Semester_Snapshot_Inputs"] = (list(SEMESTER_SHEET_HEADERS["Semester_Snapshot_Inputs"]), [])
    b_brk = adapt_excel_sheets(sheets=broken, metadata=_base_meta(), template_scope=TemplateScope.SUBJECT_LEVEL)
    codes = {i.error_code for i in validate_ingestion_batch(b_brk).issues}
    assert {ec.SHEET_MISSING, ec.COLUMN_MISSING, ec.PRIV_PII_COLUMN_FORBIDDEN, ec.FILE_MIXED_SCOPE}.issubset(codes)

    # Formula cell rejected
    wb = openpyxl.load_workbook(SUBJECT_TPL)
    wb["Assessment_Marks"].append(["ANON_0001", "OFFER_01", "IA1", 1, True, False, None, "=10+5", 25, "scored", None, None])
    f_xlsx = tmp_path / "formula.xlsx"
    wb.save(f_xlsx)
    _, _, _, f_issues = parse_xlsx_to_sheets(f_xlsx)
    assert any(i.error_code == ec.FILE_FORMULAS_NOT_ALLOWED for i in f_issues)


def test_excel_and_manual_parity_valid_and_invalid() -> None:
    ref = _ref_provider()
    mark_valid = _valid_mark_dict()
    mark_bad_max = _valid_mark_dict(anonymous_student_id="ANON_0001", max_score_at_entry=20.0, raw_score=22.0)

    # Build Excel batch
    sheets = _empty_subject_sheets()
    cols = list(SUBJECT_SHEET_HEADERS["Assessment_Marks"])
    sheets["Assessment_Marks"] = (
        cols,
        [
            (2, [mark_valid[c] for c in cols]),
            (3, [mark_bad_max[c] for c in cols]),
        ],
    )
    excel_batch = adapt_excel_sheets(
        sheets=sheets,
        metadata=_base_meta(),
        template_scope=TemplateScope.SUBJECT_LEVEL,
        institution_id="inst-1",
    )
    # Build Manual batch with identical records
    manual_batch = adapt_manual_records(
        entity_type="Assessment_Marks",
        records=[mark_valid, mark_bad_max],
        metadata={k: v for k, v in _base_meta().items() if k != "template_version"},
        template_scope=TemplateScope.SUBJECT_LEVEL,
        institution_id="inst-1",
    )

    r_excel = validate_ingestion_batch(excel_batch, reference_provider=ref)
    r_manual = validate_ingestion_batch(manual_batch, reference_provider=ref)

    # Exact canonical DTO equality on valid rows
    assert excel_batch.records[0].parsed_dto == manual_batch.records[0].parsed_dto

    # Identical blocking error codes (incl. ACAD_MAX_SCORE_MISMATCH + ACAD_SCORE_EXCEEDS_MAX!)
    excel_err_codes = sorted(i.error_code for i in r_excel.blocking_errors)
    manual_err_codes = sorted(i.error_code for i in r_manual.blocking_errors)
    assert ec.ACAD_MAX_SCORE_MISMATCH in excel_err_codes
    assert ec.ACAD_SCORE_EXCEEDS_MAX in excel_err_codes
    assert excel_err_codes == manual_err_codes
    assert r_excel.status == r_manual.status == BatchStatus.VALIDATION_FAILED
    assert r_excel.can_submit is False and r_manual.can_submit is False

    # Location metadata preserved accurately per channel
    assert all(i.sheet_name == "Assessment_Marks" and i.row_number == 3 for i in r_excel.blocking_errors)
    assert all(i.sheet_name is None and i.item_id == "item-2" for i in r_manual.blocking_errors)


def test_references_duplicates_revisions_and_temporal_checks() -> None:
    ref = _ref_provider()
    ref.attempts[("inst-1", "ANON_0001", "OFFER_01", "IA1")] = [
        ExistingAttempt(attempt_seq=1, is_initial_attempt=True, attempt_status="absent", raw_score=None, max_score_at_entry=25.0)
    ]

    # Case 1: Legitimate retake (attempt_seq=2) passes!
    b_retake = adapt_manual_records(
        entity_type="Assessment_Marks",
        records=[_valid_mark_dict(attempt_seq=2, is_initial_attempt=False, is_retake=True, retake_date="2025-09-20", raw_score=19.0, submitted_date="2025-09-20", graded_date="2025-09-21")],
        metadata=_base_meta(),
        template_scope=TemplateScope.SUBJECT_LEVEL,
        institution_id="inst-1",
    )
    r_retake = validate_ingestion_batch(b_retake, reference_provider=ref)
    assert r_retake.can_submit is True and r_retake.status == BatchStatus.STAGED_READY

    # Case 2: Overwriting attempt_seq=1 with different score -> DUP_IMMUTABLE_CONFLICT
    b_conflict = adapt_manual_records(
        entity_type="Assessment_Marks",
        records=[_valid_mark_dict(attempt_seq=1, raw_score=15.0)],
        metadata=_base_meta(),
        template_scope=TemplateScope.SUBJECT_LEVEL,
        institution_id="inst-1",
    )
    assert any(i.error_code == ec.DUP_IMMUTABLE_CONFLICT for i in validate_ingestion_batch(b_conflict, reference_provider=ref).blocking_errors)

    # Case 3: Identical existing row -> DUP_SKIPPED_IDENTICAL warning (non-blocking)
    b_ident = adapt_manual_records(
        entity_type="Assessment_Marks",
        records=[_valid_mark_dict(attempt_seq=1, raw_score=None, attempt_status="absent")],
        metadata=_base_meta(),
        template_scope=TemplateScope.SUBJECT_LEVEL,
        institution_id="inst-1",
    )
    r_ident = validate_ingestion_batch(b_ident, reference_provider=ref)
    assert r_ident.can_submit is True and r_ident.counts.skipped_identical == 1

    # Case 4: Bad component, non-scored with score=0, reversed date, post-cutoff leakage, missing graded_date warning, PII email
    b_bad = adapt_manual_records(
        entity_type="Assessment_Marks",
        records=[
            _valid_mark_dict(component_code="NO_SUCH_COMP", attempt_seq=2, is_initial_attempt=False, is_retake=True, retake_date="2025-10-05", raw_score=0.0, attempt_status="absent", submitted_date="2025-09-25", graded_date="2025-09-20"),
            _valid_mark_dict(anonymous_student_id="alice@example.com", attempt_seq=2, is_initial_attempt=False),
            _valid_mark_dict(attempt_seq=3, is_initial_attempt=False, is_retake=True, retake_date="2025-09-22", graded_date=None),
        ],
        metadata=_base_meta(),
        template_scope=TemplateScope.SUBJECT_LEVEL,
        institution_id="inst-1",
    )
    r_bad = validate_ingestion_batch(b_bad, reference_provider=ref)
    codes = {i.error_code for i in r_bad.issues}
    assert {
        ec.REF_COMPONENT_OFFERING_MISMATCH,
        ec.ACAD_SCORE_ON_NON_SCORED_STATUS,
        ec.TEMP_REVERSED_DATE_RANGE,
        ec.TEMP_POST_CUTOFF_LEAKAGE,
        ec.PRIV_PII_DETECTED,
        ec.TEMP_MISSING_GRADED_AT_EXCLUDED,
    }.issubset(codes)
    # PII issue must NOT echo the email in student_reference!
    pii_issues = [i for i in r_bad.issues if i.error_code == ec.PRIV_PII_DETECTED]
    assert all(i.student_reference is None for i in pii_issues)


def test_config_draft_guard_tenant_isolation_and_semester_revisions() -> None:
    draft_cfg = json.loads(EXAMPLE_CFG.read_text(encoding="utf-8"))
    ref = _ref_provider()
    ref.semester_outcomes[("inst-1", "ANON_0001", "ODD_2025")] = [
        ExistingSemesterOutcome(outcome_revision_seq=1, outcome_event_type="initial_declaration", is_initial_declaration=True, semester_result_status="pass_with_backlogs", sgpa=7.5)
    ]

    # Draft config rejected in active mode (never auto-activated!) + tenant mismatch
    b = adapt_manual_records(
        entity_type="Final_Semester_Outcomes",
        records=[
            {
                "anonymous_student_id": "ANON_0001",
                "semester_label": "ODD_2025",
                "outcome_revision_seq": 2,
                "outcome_event_type": "revaluation",
                "is_initial_declaration": False,
                "sgpa": 8.4,
                "cgpa_after_term": 8.4,
                "credits_registered": 20.0,
                "credits_earned": 20.0,
                "subjects_passed": 5,
                "subjects_failed": 0,
                "new_backlogs_count": 0,
                "cumulative_backlogs_after_term": 0,
                "semester_result_status": "pass_all",
                "detention_reason": None,
                "outcome_recorded_date": "2026-05-10",
            }
        ],
        metadata=_base_meta(institution_code="WRONG_TENANT"),
        template_scope=TemplateScope.SEMESTER_LEVEL,
        institution_id="inst-1",
    )
    r = validate_ingestion_batch(
        b,
        institution_config=draft_cfg,
        reference_provider=ref,
        authorized_institution_code="INST_TEST",
        require_active_config=True,
    )
    err_codes = {i.error_code for i in r.blocking_errors}
    assert ec.CFG_DRAFT_NOT_ALLOWED_ACTIVE in err_codes
    assert ec.CFG_TENANT_MISMATCH in err_codes

    # Cross-institution isolation: inst-2 sees ZERO of inst-1's records
    b_cross = adapt_manual_records(
        entity_type="Assessment_Marks",
        records=[_valid_mark_dict()],
        metadata=_base_meta(),
        template_scope=TemplateScope.SUBJECT_LEVEL,
        institution_id="inst-2",
    )
    r_cross = validate_ingestion_batch(b_cross, reference_provider=ref)
    assert ec.REF_COMPOSITE_FK_NOT_FOUND in {i.error_code for i in r_cross.blocking_errors}


def test_sqlite_reference_provider_read_only_and_refuses_oulad(tmp_path: Path) -> None:
    db_path = tmp_path / "eng_ro.db"
    migrator.run_migrations(db_path)
    prov = SQLiteReferenceProvider(db_path)
    assert prov.has_institution("nonexistent") is False
    assert prov.file_sha256_committed("inst-1", "a" * 64) is False

    # Verify underlying connection is strictly read-only
    conn = prov._connect_ro()
    try:
        with pytest.raises(sqlite3.OperationalError):
            conn.execute(
                "INSERT INTO institutions VALUES ('i','IC','Name','IN','UTC','active',30,'2026-01-01T00:00:00Z')"
            )
    finally:
        conn.close()

    # Refuses protected OULAD database
    with pytest.raises(ValueError, match="protected OULAD/legacy database"):
        SQLiteReferenceProvider(app_config.DB_PATH)


def test_h1_l3_sqlite_provider_populated_uuid_schema_and_version_sort(tmp_path: Path) -> None:
    db_path = tmp_path / "eng_uuid.db"
    migrator.run_migrations(db_path)

    with engineering_db_session(db_path, immediate=True) as conn:
        for inst_id, code in (("inst-1", "INST_1"), ("inst-2", "INST_2")):
            repo.insert_institution(
                conn,
                {
                    "institution_id": inst_id,
                    "institution_code": code,
                    "display_name": f"Institution {inst_id}",
                    "country_code": "IN",
                    "timezone": "Asia/Kolkata",
                    "status": "active",
                    "data_retention_days": 365,
                    "created_at": "2026-01-01T00:00:00Z",
                },
            )
        # Insert versions 2.0 and 10.0 to verify natural numeric sort (L-3: 10.0 > 2.0)
        cfg_v2 = {"schema_meta": {"version": "2.0"}}
        cfg_v10 = {"schema_meta": {"version": "10.0"}}
        chk_v10 = compute_canonical_config_checksum(cfg_v10)
        conn.execute(
            "INSERT INTO academic_regulations (institution_id, regulation_id, regulation_code, version, config_mode, config_json, config_checksum_sha256, is_active) VALUES ('inst-1', 'reg-uuid-2', 'REG_A', '2.0', 'draft', ?, ?, 1)",
            (json.dumps(cfg_v2), compute_canonical_config_checksum(cfg_v2)),
        )
        conn.execute(
            "INSERT INTO academic_regulations (institution_id, regulation_id, regulation_code, version, config_mode, config_json, config_checksum_sha256, is_active) VALUES ('inst-1', 'reg-uuid-10', 'REG_A', '10.0', 'draft', ?, ?, 1)",
            (json.dumps(cfg_v10), chk_v10),
        )
        conn.execute("INSERT INTO programmes VALUES ('inst-1', 'prog-uuid-1', 'PROG1', 'Prog', 'ug', 8, 1)")
        conn.execute("INSERT INTO departments VALUES ('inst-1', 'dept-uuid-1', 'DEPT1', 'Dept', NULL, 1)")
        conn.execute("INSERT INTO batches VALUES ('inst-1', 'batch-uuid-1', 'prog-uuid-1', 'reg-uuid-10', 'B25', 2025, 2029, 0)")
        conn.execute("INSERT INTO academic_years VALUES ('inst-1', 'ay-uuid-1', '2025-26', '2025-07-01', '2026-06-30', 1)")
        conn.execute("INSERT INTO semesters VALUES ('inst-1', 'sem-uuid-1', 'ay-uuid-1', 1, 'odd', 1, '2025-07-01', '2025-11-15', '2025-11-20', '2025-12-20')")
        conn.execute("INSERT INTO student_records VALUES ('inst-1', 'stu-uuid-1', 'ANON_0001', 'regular', 1, 2025, 'v1', 1, '2025-07-01T00:00:00Z')")
        repo.insert_ingestion_batch(
            conn,
            {
                "institution_id": "inst-1",
                "ingestion_batch_id": "ing-uuid-1",
                "template_type": "subject_level",
                "template_version": "0.3.1",
                "source_system": "EXCEL_UPLOAD",
                "original_filename_sanitized": "u.xlsx",
                "file_sha256": "b" * 64,
                "row_count": 1,
                "valid_row_count": 1,
                "rejected_row_count": 0,
                "validation_report_json": "{}",
                "ingested_by_role": "faculty",
                "ingested_at": "2025-08-01T00:00:00Z",
                "retention_expires_at": "2026-08-01",
            },
        )
        conn.execute("INSERT INTO subjects (institution_id, subject_id, regulation_id, department_id, subject_code, subject_name, curriculum_bucket, credits, subject_type) VALUES ('inst-1', 'subj-uuid-1', 'reg-uuid-10', 'dept-uuid-1', 'DBMS', 'DBMS', 'core', 4.0, 'theory')")
        conn.execute("INSERT INTO course_offerings (institution_id, offering_id, subject_id, semester_id, department_id, batch_id, ingestion_batch_id, offering_start_date, offering_end_date) VALUES ('inst-1', 'off-uuid-1', 'subj-uuid-1', 'sem-uuid-1', 'dept-uuid-1', 'batch-uuid-1', 'ing-uuid-1', '2025-07-01', '2025-12-20')")
        conn.execute("INSERT INTO semester_enrollments VALUES ('inst-1', 'semenr-uuid-1', 'stu-uuid-1', 'sem-uuid-1', 'prog-uuid-1', 'dept-uuid-1', 'batch-uuid-1', 'reg-uuid-10', 'ing-uuid-1', 1, 5, 20.0, 0, 0)")
        conn.execute("INSERT INTO subject_enrollments VALUES ('inst-1', 'subenr-uuid-1', 'stu-uuid-1', 'sem-uuid-1', 'off-uuid-1', 'reg-uuid-10', NULL, 'ing-uuid-1', 1, 'regular', '2025-07-05')")
        conn.execute("INSERT INTO assessment_components (institution_id, component_id, offering_id, component_code, component_label, category, max_score, aggregation_rule, scheduled_date, sequence_order) VALUES ('inst-1', 'comp-uuid-1', 'off-uuid-1', 'IA1', 'IA1', 'internal_exam', 25.0, 'sum', '2025-08-10', 1)")
        repo.insert_assessment_record(
            conn,
            {
                "institution_id": "inst-1",
                "assessment_record_id": "ar-uuid-1",
                "offering_id": "off-uuid-1",
                "subject_enrollment_id": "subenr-uuid-1",
                "component_id": "comp-uuid-1",
                "ingestion_batch_id": "ing-uuid-1",
                "attempt_seq": 1,
                "is_initial_attempt": True,
                "raw_score": 18.0,
                "max_score_at_entry": 25.0,
                "normalized_score_pct": 72.0,
                "attempt_status": "scored",
                "submitted_at": "2025-08-10T10:00:00Z",
                "graded_at": "2025-08-12T10:00:00Z",
                "recorded_at": "2025-08-12T12:00:00Z",
                "source_system": "EXCEL_UPLOAD",
            },
        )

    # Without explicit resolver, natural keys NEVER match UUIDs
    unmapped = SQLiteReferenceProvider(db_path)
    assert unmapped.offering_exists("inst-1", "OFFER_DBMS_A") is False
    assert unmapped.offering_exists("inst-1", "off-uuid-1") is False

    # With explicit tenant-scoped resolver, all lookups resolve cleanly to UUIDs
    resolver = ExplicitMappingKeyResolver(
        offering_ids={("inst-1", "OFFER_DBMS_A"): "off-uuid-1"},
        semester_ids={("inst-1", "ODD_2025"): "sem-uuid-1"},
    )
    prov = SQLiteReferenceProvider(db_path, key_resolver=resolver)
    assert prov.has_institution("inst-1") is True
    assert prov.has_institution("inst-missing") is False
    cfg_got, chk_got = prov.get_regulation_config("inst-1", "REG_A")
    assert cfg_got == cfg_v10 and chk_got == chk_v10  # L-3: 10.0 beats 2.0
    assert prov.offering_exists("inst-1", "OFFER_DBMS_A") is True
    assert prov.offering_exists("inst-2", "OFFER_DBMS_A") is False  # tenant isolated
    assert prov.get_component_max_score("inst-1", "OFFER_DBMS_A", "IA1") == (True, 25.0)
    assert prov.get_component_max_score("inst-1", "OFFER_DBMS_A", "MISSING") == (False, None)
    assert prov.enrollment_exists("inst-1", "ANON_0001", "OFFER_DBMS_A") is True
    assert prov.semester_enrollment_exists("inst-1", "ANON_0001", "ODD_2025") is True
    atts = prov.get_existing_attempts("inst-1", "ANON_0001", "OFFER_DBMS_A", "IA1")
    assert len(atts) == 1 and atts[0].raw_score == 18.0 and atts[0].graded_date == "2025-08-12"
    assert prov.file_sha256_committed("inst-1", "b" * 64) is True


def test_h2_empty_batch_rejected_and_manual_scope_enforced() -> None:
    b_empty = adapt_manual_records(
        entity_type="Assessment_Marks",
        records=[],
        metadata=_base_meta(),
        template_scope=TemplateScope.SUBJECT_LEVEL,
    )
    r_empty = validate_ingestion_batch(b_empty)
    assert r_empty.can_submit is False and r_empty.status == BatchStatus.VALIDATION_FAILED
    assert any(i.error_code == ec.SCHEMA_REQUIRED_FIELD_MISSING and i.field_path == "records" for i in r_empty.blocking_errors)

    b_mix = adapt_manual_records(
        entity_type="Assessment_Marks",
        records=[_valid_mark_dict()],
        metadata=_base_meta(),
        template_scope=TemplateScope.SEMESTER_LEVEL,
    )
    r_mix = validate_ingestion_batch(b_mix)
    assert any(i.error_code == ec.FILE_MIXED_SCOPE for i in r_mix.blocking_errors)

    # Semester_Status_Audit is allowed on BOTH scopes
    b_shared = adapt_manual_records(
        entity_type="Semester_Status_Audit",
        records=[{"anonymous_student_id": "ANON_0001", "semester_label": "ODD_2025", "status": "active", "effective_date": "2025-07-05"}],
        metadata=_base_meta(),
        template_scope=TemplateScope.SUBJECT_LEVEL,
    )
    assert not any(i.error_code == ec.FILE_MIXED_SCOPE for i in validate_ingestion_batch(b_shared).issues)


def test_h3_pii_aadhaar_pan_no_false_positive_and_xlsx_security_limits(tmp_path: Path) -> None:
    ref = _ref_provider()
    ref.enrollments.add(("inst-1", "ANON_9876543210", "OFFER_01"))

    # ANON_9876543210 must NOT trigger PHONE_RE false positive
    b_ok = adapt_manual_records(
        entity_type="Assessment_Marks",
        records=[_valid_mark_dict(anonymous_student_id="ANON_9876543210")],
        metadata=_base_meta(),
        template_scope=TemplateScope.SUBJECT_LEVEL,
        institution_id="inst-1",
    )
    r_ok = validate_ingestion_batch(b_ok, reference_provider=ref)
    assert not any(i.error_code == ec.PRIV_PII_DETECTED for i in r_ok.issues)

    # Aadhaar & PAN in Metadata/free-text/ID caught without leaking values
    b_pii = adapt_manual_records(
        entity_type="Semester_Status_Audit",
        records=[
            {"anonymous_student_id": "ANON_0001", "semester_label": "ODD_2025", "status": "active", "effective_date": "2025-07-05", "reason_code": "2345 6789 0123"},
            {"anonymous_student_id": "ANON_0001", "semester_label": "ODD_2025", "status": "active", "effective_date": "2025-07-05", "reason_code": "ABCDE1234F"},
        ],
        metadata=_base_meta(notes="Ref 9876543210"),
        template_scope=TemplateScope.SEMESTER_LEVEL,
        institution_id="inst-1",
    )
    r_pii = validate_ingestion_batch(b_pii, reference_provider=ref)
    pii_hits = [i for i in r_pii.issues if i.error_code == ec.PRIV_PII_DETECTED]
    assert len(pii_hits) >= 3

    # Corrupted ZIP
    corrupt = tmp_path / "corrupt.xlsx"
    corrupt.write_bytes(b"NOT A ZIP ARCHIVE")
    _, _, _, c_issues = parse_xlsx_to_sheets(corrupt)
    assert c_issues[0].error_code == ec.FILE_UNSUPPORTED_TYPE

    # Macro / externalLink / OLE rejection
    for entry in ("xl/vbaProject.bin", "xl/externalLinks/externalLink1.xml", "xl/embeddings/oleObject1.bin"):
        zp = tmp_path / f"unsafe_{Path(entry).name}.xlsx"
        with zipfile.ZipFile(zp, "w") as z:
            z.writestr("[Content_Types].xml", "<Types/>")
            z.writestr(entry, "x")
        _, _, _, u_issues = parse_xlsx_to_sheets(zp)
        assert u_issues[0].error_code == ec.FILE_UNSAFE_CONTENT

    # ZIP bomb (>100x expansion ratio)
    bomb = tmp_path / "bomb.xlsx"
    with zipfile.ZipFile(bomb, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/worksheets/sheet1.xml", b"0" * 500_000)
    _, _, _, b_issues = parse_xlsx_to_sheets(bomb)
    assert b_issues[0].error_code == ec.FILE_SIZE_OR_ZIP_LIMIT

    # Oversized (>15 MB)
    huge = tmp_path / "huge.xlsx"
    huge.write_bytes(b"0" * (MAX_UPLOAD_BYTES + 1))
    _, _, _, h_issues = parse_xlsx_to_sheets(huge)
    assert h_issues[0].error_code == ec.FILE_SIZE_OR_ZIP_LIMIT


def test_h4_checksum_has_institution_auth_context_and_multi_checkpoint() -> None:
    cfg = json.loads(EXAMPLE_CFG.read_text(encoding="utf-8"))
    cfg["schema_meta"]["config_checksum_sha256"] = "0" * 64  # mismatched checksum

    ref = InMemoryReferenceProvider()
    ref.regulations[("inst-1", "REG_TEST")] = (cfg, "f" * 64)

    b = adapt_manual_records(
        entity_type="Assessment_Marks",
        records=[_valid_mark_dict()],
        metadata=_base_meta(export_mode="multi_checkpoint", cutoff_checkpoint_code="CHECKPOINT_MID", cutoff_date="2025-09-30"),
        template_scope=TemplateScope.SUBJECT_LEVEL,
        institution_id="inst-1",
    )
    r = validate_ingestion_batch(
        b,
        institution_config=cfg,
        reference_provider=ref,
        authorized_institution_code=None,  # missing auth context in active mode
        require_active_config=True,
    )
    codes = {i.error_code for i in r.blocking_errors}
    assert ec.CFG_CHECKSUM_MISMATCH in codes
    assert ec.CFG_TENANT_MISMATCH in codes  # missing auth context + nonexistent institution
    assert ec.SCHEMA_INVALID_FORMAT in codes  # multi_checkpoint with non-blank cutoff
    # L-1: result reports computed checksum, NOT the bogus declared "0"*64
    assert r.config_checksum_sha256 == compute_canonical_config_checksum(cfg)
    assert r.config_checksum_sha256 != "0" * 64


def test_m1_m2_m4_m6_contract_academic_immutability_and_digest() -> None:
    ref = _ref_provider()
    ref.attempts[("inst-1", "ANON_0001", "OFFER_01", "IA1")] = [
        ExistingAttempt(1, True, "scored", 0.0, 25.0, submitted_date="2025-09-10", graded_date="2025-09-15")
    ]
    ref.subject_outcomes[("inst-1", "ANON_0001", "OFFER_01")] = [
        ExistingSubjectOutcome("initial_regular", 1, True, "pass", 80.0, letter_grade="A", grade_point=9.0, credits_earned=4.0, grace_marks_added=0.0, moderation_adjustment=0.0)
    ]
    ref.semester_outcomes[("inst-1", "ANON_0001", "ODD_2025")] = [
        ExistingSemesterOutcome(1, "initial_declaration", True, "pass_all", 8.5, cgpa_after_term=8.5, credits_earned=20.0, subjects_passed=5, subjects_failed=0)
    ]

    # Duplicate item_id + M-2 date mismatch conflict + retake > graded + Attendance % mismatch + prior_missing_reason='none' w/ nulls
    b_sub = adapt_manual_records(
        entity_type="Assessment_Marks",
        records=[
            _valid_mark_dict(graded_date="2025-09-18"),  # differs from DB graded_date 2025-09-15 -> DUP_IMMUTABLE_CONFLICT
            _valid_mark_dict(attempt_seq=2, is_initial_attempt=False, is_retake=True, retake_date="2025-09-25", submitted_date="2025-09-20", graded_date="2025-09-21"),
        ],
        metadata=_base_meta(),
        template_scope=TemplateScope.SUBJECT_LEVEL,
        institution_id="inst-1",
        item_ids=["dup-id", "dup-id"],  # M-4: colliding item_ids must still count accurately
    )
    r_sub = validate_ingestion_batch(b_sub, reference_provider=ref)
    assert r_sub.counts.academically_valid == 0
    assert {ec.DUP_IMMUTABLE_CONFLICT, ec.TEMP_REVERSED_DATE_RANGE}.issubset({i.error_code for i in r_sub.blocking_errors})
    # M-1: to_contract_dict preserves entity_type and item_id
    d_issue = r_sub.issues[0].to_contract_dict()
    assert d_issue["entity_type"] == "Assessment_Marks"
    assert d_issue["item_id"] == "dup-id"
    # M-6: canonical_payload_sha256 populated & distinct from file_sha256 (None on manual)
    d_res = r_sub.to_contract_dict()
    assert b_sub.provenance.file_sha256 is None
    assert isinstance(d_res["canonical_payload_sha256"], str) and len(d_res["canonical_payload_sha256"]) == 64

    # M-2: Final_Semester_Outcomes rev=1 revaluation + sgpa/cgpa conflict + Attendance % mismatch + prior_missing_reason
    b_sem_bad = adapt_manual_records(
        entity_type="Final_Semester_Outcomes",
        records=[
            {
                "anonymous_student_id": "ANON_0001", "semester_label": "ODD_2025",
                "outcome_revision_seq": 1, "outcome_event_type": "revaluation", "is_initial_declaration": False,
                "sgpa": 8.5, "cgpa_after_term": 9.0, "credits_registered": 20.0, "credits_earned": 20.0,
                "subjects_passed": 5, "subjects_failed": 0, "new_backlogs_count": 0, "cumulative_backlogs_after_term": 0,
                "semester_result_status": "pass_all", "outcome_recorded_date": "2026-01-10",
            }
        ],
        metadata=_base_meta(),
        template_scope=TemplateScope.SEMESTER_LEVEL,
        institution_id="inst-1",
    )
    r_sem_bad = validate_ingestion_batch(b_sem_bad, reference_provider=ref)
    sem_codes = {i.error_code for i in r_sem_bad.blocking_errors}
    assert ec.ACAD_INVALID_ATTEMPT_FLAGS in sem_codes
    assert ec.DUP_IMMUTABLE_CONFLICT in sem_codes  # cgpa_after_term differs!

    b_att = adapt_manual_records(
        entity_type="Attendance_Snapshots",
        records=[{
            "anonymous_student_id": "ANON_0001", "offering_code": "OFFER_01", "attendance_scope": "classroom_theory",
            "period_start_date": "2025-07-01", "as_of_date": "2025-08-01", "classes_conducted": 10, "classes_attended": 10,
            "condonation_status": "raw_pre_condonation", "attendance_pct_raw": 25.0, "attendance_data_status": "recorded",
        }],
        metadata=_base_meta(),
        template_scope=TemplateScope.SUBJECT_LEVEL,
        institution_id="inst-1",
    )
    assert any(i.error_code == ec.ACAD_ATTENDANCE_INCONSISTENT for i in validate_ingestion_batch(b_att, reference_provider=ref).warnings)

    b_enr = adapt_manual_records(
        entity_type="Student_Enrollments",
        records=[{
            "anonymous_student_id": "ANON_0001", "offering_code": "OFFER_01", "programme_code": "PROG", "department_code": "DEPT",
            "applicable_regulation_code": "REG1", "entry_type": "regular", "starting_semester_index": 1, "attempt_number": 1,
            "enrollment_type": "regular", "enrollment_date": "2025-07-01", "prior_cgpa": None, "prior_last_sgpa": None,
            "prior_active_backlogs": None, "prior_missing_reason": "none",
        }],
        metadata=_base_meta(),
        template_scope=TemplateScope.SUBJECT_LEVEL,
        institution_id="inst-1",
    )
    assert any(i.error_code == ec.SCHEMA_CONDITIONAL_REQUIRED for i in validate_ingestion_batch(b_enr, reference_provider=ref).warnings)


def test_l5_normalize_timestamp_and_strict_number_date_behavior() -> None:
    assert normalize_timestamp("2025-09-15") == "2025-09-15T00:00:00Z"
    assert normalize_timestamp("2025-09-15T15:30:00+05:30") == "2025-09-15T10:00:00Z"
    assert normalize_timestamp(dt.datetime(2025, 9, 15, 10, 0)) == "2025-09-15T10:00:00Z"
    with pytest.raises(NormalizationError):
        normalize_timestamp("not-a-timestamp")
    with pytest.raises(NormalizationError):
        normalize_int("25.0")
    with pytest.raises(NormalizationError):
        normalize_date("2025-09-15T10:00:00Z")

