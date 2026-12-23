"""Excel upload, pre-processing validation, re-validation, demo loading, and batch prediction processing."""

from __future__ import annotations

import json
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.config import SAMPLE_DATA_DIR, UPLOAD_DIR
from app.database import get_conn
from app.models.schemas import ProcessUploadRequest, RevalidateRequest
from app.services.excel_validator import validate_excel_file
from app.services.model_service import model_service
from app.services.schema_service import get_active_schema

router = APIRouter(prefix="/api/uploads", tags=["uploads"])


def _sanitize_filename(name: str) -> str:
    base = Path(name or "upload.xlsx").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base)
    return cleaned or "upload.xlsx"


def _persist_upload(
    upload_id: str,
    filename: str,
    stored_path: Path,
    report: dict[str, Any],
    schema: dict[str, Any],
    is_demo: bool,
    column_overrides: dict[str, str] | None = None,
) -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    col_map = {m["canonical_name"]: m["matched_header"] for m in report.get("column_mappings", []) if m.get("matched_header")}
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO uploads (
                upload_id, filename, stored_path, sheet_name, is_demo, status,
                row_count, column_mapping_json, column_overrides_json,
                validation_report_json, schema_snapshot_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                upload_id,
                filename,
                str(stored_path),
                report.get("selected_sheet"),
                1 if is_demo else 0,
                report["status"],
                report["total_rows"],
                json.dumps(col_map),
                json.dumps(column_overrides or {}),
                json.dumps(report),
                json.dumps(schema),
                now,
            ),
        )
    return {
        "upload_id": upload_id,
        "is_demo": is_demo,
        "created_at": now,
        **report,
    }


def _compute_batch_summary(predictions: list[dict[str, Any]], feature_names: list[str], display_map: dict[str, str]) -> dict[str, Any]:
    scores = [float(p["predicted_final_score"]) for p in predictions]
    bins = [(0, 40, "0–39"), (40, 50, "40–49"), (50, 60, "50–59"), (60, 70, "60–69"), (70, 80, "70–79"), (80, 90, "80–89"), (90, 101, "90–100")]
    histogram = []
    for lo, hi, label in bins:
        cnt = sum(1 for s in scores if lo <= s < hi)
        histogram.append({"range": label, "count": cnt})

    prog_map: dict[str, dict[str, int]] = {}
    for p in predictions:
        prog = p.get("program") or "Unspecified"
        prog_map.setdefault(prog, {"Low": 0, "Moderate": 0, "High": 0})
        prog_map[prog][p["predicted_risk_category"]] += 1
    program_breakdown = [
        {"program": prog, "Low": counts["Low"], "Moderate": counts["Moderate"], "High": counts["High"]}
        for prog, counts in sorted(prog_map.items())
    ]

    scatter_points = [
        {
            "record_id": p.get("record_id"),
            "student_id": p["student_id"],
            "student_name": p["student_name"],
            "attendance_pct": p["raw_features"].get("attendance_pct"),
            "predicted_final_score": p["predicted_final_score"],
            "prob_high": p["prob_high"],
            "risk_category": p["predicted_risk_category"],
        }
        for p in predictions
    ]

    # Cohort-level mean |SHAP| toward High Risk (genuine aggregated SHAP magnitudes)
    mean_abs_shap = []
    for fname in feature_names:
        vals = [abs(p["shap_explanation"]["classifier_shap_values"]["High"].get(fname, 0.0)) for p in predictions]
        mean_abs_shap.append(
            {
                "feature": fname,
                "display_name": display_map.get(fname, fname),
                "mean_abs_shap": round(float(np.mean(vals)) if vals else 0.0, 4),
            }
        )
    mean_abs_shap.sort(key=lambda x: x["mean_abs_shap"], reverse=True)

    return {
        "score_histogram": histogram,
        "program_breakdown": program_breakdown,
        "scatter_points": scatter_points,
        "mean_abs_shap_global": mean_abs_shap,
    }


@router.get("/sample-files/{sample_key}")
def download_sample_file(sample_key: str):
    """Allow faculty to download sample test Excel fixtures directly from the UI."""
    allowed = {
        "valid": "demo_students_valid.xlsx",
        "custom_headers": "demo_students_custom_headers.xlsx",
        "errors": "demo_students_with_errors.xlsx",
    }
    filename = allowed.get(sample_key)
    if not filename:
        raise HTTPException(status_code=404, detail="Unknown sample file key.")
    path = SAMPLE_DATA_DIR / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Sample file missing on server: {filename}")
    return FileResponse(
        path=str(path),
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@router.post("/validate")
async def upload_and_validate(
    file: UploadFile = File(...),
    sheet_name: str | None = Form(default=None),
    column_overrides_json: str | None = Form(default=None),
    is_demo: bool = Form(default=False),
):
    """Upload an Excel file and run full validation BEFORE prediction processing."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided.")

    schema = get_active_schema()
    overrides: dict[str, str] = {}
    if column_overrides_json:
        try:
            overrides = json.loads(column_overrides_json)
            if not isinstance(overrides, dict):
                raise ValueError("Overrides must be a JSON object.")
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid column_overrides_json: {exc}") from exc

    upload_id = str(uuid.uuid4())
    safe_name = _sanitize_filename(file.filename)
    stored_path = UPLOAD_DIR / f"{upload_id}_{safe_name}"

    max_bytes = int(schema.get("max_file_size_mb", 10)) * 1024 * 1024
    written = 0
    try:
        with stored_path.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                written += len(chunk)
                if written > max_bytes + 1024 * 1024:
                    # Save enough to report exact file-size violation without exhausting disk
                    out.write(chunk)
                    break
                out.write(chunk)
    except Exception as exc:
        if stored_path.exists():
            stored_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"Failed to save uploaded file: {exc}") from exc

    report, _ = validate_excel_file(
        file_path=stored_path,
        original_filename=file.filename,
        schema=schema,
        sheet_name=sheet_name or None,
        column_overrides=overrides,
    )
    return _persist_upload(upload_id, file.filename, stored_path, report, schema, is_demo=is_demo, column_overrides=overrides)


@router.post("/demo")
def load_demo_dataset(variant: str = "valid"):
    """Load a built-in synthetic demo Excel file through the exact same validation pipeline."""
    mapping = {
        "valid": "demo_students_valid.xlsx",
        "custom_headers": "demo_students_custom_headers.xlsx",
        "errors": "demo_students_with_errors.xlsx",
    }
    filename = mapping.get(variant)
    if not filename:
        raise HTTPException(status_code=400, detail="Invalid demo variant. Choose 'valid', 'custom_headers', or 'errors'.")
    src = SAMPLE_DATA_DIR / filename
    if not src.exists():
        raise HTTPException(status_code=404, detail=f"Demo dataset not generated: {src.name}")

    schema = get_active_schema()
    upload_id = str(uuid.uuid4())
    stored_path = UPLOAD_DIR / f"{upload_id}_{filename}"
    shutil.copy2(src, stored_path)

    report, _ = validate_excel_file(stored_path, filename, schema)
    return _persist_upload(upload_id, filename, stored_path, report, schema, is_demo=True)


@router.get("/{upload_id}")
def get_upload_validation(upload_id: str):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM uploads WHERE upload_id = ?", (upload_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Upload record not found.")
    report = json.loads(row["validation_report_json"])
    return {
        "upload_id": row["upload_id"],
        "is_demo": bool(row["is_demo"]),
        "status": row["status"],
        "created_at": row["created_at"],
        **report,
    }


@router.post("/{upload_id}/revalidate")
def revalidate_upload(upload_id: str, payload: RevalidateRequest):
    """Re-validate an existing upload using a different worksheet, column mapping override, or updated schema."""
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM uploads WHERE upload_id = ?", (upload_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Upload record not found.")

    stored_path = Path(row["stored_path"])
    if not stored_path.exists():
        raise HTTPException(status_code=404, detail="Stored upload file is no longer available on disk.")

    schema = get_active_schema()
    sheet = payload.sheet_name or row["sheet_name"]
    overrides = payload.column_overrides

    report, _ = validate_excel_file(
        file_path=stored_path,
        original_filename=row["filename"],
        schema=schema,
        sheet_name=sheet,
        column_overrides=overrides,
    )
    col_map = {m["canonical_name"]: m["matched_header"] for m in report.get("column_mappings", []) if m.get("matched_header")}
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE uploads
            SET sheet_name = ?, status = ?, row_count = ?, column_mapping_json = ?,
                column_overrides_json = ?, validation_report_json = ?, schema_snapshot_json = ?
            WHERE upload_id = ?
            """,
            (
                report.get("selected_sheet"),
                report["status"],
                report["total_rows"],
                json.dumps(col_map),
                json.dumps(overrides),
                json.dumps(report),
                json.dumps(schema),
                upload_id,
            ),
        )
    return {
        "upload_id": upload_id,
        "is_demo": bool(row["is_demo"]),
        "created_at": row["created_at"],
        **report,
    }


@router.post("/{upload_id}/process")
def process_validated_upload(upload_id: str, payload: ProcessUploadRequest | None = None):
    """Run ML predictions and SHAP explanations on a validated Excel upload and persist results to SQLite."""
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM uploads WHERE upload_id = ?", (upload_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Upload record not found.")

    stored_path = Path(row["stored_path"])
    if not stored_path.exists():
        raise HTTPException(status_code=404, detail="Uploaded Excel file not found on disk.")

    schema = json.loads(row["schema_snapshot_json"])
    overrides = json.loads(row["column_overrides_json"] or "{}")

    report, parsed_records = validate_excel_file(
        file_path=stored_path,
        original_filename=row["filename"],
        schema=schema,
        sheet_name=row["sheet_name"],
        column_overrides=overrides,
    )
    if not report["can_process"] or not parsed_records:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Dataset has blocking validation errors and cannot be processed.",
                "error_count": report["error_count"],
                "checks": report["checks"],
            },
        )

    try:
        model_info = model_service.get_model_info()
        predictions = model_service.predict_and_explain(parsed_records)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Prediction pipeline error: {exc}") from exc

    meta = model_info["metadata"]
    ds_meta = meta.get("dataset", {})
    is_demo_batch = bool(row["is_demo"]) or bool(ds_meta.get("is_demo", False))
    disclaimer_parts = []
    if row["is_demo"]:
        disclaimer_parts.append("DEMO INPUT: Synthetic demonstration cohort uploaded for testing.")
    if ds_meta.get("disclaimer"):
        disclaimer_parts.append(ds_meta["disclaimer"])
    disclaimer = " ".join(disclaimer_parts) if disclaimer_parts else "Verify institutional calibration before high-stakes use."

    batch_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    label = (payload.batch_label if payload and payload.batch_label else "").strip()
    if not label:
        stem = Path(row["filename"]).stem.replace("_", " ")
        label = f"{stem} ({len(predictions)} students)"

    high_cnt = sum(1 for p in predictions if p["predicted_risk_category"] == "High")
    mod_cnt = sum(1 for p in predictions if p["predicted_risk_category"] == "Moderate")
    low_cnt = sum(1 for p in predictions if p["predicted_risk_category"] == "Low")
    avg_score = round(float(np.mean([p["predicted_final_score"] for p in predictions])), 2)
    att_vals = [p["raw_features"].get("attendance_pct") for p in predictions if p["raw_features"].get("attendance_pct") is not None]
    avg_att = round(float(np.mean(att_vals)), 2) if att_vals else None
    imputed_cells = sum(len(p["imputed_fields"]) for p in predictions)

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO prediction_batches (
                batch_id, upload_id, label, filename, model_version,
                classifier_algorithm, regressor_algorithm, is_demo, academic_level,
                dataset_source_label, disclaimer, schema_version, student_count,
                high_risk_count, moderate_risk_count, low_risk_count,
                avg_predicted_score, avg_attendance_pct, imputed_cell_count,
                summary_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                batch_id,
                upload_id,
                label,
                row["filename"],
                model_info["active_version"],
                meta["selected_models"]["classifier"]["algorithm"],
                meta["selected_models"]["regressor"]["algorithm"],
                1 if is_demo_batch else 0,
                ds_meta.get("academic_level", "unknown"),
                ds_meta.get("dataset_label", "Unknown Dataset"),
                disclaimer,
                schema.get("schema_version", "1.0.0"),
                len(predictions),
                high_cnt,
                mod_cnt,
                low_cnt,
                avg_score,
                avg_att,
                imputed_cells,
                "{}",
                now,
            ),
        )

        for p in predictions:
            rf = p["raw_features"]
            cur = conn.execute(
                """
                INSERT INTO student_predictions (
                    batch_id, student_id, student_name, program, semester, section,
                    attendance_pct, internal_assessment_1, internal_assessment_2,
                    assignment_avg, quiz_avg, lab_score, previous_gpa,
                    study_hours_per_week, lms_logins_per_week, prior_backlogs,
                    raw_features_json, normalized_features_json, imputed_fields_json,
                    predicted_final_score, predicted_risk_category,
                    prob_low, prob_moderate, prob_high, elevated_risk_prob,
                    top_risk_driver, top_protective_driver, shap_explanation_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    batch_id,
                    p["student_id"],
                    p["student_name"],
                    p.get("program"),
                    p.get("semester"),
                    p.get("section"),
                    rf.get("attendance_pct"),
                    rf.get("internal_assessment_1"),
                    rf.get("internal_assessment_2"),
                    rf.get("assignment_avg"),
                    rf.get("quiz_avg"),
                    rf.get("lab_score"),
                    rf.get("previous_gpa"),
                    rf.get("study_hours_per_week"),
                    rf.get("lms_logins_per_week"),
                    rf.get("prior_backlogs"),
                    json.dumps(rf),
                    json.dumps(p["normalized_features"]),
                    json.dumps(p["imputed_fields"]),
                    p["predicted_final_score"],
                    p["predicted_risk_category"],
                    p["prob_low"],
                    p["prob_moderate"],
                    p["prob_high"],
                    p["elevated_risk_prob"],
                    p["top_risk_driver"],
                    p["top_protective_driver"],
                    json.dumps(p["shap_explanation"]),
                    now,
                ),
            )
            p["record_id"] = int(cur.lastrowid)

        summary = _compute_batch_summary(
            predictions,
            feature_names=meta["feature_names"],
            display_map=meta.get("feature_display_map", {}),
        )
        conn.execute(
            "UPDATE prediction_batches SET summary_json = ? WHERE batch_id = ?",
            (json.dumps(summary), batch_id),
        )
        conn.execute("UPDATE uploads SET status = 'processed' WHERE upload_id = ?", (upload_id,))

    return {
        "batch_id": batch_id,
        "label": label,
        "student_count": len(predictions),
        "risk_counts": {"Low": low_cnt, "Moderate": mod_cnt, "High": high_cnt},
        "avg_predicted_score": avg_score,
        "is_demo": is_demo_batch,
        "model_version": model_info["active_version"],
    }

