"""Unit tests for the multi-rule Excel validator."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.excel_validator import validate_excel_file  # noqa: E402

SCHEMA_PATH = PROJECT_ROOT / "config" / "academic_schema.json"
SAMPLE_DIR = PROJECT_ROOT / "sample_data"


@pytest.fixture
def default_schema() -> dict:
    with SCHEMA_PATH.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def test_valid_sample_excel_passes_with_sparse_warnings(default_schema):
    path = SAMPLE_DIR / "demo_students_valid.xlsx"
    report, records = validate_excel_file(path, path.name, default_schema)

    assert report["can_process"] is True
    assert report["error_count"] == 0
    assert report["total_rows"] == 60
    assert len(records) == 60
    assert report["warning_count"] == 3  # 3 sparse optional blanks
    status_by_rule = {c["rule_code"]: c["status"] for c in report["checks"]}
    assert status_by_rule["FILE_FORMAT"] == "passed"
    assert status_by_rule["REQUIRED_COLUMNS"] == "passed"
    assert status_by_rule["DUPLICATE_ID"] == "passed"
    assert status_by_rule["MISSING_VALUE"] == "warning"
    assert status_by_rule["INVALID_SCORE"] == "passed"
    assert status_by_rule["ATTENDANCE_RANGE"] == "passed"


def test_custom_header_aliases_resolve(default_schema):
    path = SAMPLE_DIR / "demo_students_custom_headers.xlsx"
    report, records = validate_excel_file(path, path.name, default_schema)

    assert report["can_process"] is True
    assert report["total_rows"] == 30
    assert len(records) == 30
    by_name = {m["canonical_name"]: m for m in report["column_mappings"]}
    assert by_name["student_id"]["matched_header"] == "Roll No"
    assert by_name["student_id"]["match_type"] == "alias"
    assert by_name["attendance_pct"]["matched_header"] == "Attendance %"
    assert by_name["previous_gpa"]["matched_header"] == "CGPA"


def test_error_fixture_catches_all_validation_rules(default_schema):
    path = SAMPLE_DIR / "demo_students_with_errors.xlsx"
    report, records = validate_excel_file(path, path.name, default_schema)

    assert report["can_process"] is False
    assert records == []
    assert report["error_count"] >= 9

    rules_with_errors = {i["rule"] for i in report["issues"] if i["severity"] == "error"}
    assert "DUPLICATE_ID" in rules_with_errors
    assert "MISSING_VALUE" in rules_with_errors
    assert "ATTENDANCE_RANGE" in rules_with_errors
    assert "INVALID_SCORE" in rules_with_errors
    assert "INVALID_INTEGER" in rules_with_errors

    status_by_rule = {c["rule_code"]: c["status"] for c in report["checks"]}
    assert status_by_rule["DUPLICATE_ID"] == "failed"
    assert status_by_rule["ATTENDANCE_RANGE"] == "failed"
    assert status_by_rule["INVALID_SCORE"] == "failed"


@pytest.mark.parametrize("bad_name", ["records.csv", "records.xls", "records.pdf", "records.txt"])
def test_unsupported_file_extensions_rejected(tmp_path: Path, default_schema, bad_name: str):
    dummy = tmp_path / bad_name
    dummy.write_text("col1,col2\n1,2\n", encoding="utf-8")
    report, records = validate_excel_file(dummy, bad_name, default_schema)

    assert report["can_process"] is False
    assert records == []
    assert report["issues"][0]["rule"] == "FILE_FORMAT"


def test_corrupt_xlsx_rejected(tmp_path: Path, default_schema):
    bad = tmp_path / "corrupt.xlsx"
    bad.write_bytes(b"not a valid zip or excel file")
    report, records = validate_excel_file(bad, bad.name, default_schema)

    assert report["can_process"] is False
    assert records == []
    assert report["issues"][0]["rule"] == "FILE_CORRUPT"


def test_empty_workbook_rejected(tmp_path: Path, default_schema):
    empty_path = tmp_path / "empty.xlsx"
    wb = openpyxl.Workbook()
    wb.save(empty_path)
    report, records = validate_excel_file(empty_path, empty_path.name, default_schema)

    assert report["can_process"] is False
    assert records == []
    assert report["issues"][0]["rule"] == "FILE_EMPTY"


def test_configurable_scale_normalization(tmp_path: Path, default_schema):
    schema = copy.deepcopy(default_schema)
    for col in schema["columns"]:
        if col["name"] == "previous_gpa":
            col["max_value"] = 4.0  # 4-point GPA scale in Excel -> model scale 0-10
        elif col["name"] == "internal_assessment_1":
            col["max_value"] = 25.0  # 25-mark midterm in Excel -> model scale 0-100

    df = pd.DataFrame(
        [
            {
                "student_id": "S100",
                "student_name": "Test Student",
                "attendance_pct": 85.0,
                "internal_assessment_1": 20.0,  # Expect 80.0 on 0-100 model scale
                "internal_assessment_2": 72.0,
                "assignment_avg": 80.0,
                "quiz_avg": 75.0,
                "previous_gpa": 3.2,  # Expect 8.0 on 0-10 model scale
            }
        ]
    )
    xlsx = tmp_path / "scaled.xlsx"
    df.to_excel(xlsx, index=False)

    report, records = validate_excel_file(xlsx, xlsx.name, schema)
    assert report["can_process"] is True
    assert len(report["scale_conversions"]) == 2
    assert records[0]["raw_features"]["internal_assessment_1"] == 20.0
    assert records[0]["normalized_features"]["internal_assessment_1"] == 80.0
    assert records[0]["raw_features"]["previous_gpa"] == 3.2
    assert records[0]["normalized_features"]["previous_gpa"] == 8.0


def test_manual_column_override_maps_unrecognized_header(tmp_path: Path, default_schema):
    df = pd.DataFrame(
        [
            {
                "CustomKey": "X1",
                "Learner": "Asha Rao",
                "AttendScore": 90.0,
                "internal_assessment_1": 75.0,
                "internal_assessment_2": 78.0,
                "assignment_avg": 82.0,
                "quiz_avg": 80.0,
                "previous_gpa": 8.2,
            }
        ]
    )
    xlsx = tmp_path / "custom.xlsx"
    df.to_excel(xlsx, index=False)

    # Without overrides, required columns are missing
    report_fail, _ = validate_excel_file(xlsx, xlsx.name, default_schema)
    assert report_fail["can_process"] is False

    # With manual overrides, validation passes
    report_ok, records = validate_excel_file(
        xlsx,
        xlsx.name,
        default_schema,
        column_overrides={
            "student_id": "CustomKey",
            "student_name": "Learner",
            "attendance_pct": "AttendScore",
        },
    )
    assert report_ok["can_process"] is True
    assert records[0]["student_id"] == "X1"
    assert records[0]["raw_features"]["attendance_pct"] == 90.0


def test_excessive_missing_required_feature_blocks_processing(tmp_path: Path, default_schema):
    df = pd.DataFrame(
        [
            {
                "student_id": f"M{i}",
                "student_name": f"Student {i}",
                "attendance_pct": None if i < 2 else 80.0,  # 50% missing > 20% threshold
                "internal_assessment_1": 70.0,
                "internal_assessment_2": 70.0,
                "assignment_avg": 70.0,
                "quiz_avg": 70.0,
                "previous_gpa": 7.0,
            }
            for i in range(4)
        ]
    )
    xlsx = tmp_path / "missing_heavy.xlsx"
    df.to_excel(xlsx, index=False)

    report, records = validate_excel_file(xlsx, xlsx.name, default_schema)
    assert report["can_process"] is False
    assert records == []
    assert any(i["column"] == "attendance_pct" and i["severity"] == "error" for i in report["issues"])

