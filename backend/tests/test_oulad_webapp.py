"""Integration & consistency tests for the OULAD Individual + Bulk Excel Prediction web app.

Uses the ACTUAL saved model pipelines in `backend/models/oulad/` (never retrains, never modifies).
Uses an isolated temporary SQLite database per test session so production history stays clean.
"""

from __future__ import annotations

import io
import sys
from pathlib import Path
from unittest.mock import patch

import openpyxl
import pandas as pd
import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import database as app_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services.oulad_excel_service import (  # noqa: E402
    generate_template_workbook,
    validate_bulk_upload,
)
from app.services.oulad_prediction_service import (  # noqa: E402
    OuladModelLoadError,
    OuladPredictionService,
    oulad_prediction_service,
)
from app.services.oulad_schema import (  # noqa: E402
    CORE_FIELD_SPECS,
    CORE_SPEC_BY_FEATURE,
    STUDENT_REF_COLUMN,
)


def _sample_row_dict(ref: str = "STU-101", **overrides) -> dict:
    base = {
        "Student Reference": ref,
        "Gender": "F",
        "Age Band": "0-35",
        "Highest Education": "A Level or Equivalent",
        "IMD Band": "40-50%",
        "Region": "Scotland",
        "Disability Status": "N",
        "Previous Attempts": 0,
        "Studied Credits": 60,
        "Course Length (Days)": 262,
        "Registration Day (Relative to Start)": -45,
        "Assessments Due by Checkpoint": 2,
        "Assessments Submitted": 2,
        "Assessments Scored": 2,
        "Banked Assessments": 0,
        "Due Assessments Submitted": 2,
        "Late Assessments Submitted": 0,
        "Mean Assessment Score (0-100)": 78.5,
        "Minimum Assessment Score (0-100)": 72.0,
        "Maximum Assessment Score (0-100)": 85.0,
        "Assessment Score Std Dev": 9.19,
        "Latest Assessment Score (0-100)": 85.0,
        "Weighted Assessment Score % (0-100)": 79.0,
        "Latest Submission Day (Relative to Start)": 48,
        "Average Days Early/Late": -2.0,
        "VLE Total Clicks": 420,
        "VLE Active Days": 22,
        "VLE Distinct Resources": 30,
        "VLE Distinct Activity Types": 7,
        "VLE Pre-Course Clicks": 25,
        "VLE Recent Clicks (Last 14 Days)": 90,
        "VLE Recent Active Days (Last 14 Days)": 6,
        "VLE First Activity Day (Relative to Start)": -10,
        "VLE Last Activity Day (Relative to Start)": 58,
    }
    base.update(overrides)
    return base


def _make_xlsx_bytes(rows: list[dict], extra_headers: list[str] | None = None, sheet_name: str = "Student Data") -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name
    headers = list(rows[0].keys()) if rows else [STUDENT_REF_COLUMN]
    if extra_headers:
        for h in extra_headers:
            if h not in headers:
                headers.append(h)
    ws.append(headers)
    for row in rows:
        ws.append([row.get(h) for h in headers])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _make_csv_bytes(rows: list[dict]) -> bytes:
    df = pd.DataFrame(rows)
    return df.to_csv(index=False).encode("utf-8")


@pytest.fixture()
def isolated_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_oulad_app.db"
    app_db.init_db(db_file)
    monkeypatch.setattr(app_db, "DB_PATH", db_file)
    oulad_prediction_service.ensure_loaded()
    with TestClient(app) as client:
        yield client


def test_ml_service_loads_all_8_models_and_verifies_ordering() -> None:
    svc = OuladPredictionService()
    svc.load()
    assert svc.is_loaded
    assert len(svc.feature_names) == 57
    assert len(svc.numeric_features) == 51
    assert len(svc.categorical_features) == 6
    for day in (28, 60, 90, 120):
        assert svc.binary_class_orders[day] == [0, 1]
        assert svc.multiclass_class_orders[day] == [0, 1, 2, 3]
        assert day in svc.binary_models
        assert day in svc.multiclass_models


def test_health_and_model_info_endpoints(isolated_client: TestClient) -> None:
    h = isolated_client.get("/api/health")
    assert h.status_code == 200
    hb = h.json()
    assert hb["status"] == "ok"
    assert hb["models_loaded"] is True
    assert hb["binary_models_count"] == 4
    assert hb["multiclass_models_count"] == 4
    assert hb["probabilities_calibrated"] is False

    mi = isolated_client.get("/api/model-info")
    assert mi.status_code == 200
    mb = mi.json()
    assert mb["feature_schema"]["total_model_features"] == 57
    assert mb["binary_model"]["verified_class_ordering"]["60"] == [0, 1]
    assert mb["multiclass_model"]["verified_class_ordering"]["60"] == [0, 1, 2, 3]
    assert len(mb["evaluation_summary"]) == 8


def test_individual_and_bulk_predictions_match_identically(isolated_client: TestClient) -> None:
    legacy_row = _sample_row_dict("STU-MATCH-01")
    # Build a row using the NEW friendly Excel headers (matching the redesigned template)
    legacy_to_feature = {
        alias: spec.model_feature
        for spec in CORE_FIELD_SPECS
        for alias in (spec.excel_header, *spec.aliases)
    }
    features = {
        legacy_to_feature[k]: v
        for k, v in legacy_row.items()
        if k in legacy_to_feature
    }
    row = {STUDENT_REF_COLUMN: "STU-MATCH-01"}
    for feat, val in features.items():
        row[CORE_SPEC_BY_FEATURE[feat].excel_header] = val

    ind_resp = isolated_client.post(
        "/api/predict",
        json={"student_reference": "STU-MATCH-01", "checkpoint_day": 60, "features": features},
    )
    assert ind_resp.status_code == 200, ind_resp.text
    ind = ind_resp.json()
    assert ind["risk_status"] in {"At Risk", "Not At Risk"}
    assert ind["predicted_outcome"] in {"Distinction", "Pass", "Fail", "Withdrawn"}
    assert ind["probabilities_calibrated"] is False
    assert ind["data_completeness"] == "partial_core_oulad"
    assert ind["imputed_features_count"] == 20  # 20 granular plugin-specific vle_clicks_*

    xlsx = _make_xlsx_bytes([row])
    blk_resp = isolated_client.post(
        "/api/predict/bulk",
        files={"file": ("single.xlsx", xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"checkpoint": "60"},
    )
    assert blk_resp.status_code == 200, blk_resp.text
    blk = blk_resp.json()["results"][0]

    assert ind["risk_status"] == blk["risk_status"]
    assert ind["risk_score"] == blk["risk_score"]
    assert ind["predicted_outcome"] == blk["predicted_outcome"]
    assert ind["class_scores"] == blk["class_scores"]


def test_individual_validation_missing_vle_and_model_error(isolated_client: TestClient) -> None:
    # Missing VLE allowed but honestly flagged as limited_missing_vle
    r_lim = isolated_client.post(
        "/api/predict",
        json={
            "student_reference": "STU-NO-VLE",
            "checkpoint_day": 60,
            "features": {
                "num_of_prev_attempts": 0,
                "studied_credits": 60,
                "assess_due_count_by_cutoff": 2,
                "assess_submitted_count": 0,
            },
        },
    )
    assert r_lim.status_code == 200, r_lim.text
    assert r_lim.json()["data_completeness"] == "limited_missing_vle"
    assert any("classroom attendance" in w.lower() for w in r_lim.json()["warnings"])

    # Invalid numeric, categorical, cutoff violation, and missing required fields
    r_bad = isolated_client.post(
        "/api/predict",
        json={
            "student_reference": "STU-BAD",
            "checkpoint_day": 28,
            "features": {
                "age_band": "invalid-age",
                "studied_credits": "not-a-number",
                "assess_latest_submit_day": 45,  # > Day 28!
            },
        },
    )
    assert r_bad.status_code == 422

    # Model load error returns 503 cleanly without stack trace
    with patch.object(oulad_prediction_service, "predict_records", side_effect=OuladModelLoadError("missing")):
        r_503 = isolated_client.post(
            "/api/predict",
            json={
                "student_reference": "STU-ERR",
                "checkpoint_day": 60,
                "features": {
                    "num_of_prev_attempts": 0,
                    "studied_credits": 60,
                    "assess_due_count_by_cutoff": 2,
                    "assess_submitted_count": 1,
                },
            },
        )
    assert r_503.status_code == 503
    assert "Traceback" not in r_503.text


def test_template_download_structure_and_validation(isolated_client: TestClient) -> None:
    resp = isolated_client.get("/api/bulk/template")
    assert resp.status_code == 200
    assert "spreadsheetml" in resp.headers["content-type"]
    wb = openpyxl.load_workbook(io.BytesIO(resp.content))
    assert "Instructions" in wb.sheetnames
    assert "Student Data" in wb.sheetnames
    ws = wb["Student Data"]
    headers = [ws.cell(row=1, column=c).value for c in range(1, ws.max_column + 1)]
    assert STUDENT_REF_COLUMN in headers
    assert "Classroom Attendance" not in headers
    assert ws.cell(row=2, column=1).value.startswith("EXAMPLE-")
    assert ws.freeze_panes == "B2"
    assert len(ws.data_validations.dataValidation) >= 10

    # Uploading untouched template flags EXAMPLE-001 instead of silently scoring it
    val = validate_bulk_upload(resp.content, "template.xlsx", checkpoint_day=60)
    assert val["valid_rows_count"] == 0
    assert val["invalid_rows_count"] == 1
    assert "Example template row" in val["errors"][0]["error"]


def test_bulk_excel_csv_validation_mixed_rows_order_and_exports(isolated_client: TestClient) -> None:
    # 1. Empty workbook rejected
    empty_wb = openpyxl.Workbook()
    buf_empty = io.BytesIO()
    empty_wb.save(buf_empty)
    r_empty = isolated_client.post(
        "/api/bulk/validate",
        files={"file": ("empty.xlsx", buf_empty.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"checkpoint": "60"},
    )
    assert r_empty.status_code == 400

    # 2. Missing required columns
    bad_cols = _make_xlsx_bytes([{"Student Reference": "S1", "Gender": "F"}])
    r_miss = isolated_client.post(
        "/api/bulk/validate",
        files={"file": ("missing.xlsx", bad_cols, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"checkpoint": "60"},
    )
    assert r_miss.status_code == 200
    assert len(r_miss.json()["missing_required_columns"]) >= 1

    # 3. Valid CSV upload works
    csv_bytes = _make_csv_bytes([_sample_row_dict("CSV-Z"), _sample_row_dict("CSV-A", **{"Assessments Submitted": 0, "Assessments Scored": 0, "Banked Assessments": 0, "Late Assessments Submitted": 0, "Due Assessments Submitted": 0, "Mean Assessment Score (0-100)": None, "Minimum Assessment Score (0-100)": None, "Maximum Assessment Score (0-100)": None, "Assessment Score Std Dev": None, "Latest Assessment Score (0-100)": None, "Weighted Assessment Score % (0-100)": None, "Latest Submission Day (Relative to Start)": None, "Average Days Early/Late": None})])
    r_csv = isolated_client.post(
        "/api/predict/bulk",
        files={"file": ("batch.csv", csv_bytes, "text/csv")},
        data={"checkpoint": "60"},
    )
    assert r_csv.status_code == 200
    assert [r["student_reference"] for r in r_csv.json()["results"]] == ["CSV-Z", "CSV-A"]

    # 4. Mixed valid & invalid Excel rows + unexpected attendance column + duplicate ref
    rows = [
        _sample_row_dict("Z-900", **{"Attendance %": 88}),
        _sample_row_dict("BAD-CAT", **{"Age Band": "99-120"}),
        _sample_row_dict("BAD-NUM", **{"Mean Assessment Score (0-100)": "eighty"}),
        _sample_row_dict("Z-900"),  # duplicate ref
        _sample_row_dict("BAD-MISS", **{"Previous Attempts": None}),
        _sample_row_dict("A-100", **{"VLE Total Clicks": 0, "VLE Active Days": 0, "VLE First Activity Day (Relative to Start)": None, "VLE Last Activity Day (Relative to Start)": None}),
    ]
    mixed_bytes = _make_xlsx_bytes(rows, extra_headers=["Attendance %"])
    r_val = isolated_client.post(
        "/api/bulk/validate",
        files={"file": ("mixed.xlsx", mixed_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"checkpoint": "60"},
    )
    assert r_val.status_code == 200
    vb = r_val.json()
    assert vb["total_rows"] == 6
    assert vb["valid_rows_count"] == 2
    assert vb["invalid_rows_count"] == 4
    assert "Attendance %" in vb["unexpected_columns"]
    assert any("attendance" in w.lower() for w in vb["warnings"])

    # Download validation error report (.xlsx)
    vr = isolated_client.get(f"/api/bulk/validation-report/{vb['validation_id']}")
    assert vr.status_code == 200
    vr_wb = openpyxl.load_workbook(io.BytesIO(vr.content))
    assert "Validation Errors" in vr_wb.sheetnames

    # Run bulk prediction — preserves original order [Z-900 (row 2), A-100 (row 7)] and keeps invalid errors!
    r_blk = isolated_client.post(
        "/api/predict/bulk",
        files={"file": ("mixed.xlsx", mixed_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"checkpoint": "60"},
    )
    assert r_blk.status_code == 200
    bb = r_blk.json()
    assert bb["valid_rows_count"] == 2
    assert bb["invalid_rows_count"] == 4
    assert [r["student_reference"] for r in bb["results"]] == ["Z-900", "A-100"]
    assert [r["excel_row"] for r in bb["results"]] == [2, 7]

    # Export multi-sheet Excel prediction report
    exp = isolated_client.get(f"/api/bulk/{bb['batch_id']}/export")
    assert exp.status_code == 200
    exp_wb = openpyxl.load_workbook(io.BytesIO(exp.content))
    assert exp_wb.sheetnames == ["Prediction Results", "Summary", "Validation Errors"]
    assert exp_wb["Prediction Results"].max_row == 3  # header + 2 valid rows

    # History endpoint reflects real persisted runs
    hist = isolated_client.get("/api/history")
    assert hist.status_code == 200
    assert hist.json()["summary"]["total_bulk_uploads"] == 2
    assert hist.json()["summary"]["total_students_evaluated"] == 4


def test_bulk_large_batch_250_rows(isolated_client: TestClient) -> None:
    rows = [_sample_row_dict(f"STU-{i:04d}", **{"VLE Total Clicks": i * 5}) for i in range(250)]
    xlsx = _make_xlsx_bytes(rows)
    resp = isolated_client.post(
        "/api/predict/bulk",
        files={"file": ("large_250.xlsx", xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"checkpoint": "90"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["valid_rows_count"] == 250
    assert body["invalid_rows_count"] == 0
    assert len(body["results"]) == 250
    assert body["results"][0]["student_reference"] == "STU-0000"
    assert body["results"][-1]["student_reference"] == "STU-0249"

