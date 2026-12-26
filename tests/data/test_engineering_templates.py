"""Automated verification tests for generated empty Engineering College v0.3.1 Excel templates."""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path

import openpyxl
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "generate_engineering_templates.py"
TEMPLATES_DIR = PROJECT_ROOT / "templates" / "engineering_college"
SUBJECT_XLSX = TEMPLATES_DIR / "Subject_Level_Historical_Template_v0.3.1.xlsx"
SEMESTER_XLSX = TEMPLATES_DIR / "Semester_Level_Historical_Template_v0.3.1.xlsx"
EXAMPLE_CONFIG = PROJECT_ROOT / "config" / "engineering_institution_config.example.json"


def _load_generator():
    spec = importlib.util.spec_from_file_location("gen_eng_templates", SCRIPT_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _headers(ws) -> list[str]:
    return [ws.cell(row=1, column=c).value for c in range(1, ws.max_column + 1)]


def _assert_hidden_allowed_values_refs_valid(wb: openpyxl.Workbook) -> None:
    assert "_AllowedValues" in wb.sheetnames
    ws_av = wb["_AllowedValues"]
    assert ws_av.sheet_state == "hidden"
    av_keys = {ws_av.cell(row=1, column=c).value: c for c in range(1, ws_av.max_column + 1)}
    assert len(av_keys) >= 10
    for k, c in av_keys.items():
        # Every lookup list must contain at least one non-empty allowed value
        assert ws_av.cell(row=2, column=c).value not in (None, ""), f"Empty lookup list for {k}"

    dv_count = 0
    for name in wb.sheetnames:
        if name in {"Instructions", "_AllowedValues"}:
            continue
        ws = wb[name]
        for dv in ws.data_validations.dataValidation:
            dv_count += 1
            if dv.type == "list" and dv.formula1 and "'_AllowedValues'!" in dv.formula1:
                # Parse column letter and verify row 2 is non-empty
                col_part = dv.formula1.split("$")[1]
                col_idx = openpyxl.utils.column_index_from_string(col_part)
                assert ws_av.cell(row=2, column=col_idx).value not in (None, "")
    assert dv_count >= 15


def test_generator_has_zero_oulad_or_ml_imports() -> None:
    tree = ast.parse(SCRIPT_PATH.read_text(encoding="utf-8"))
    forbidden = ("oulad", "ml_pipeline", "xgboost", "sklearn", "shap", "joblib", "groq", "openrouter")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                assert not any(f in a.name.lower() for f in forbidden), a.name
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            assert not any(f in mod.lower() for f in forbidden), mod


def test_subject_template_structure_validations_and_empty_rows() -> None:
    assert SUBJECT_XLSX.is_file(), f"Missing generated template: {SUBJECT_XLSX}"
    wb = openpyxl.load_workbook(SUBJECT_XLSX)
    expected_sheets = [
        "Instructions",
        "Metadata",
        "Subjects_Offerings",
        "Assessment_Components",
        "Student_Enrollments",
        "Attendance_Snapshots",
        "Assessment_Marks",
        "Enrollment_Status_Audit",
        "Semester_Status_Audit",
        "Final_Outcomes_TargetOnly",
        "_AllowedValues",
    ]
    assert wb.sheetnames == expected_sheets
    _assert_hidden_allowed_values_refs_valid(wb)

    # Confirm ZERO fabricated student rows on every data sheet & unprotected sheets
    data_sheets = expected_sheets[2:-1]
    for s_name in data_sheets:
        ws = wb[s_name]
        assert ws.protection.sheet is False
        assert ws.freeze_panes is not None
        assert ws.auto_filter.ref is not None
        assert ws.max_row == 1, f"Template sheet {s_name} should contain header row only (got max_row={ws.max_row})"
        assert not any(any(v is not None for v in row) for row in ws.iter_rows(min_row=2, values_only=True)), (
            f"Unexpected data row in {s_name}"
        )

    # Check grain separation rules
    enr_h = _headers(wb["Student_Enrollments"])
    assert "classes_conducted" not in enr_h and "attendance_pct_raw" not in enr_h
    assert "internal_final_score" not in enr_h and "result_status" not in enr_h
    assert "applicable_regulation_code" in enr_h and "previous_offering_code" in enr_h
    assert "prior_outcomes_as_of_date" in enr_h and "prior_missing_reason" in enr_h

    att_h = _headers(wb["Attendance_Snapshots"])
    assert "condonation_status" in att_h and "as_of_date" in att_h
    marks_h = _headers(wb["Assessment_Marks"])
    assert "attempt_seq" in marks_h and "is_initial_attempt" in marks_h and "graded_date" in marks_h
    assert "result_status" not in marks_h and "sgpa" not in marks_h
    out_h = _headers(wb["Final_Outcomes_TargetOnly"])
    assert "outcome_type" in out_h and "is_primary_first_sit" in out_h and "grace_marks_added" in out_h

    # Date & numeric validations exist on Assessment_Marks / Attendance_Snapshots
    marks_dv_types = {dv.type for dv in wb["Assessment_Marks"].data_validations.dataValidation}
    assert {"list", "whole", "decimal", "date"}.issubset(marks_dv_types)

    # Check Instructions documents unique keys and template/schema version
    inst_text = "\n".join(str(v) for row in wb["Instructions"].iter_rows(values_only=True) for v in row if v is not None)
    assert "0.3.1" in inst_text and "0.3.0-draft" in inst_text
    assert "UNIQUE(anonymous_student_id, offering_code, component_code, attempt_seq)" in inst_text
    assert "NEVER enter student names" in inst_text


def test_semester_template_structure_validations_and_empty_rows() -> None:
    assert SEMESTER_XLSX.is_file(), f"Missing generated template: {SEMESTER_XLSX}"
    wb = openpyxl.load_workbook(SEMESTER_XLSX)
    expected_sheets = [
        "Instructions",
        "Metadata",
        "Semester_Snapshot_Inputs",
        "Semester_Status_Audit",
        "Final_Semester_Outcomes",
        "_AllowedValues",
    ]
    assert wb.sheetnames == expected_sheets
    _assert_hidden_allowed_values_refs_valid(wb)

    for s_name in expected_sheets[2:-1]:
        ws = wb[s_name]
        assert ws.protection.sheet is False
        assert ws.freeze_panes is not None
        assert ws.auto_filter.ref is not None
        assert ws.max_row == 1, f"Template sheet {s_name} should be empty except Row 1 headers"

    snap_h = _headers(wb["Semester_Snapshot_Inputs"])
    assert "semester_label" in snap_h and "cutoff_checkpoint_code" in snap_h
    assert "prior_outcomes_as_of_date" in snap_h and "prior_missing_reason" in snap_h
    assert "total_components_absent_to_cutoff" in snap_h
    assert "total_components_pending_to_cutoff" in snap_h
    assert "total_components_exempt_to_cutoff" in snap_h
    # Confirm zero target/outcome/audit leakage on feature sheet
    assert "sgpa" not in snap_h and "semester_result_status" not in snap_h
    assert "enrollment_status_audit_only" not in snap_h

    out_h = _headers(wb["Final_Semester_Outcomes"])
    assert "outcome_revision_seq" in out_h and "outcome_event_type" in out_h and "is_initial_declaration" in out_h
    assert "detention_reason" in out_h and "outcome_recorded_date" in out_h

    snap_dv_types = {dv.type for dv in wb["Semester_Snapshot_Inputs"].data_validations.dataValidation}
    assert {"list", "whole", "decimal", "date"}.issubset(snap_dv_types)

    inst_text = "\n".join(str(v) for row in wb["Instructions"].iter_rows(values_only=True) for v in row if v is not None)
    assert "UNIQUE(anonymous_student_id, semester_label, cutoff_checkpoint_code)" in inst_text
    assert "UNIQUE(anonymous_student_id, semester_label, outcome_revision_seq)" in inst_text


def test_generator_accepts_validated_draft_config(tmp_path: Path) -> None:
    mod = _load_generator()
    import json

    cfg = json.loads(EXAMPLE_CONFIG.read_text(encoding="utf-8"))
    sub_out = tmp_path / "sub.xlsx"
    sem_out = tmp_path / "sem.xlsx"
    mod.generate_subject_template(sub_out, config=cfg)
    mod.generate_semester_template(sem_out, config=cfg)
    assert sub_out.is_file() and sem_out.is_file()
    wb_sub = openpyxl.load_workbook(sub_out)
    meta_vals = {wb_sub["Metadata"].cell(r, 1).value: wb_sub["Metadata"].cell(r, 2).value for r in range(2, wb_sub["Metadata"].max_row + 1)}
    assert meta_vals["institution_code"] == "INST_EXAMPLE"
    assert meta_vals["regulation_code"] == "REG_EXAMPLE"
    assert meta_vals["template_version"] == "0.3.1"
