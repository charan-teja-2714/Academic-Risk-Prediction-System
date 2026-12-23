"""End-to-end FastAPI integration tests using an isolated temporary SQLite database."""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
SAMPLE_DIR = PROJECT_ROOT / "sample_data"


@pytest.fixture
def client(tmp_path: Path, monkeypatch):
    # Configure isolated DB and upload storage before importing app
    db_file = tmp_path / "test_academic.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))

    import app.config as cfg
    import app.database as db
    import app.routers.uploads as uploads_router

    monkeypatch.setattr(cfg, "DB_PATH", db_file)
    monkeypatch.setattr(db, "DB_PATH", db_file)
    monkeypatch.setattr(cfg, "UPLOAD_DIR", upload_dir)
    monkeypatch.setattr(uploads_router, "UPLOAD_DIR", upload_dir)

    from app.main import app

    with TestClient(app) as tc:
        yield tc


def test_health_and_model_info(client: TestClient):
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"
    assert r_health.json()["is_demo_model"] is True

    r_info = client.get("/api/model-info")
    assert r_info.status_code == 200
    data = r_info.json()
    assert data["active_version"] == "v1.0.0"
    assert "Logistic Regression" in data["model_comparison"]["classifiers"]
    assert "XGBoost" in data["model_comparison"]["classifiers"]
    assert "Random Forest" in data["model_comparison"]["classifiers"]


def test_full_upload_validate_process_explain_report_flow(client: TestClient):
    sample = SAMPLE_DIR / "demo_students_valid.xlsx"
    with sample.open("rb") as f:
        r_val = client.post(
            "/api/uploads/validate",
            files={"file": (sample.name, f, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            data={"is_demo": "true"},
        )
    assert r_val.status_code == 200
    val = r_val.json()
    assert val["can_process"] is True
    assert val["total_rows"] == 60
    assert val["error_count"] == 0
    upload_id = val["upload_id"]

    # Process validated upload
    r_proc = client.post(f"/api/uploads/{upload_id}/process", json={"batch_label": "Unit Test Cohort"})
    assert r_proc.status_code == 200
    proc = r_proc.json()
    batch_id = proc["batch_id"]
    assert proc["student_count"] == 60
    assert proc["is_demo"] is True
    assert sum(proc["risk_counts"].values()) == 60

    # Batch summary
    r_sum = client.get(f"/api/batches/{batch_id}")
    assert r_sum.status_code == 200
    summary = r_sum.json()
    assert summary["label"] == "Unit Test Cohort"
    assert len(summary["score_histogram"]) == 7
    assert len(summary["scatter_points"]) == 60
    assert len(summary["mean_abs_shap_global"]) > 0

    # Search, filter & sort students
    r_students = client.get(
        f"/api/batches/{batch_id}/students",
        params={"sort_by": "predicted_final_score", "sort_dir": "asc", "page_size": 10},
    )
    assert r_students.status_code == 200
    st_data = r_students.json()
    assert st_data["total"] == 60
    assert len(st_data["items"]) == 10
    scores = [item["predicted_final_score"] for item in st_data["items"]]
    assert scores == sorted(scores)

    # Individual student detail + SHAP factors
    record_id = st_data["items"][0]["record_id"]
    r_detail = client.get(f"/api/students/{record_id}")
    assert r_detail.status_code == 200
    detail = r_detail.json()
    assert abs(sum(detail["probabilities"].values()) - 1.0) < 0.01
    assert set(detail["classifier_contributions_by_class"].keys()) == {"High", "Moderate", "Low"}
    assert len(detail["regressor_contributions"]) > 0
    assert detail["is_demo"] is True

    # Download XLSX report and inspect sheets
    r_xlsx = client.get(f"/api/batches/{batch_id}/report", params={"format": "xlsx"})
    assert r_xlsx.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(r_xlsx.content))
    assert wb.sheetnames == ["Summary", "Student Predictions", "SHAP Explanations"]
    ws_pred = wb["Student Predictions"]
    assert ws_pred.max_row == 61  # header + 60 rows

    # Download CSV report
    r_csv = client.get(f"/api/batches/{batch_id}/report", params={"format": "csv"})
    assert r_csv.status_code == 200
    text = r_csv.content.decode("utf-8")
    assert "DEMO/SYNTHETIC MODEL WARNING" in text
    assert "predicted_risk_category" in text

    # Delete batch
    r_del = client.delete(f"/api/batches/{batch_id}")
    assert r_del.status_code == 200
    assert client.get(f"/api/batches/{batch_id}").status_code == 404


def test_invalid_excel_blocks_processing(client: TestClient):
    r_demo = client.post("/api/uploads/demo", params={"variant": "errors"})
    assert r_demo.status_code == 200
    val = r_demo.json()
    assert val["can_process"] is False
    assert val["error_count"] >= 9

    r_proc = client.post(f"/api/uploads/{val['upload_id']}/process")
    assert r_proc.status_code == 422


def test_custom_header_demo_processes_cleanly(client: TestClient):
    r_demo = client.post("/api/uploads/demo", params={"variant": "custom_headers"})
    assert r_demo.status_code == 200
    val = r_demo.json()
    assert val["can_process"] is True

    r_proc = client.post(f"/api/uploads/{val['upload_id']}/process")
    assert r_proc.status_code == 200
    assert r_proc.json()["student_count"] == 30


def test_schema_update_and_reset(client: TestClient):
    r_get = client.get("/api/schema")
    assert r_get.status_code == 200
    schema = r_get.json()

    # Invalid range (max <= min) rejected by Pydantic
    bad = {**schema, "columns": [dict(c) for c in schema["columns"]]}
    for col in bad["columns"]:
        if col["name"] == "previous_gpa":
            col["min_value"] = 5.0
            col["max_value"] = 4.0
    assert client.put("/api/schema", json=bad).status_code == 422

    # Valid update (4.0 GPA scale)
    good = {**schema, "columns": [dict(c) for c in schema["columns"]]}
    for col in good["columns"]:
        if col["name"] == "previous_gpa":
            col["min_value"] = 0.0
            col["max_value"] = 4.0
    r_put = client.put("/api/schema", json=good)
    assert r_put.status_code == 200
    updated_gpa = next(c for c in r_put.json()["columns"] if c["name"] == "previous_gpa")
    assert updated_gpa["max_value"] == 4.0

    # Reset back to default (10.0)
    r_reset = client.post("/api/schema/reset")
    assert r_reset.status_code == 200
    reset_gpa = next(c for c in r_reset.json()["columns"] if c["name"] == "previous_gpa")
    assert reset_gpa["max_value"] == 10.0

