"""FastAPI routes for OULAD Individual Prediction, Bulk Excel Workflow, History, and Exports.

Security & privacy:
- Never logs complete student records.
- Never saves uploaded files permanently to disk (all parsing runs in memory bytes).
- Never sends uploaded records to Groq, OpenRouter, or any external API.
- Never exposes Python stack traces to clients.
"""

from __future__ import annotations

import json
import logging
import uuid
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.database import get_conn
from app.services.oulad_excel_service import (
    MAX_UPLOAD_BYTES,
    generate_prediction_export_workbook,
    generate_template_workbook,
    generate_validation_report_workbook,
    sanitize_filename,
    validate_bulk_upload,
)
from app.services.oulad_prediction_service import (
    OuladModelLoadError,
    UNCALIBRATED_WARNING,
    oulad_prediction_service,
)
from app.services.oulad_schema import (
    CHECKPOINT_DAYS,
    CORE_SPEC_BY_FEATURE,
    EXAMPLE_REF_PREFIX,
    GRANULAR_VLE_ACTIVITY_COLUMNS,
)

logger = logging.getLogger(__name__)
oulad_core_router = APIRouter()
router = APIRouter(prefix="/api/oulad", tags=["oulad-research"])
legacy_router = APIRouter(prefix="/api", tags=["oulad-legacy-aliases"], deprecated=True)

# Small bounded in-memory cache strictly for downloadable validation error reports (no disk persistence).
_VALIDATION_CACHE_MAX = 40
_validation_cache: OrderedDict[str, dict[str, Any]] = OrderedDict()


def _store_validation_cache(validation_id: str, payload: dict[str, Any]) -> None:
    _validation_cache[validation_id] = payload
    _validation_cache.move_to_end(validation_id)
    while len(_validation_cache) > _VALIDATION_CACHE_MAX:
        _validation_cache.popitem(last=False)


class IndividualPredictionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    student_reference: str = Field(..., min_length=1, max_length=80)
    checkpoint_day: Literal[28, 60, 90, 120]
    features: dict[str, Any] = Field(default_factory=dict)

    @field_validator("student_reference")
    @classmethod
    def _clean_ref(cls, val: str) -> str:
        cleaned = val.strip()
        if not cleaned:
            raise ValueError("Student reference must not be blank.")
        if cleaned.upper().startswith(EXAMPLE_REF_PREFIX):
            raise ValueError("Replace the EXAMPLE- placeholder with an actual student reference.")
        return cleaned


def _validate_individual_features(
    raw_features: dict[str, Any],
    checkpoint_day: int,
) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    errors: list[str] = []

    allowed_granular = set(GRANULAR_VLE_ACTIVITY_COLUMNS)
    for key in raw_features:
        if key not in CORE_SPEC_BY_FEATURE and key not in allowed_granular:
            errors.append(f"Unsupported feature field: '{key}'")

    for feat, spec in CORE_SPEC_BY_FEATURE.items():
        val = raw_features.get(feat)
        if val is None or (isinstance(val, str) and val.strip() == ""):
            if spec.required:
                errors.append(f"{spec.excel_header} is required.")
            clean[feat] = None
            continue

        if spec.kind == "categorical":
            allowed = spec.allowed_values or ()
            by_low = {a.lower(): a for a in allowed}
            txt = str(val).strip()
            if txt.lower() not in by_low:
                errors.append(f"{spec.excel_header}: invalid category {txt!r}. Allowed: {', '.join(allowed)}")
                clean[feat] = None
            else:
                clean[feat] = by_low[txt.lower()]
        else:
            if isinstance(val, bool):
                errors.append(f"{spec.excel_header}: must be numeric, not boolean.")
                clean[feat] = None
                continue
            try:
                num = float(val)
            except (TypeError, ValueError):
                errors.append(f"{spec.excel_header}: must be numeric.")
                clean[feat] = None
                continue
            if num != num or num in (float("inf"), float("-inf")):
                errors.append(f"{spec.excel_header}: must be a finite number.")
                clean[feat] = None
                continue
            if spec.kind == "integer" and abs(num - round(num)) > 1e-9:
                errors.append(f"{spec.excel_header}: must be a whole integer.")
                clean[feat] = None
                continue
            num_typed: int | float = int(round(num)) if spec.kind == "integer" else num
            if spec.min_value is not None and num_typed < spec.min_value:
                errors.append(f"{spec.excel_header}: value {num_typed} below minimum {spec.min_value:g}.")
            if spec.max_value is not None and num_typed > spec.max_value:
                errors.append(f"{spec.excel_header}: value {num_typed} exceeds maximum {spec.max_value:g}.")
            if spec.cutoff_bounded and num_typed > checkpoint_day:
                errors.append(f"{spec.excel_header}: day {num_typed} exceeds checkpoint Day {checkpoint_day}.")
            clean[feat] = num_typed

    for gcol in GRANULAR_VLE_ACTIVITY_COLUMNS:
        if gcol in raw_features:
            gval = raw_features[gcol]
            if gval is None or (isinstance(gval, str) and gval.strip() == ""):
                clean[gcol] = None
            else:
                try:
                    num = float(gval)
                    if num < 0 or abs(num - round(num)) > 1e-9:
                        errors.append(f"{gcol}: must be a non-negative integer.")
                    else:
                        clean[gcol] = int(round(num))
                except (TypeError, ValueError):
                    errors.append(f"{gcol}: must be numeric.")

    # Cross-field logical checks
    sub_c = clean.get("assess_submitted_count")
    scored_c = clean.get("assess_scored_count")
    due_c = clean.get("assess_due_count_by_cutoff")
    due_sub_c = clean.get("assess_due_submitted_count")
    min_sc = clean.get("assess_min_score")
    max_sc = clean.get("assess_max_score")
    vle_first = clean.get("vle_first_click_day")
    vle_last = clean.get("vle_last_click_day")
    if sub_c is not None and scored_c is not None and scored_c > sub_c:
        errors.append("Assessments Scored cannot exceed Assessments Submitted.")
    if due_c is not None and due_sub_c is not None and due_sub_c > due_c:
        errors.append("Due Assessments Submitted cannot exceed Assessments Due by Checkpoint.")
    if min_sc is not None and max_sc is not None and min_sc > max_sc:
        errors.append("Minimum Assessment Score cannot exceed Maximum Assessment Score.")
    if vle_first is not None and vle_last is not None and vle_first > vle_last:
        errors.append("VLE First Activity Day cannot be after VLE Last Activity Day.")

    if errors:
        raise HTTPException(status_code=422, detail={"message": "Input validation failed.", "errors": errors})
    return clean


def _persist_batch(
    *,
    batch_id: str,
    batch_type: Literal["individual", "bulk"],
    filename: str | None,
    checkpoint_day: int,
    total_rows: int,
    valid_rows_count: int,
    invalid_rows_count: int,
    predictions: list[dict[str, Any]],
    warnings: list[str],
    errors: list[dict[str, Any]],
    original_inputs_by_ref: dict[str, dict[str, Any]],
    upload_timestamp: str,
    created_at: str,
) -> dict[str, Any]:
    at_risk_count = sum(1 for p in predictions if p["risk_status"] == "At Risk")
    not_at_risk_count = sum(1 for p in predictions if p["risk_status"] == "Not At Risk")
    outcome_dist = {"Distinction": 0, "Pass": 0, "Fail": 0, "Withdrawn": 0}
    for p in predictions:
        lbl = p["predicted_outcome"]
        outcome_dist[lbl] = outcome_dist.get(lbl, 0) + 1

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO oulad_batches (
                batch_id, batch_type, filename, checkpoint_day,
                total_rows, valid_rows_count, invalid_rows_count,
                at_risk_count, not_at_risk_count, outcome_distribution_json,
                warnings_json, errors_json, upload_timestamp, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                batch_id,
                batch_type,
                filename,
                checkpoint_day,
                total_rows,
                valid_rows_count,
                invalid_rows_count,
                at_risk_count,
                not_at_risk_count,
                json.dumps(outcome_dist),
                json.dumps(warnings),
                json.dumps(errors),
                upload_timestamp,
                created_at,
            ),
        )
        conn.executemany(
            """
            INSERT INTO oulad_results (
                batch_id, excel_row, student_reference, checkpoint_day,
                risk_status, risk_score, predicted_outcome, class_scores_json,
                data_completeness, imputed_features_count, warnings_json,
                original_inputs_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    batch_id,
                    p.get("excel_row"),
                    p["student_reference"],
                    p["checkpoint_day"],
                    p["risk_status"],
                    p["risk_score"],
                    p["predicted_outcome"],
                    json.dumps(p["class_scores"]),
                    p["data_completeness"],
                    p["imputed_features_count"],
                    json.dumps(p["warnings"]),
                    json.dumps(original_inputs_by_ref.get(p["student_reference"], {})),
                    created_at,
                )
                for p in predictions
            ],
        )

    return {
        "batch_id": batch_id,
        "batch_type": batch_type,
        "filename": filename,
        "checkpoint_day": checkpoint_day,
        "total_rows": total_rows,
        "valid_rows_count": valid_rows_count,
        "invalid_rows_count": invalid_rows_count,
        "at_risk_count": at_risk_count,
        "not_at_risk_count": not_at_risk_count,
        "outcome_distribution": outcome_dist,
        "upload_timestamp": upload_timestamp,
        "created_at": created_at,
    }


@oulad_core_router.get("/bulk/template")
def download_bulk_template():
    """Generate and return the official faculty Excel template (.xlsx)."""
    data = generate_template_workbook()
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="Student_Prediction_Template.xlsx"',
            "X-Content-Type-Options": "nosniff",
        },
    )


async def _read_upload_bytes_safely(upload: UploadFile) -> tuple[bytes, str]:
    safe_name = sanitize_filename(upload.filename)
    content = await upload.read(MAX_UPLOAD_BYTES + 1)
    await upload.close()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Uploaded file exceeds maximum allowed size of {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
        )
    return content, safe_name


@oulad_core_router.post("/bulk/validate")
async def validate_bulk_file(
    file: UploadFile = File(...),
    checkpoint: int = Form(60),
):
    """Validate an uploaded .xlsx or .csv file before prediction (zero permanent file storage)."""
    if checkpoint not in CHECKPOINT_DAYS:
        raise HTTPException(status_code=422, detail=f"Invalid checkpoint day {checkpoint}. Choose one of {CHECKPOINT_DAYS}.")
    file_bytes, safe_name = await _read_upload_bytes_safely(file)
    try:
        summary = validate_bulk_upload(file_bytes, safe_name, checkpoint_day=checkpoint)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    validation_id = f"VAL-{uuid.uuid4().hex[:10].upper()}"
    _store_validation_cache(validation_id, summary)

    logger.info(
        "Validated bulk upload (%s): total=%d valid=%d invalid=%d checkpoint=%d",
        safe_name,
        summary["total_rows"],
        summary["valid_rows_count"],
        summary["invalid_rows_count"],
        checkpoint,
    )
    return {
        "validation_id": validation_id,
        "filename": summary["filename"],
        "file_size_bytes": len(file_bytes),
        "sheet_name": summary["sheet_name"],
        "checkpoint_day": summary["checkpoint_day"],
        "total_rows": summary["total_rows"],
        "valid_rows_count": summary["valid_rows_count"],
        "invalid_rows_count": summary["invalid_rows_count"],
        "missing_required_columns": summary["missing_required_columns"],
        "unexpected_columns": summary["unexpected_columns"],
        "mapped_columns": summary["mapped_columns"],
        "warnings": summary["warnings"],
        "errors": summary["errors"],
    }


@oulad_core_router.get("/bulk/validation-report/{validation_id}")
def download_validation_report(validation_id: str):
    """Download an Excel validation error report for a recently validated upload."""
    summary = _validation_cache.get(validation_id)
    if not summary:
        raise HTTPException(status_code=404, detail="Validation report expired or not found. Please re-validate the file.")
    content = generate_validation_report_workbook(summary)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="Validation_Report_{sanitize_filename(validation_id)}.xlsx"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@oulad_core_router.post("/predict")
def predict_individual(req: IndividualPredictionRequest):
    """Generate binary risk + multiclass outcome prediction for a single student record."""
    clean_features = _validate_individual_features(req.features, checkpoint_day=req.checkpoint_day)
    try:
        preds = oulad_prediction_service.predict_records(
            [{"student_reference": req.student_reference, "core_values": clean_features}],
            checkpoint_day=req.checkpoint_day,
        )
    except OuladModelLoadError as exc:
        logger.error("Model unavailable during individual prediction: %s", exc)
        raise HTTPException(status_code=503, detail="Saved OULAD prediction models are currently unavailable.") from exc

    pred = preds[0]
    now_iso = datetime.now(timezone.utc).isoformat()
    batch_id = f"IND-{uuid.uuid4().hex[:10].upper()}"
    display_inputs = {
        CORE_SPEC_BY_FEATURE[k].excel_header: v
        for k, v in clean_features.items()
        if k in CORE_SPEC_BY_FEATURE and v is not None
    }
    _persist_batch(
        batch_id=batch_id,
        batch_type="individual",
        filename=None,
        checkpoint_day=req.checkpoint_day,
        total_rows=1,
        valid_rows_count=1,
        invalid_rows_count=0,
        predictions=[pred],
        warnings=pred["warnings"],
        errors=[],
        original_inputs_by_ref={req.student_reference: display_inputs},
        upload_timestamp=now_iso,
        created_at=now_iso,
    )
    logger.info(
        "Generated individual prediction batch=%s checkpoint=%d risk=%s outcome=%s",
        batch_id,
        req.checkpoint_day,
        pred["risk_status"],
        pred["predicted_outcome"],
    )
    return {
        "batch_id": batch_id,
        "created_at": now_iso,
        **pred,
    }


@oulad_core_router.post("/predict/bulk")
async def predict_bulk(
    file: UploadFile = File(...),
    checkpoint: int = Form(60),
):
    """Validate uploaded .xlsx/.csv and run shared OULAD inference on all valid rows in original order."""
    if checkpoint not in CHECKPOINT_DAYS:
        raise HTTPException(status_code=422, detail=f"Invalid checkpoint day {checkpoint}. Choose one of {CHECKPOINT_DAYS}.")

    upload_ts = datetime.now(timezone.utc).isoformat()
    file_bytes, safe_name = await _read_upload_bytes_safely(file)
    try:
        summary = validate_bulk_upload(file_bytes, safe_name, checkpoint_day=checkpoint)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    valid_records = summary["valid_records"]
    if not valid_records:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "No valid records found to predict. Review validation errors and re-upload.",
                "total_rows": summary["total_rows"],
                "invalid_rows_count": summary["invalid_rows_count"],
                "errors": summary["errors"][:50],
            },
        )

    try:
        # Process in safe chunks of 500 records through the exact same shared prediction service.
        predictions: list[dict[str, Any]] = []
        chunk_size = 500
        for start in range(0, len(valid_records), chunk_size):
            chunk = valid_records[start : start + chunk_size]
            predictions.extend(
                oulad_prediction_service.predict_records(chunk, checkpoint_day=checkpoint)
            )
    except OuladModelLoadError as exc:
        logger.error("Model unavailable during bulk prediction: %s", exc)
        raise HTTPException(status_code=503, detail="Saved OULAD prediction models are currently unavailable.") from exc

    # Preserve exact original Excel row order
    predictions.sort(key=lambda x: (x.get("excel_row") or 0, x.get("student_reference", "")))
    original_inputs_by_ref = {r["student_reference"]: r["original_inputs"] for r in valid_records}

    created_at = datetime.now(timezone.utc).isoformat()
    batch_id = f"BLK-{uuid.uuid4().hex[:10].upper()}"
    batch_meta = _persist_batch(
        batch_id=batch_id,
        batch_type="bulk",
        filename=safe_name,
        checkpoint_day=checkpoint,
        total_rows=summary["total_rows"],
        valid_rows_count=summary["valid_rows_count"],
        invalid_rows_count=summary["invalid_rows_count"],
        predictions=predictions,
        warnings=summary["warnings"],
        errors=summary["errors"],
        original_inputs_by_ref=original_inputs_by_ref,
        upload_timestamp=upload_ts,
        created_at=created_at,
    )
    logger.info(
        "Completed bulk prediction batch=%s file=%s total=%d predicted=%d invalid=%d checkpoint=%d",
        batch_id,
        safe_name,
        summary["total_rows"],
        len(predictions),
        summary["invalid_rows_count"],
        checkpoint,
    )
    return {
        **batch_meta,
        "warnings": summary["warnings"],
        "errors": summary["errors"],
        "probabilities_calibrated": False,
        "calibration_warning": UNCALIBRATED_WARNING,
        "results": predictions,
    }


@oulad_core_router.get("/bulk/{batch_id}/export")
def export_bulk_predictions(batch_id: str):
    """Download the formatted multi-sheet Excel prediction report for a completed batch."""
    with get_conn() as conn:
        b_row = conn.execute("SELECT * FROM oulad_batches WHERE batch_id = ?", (batch_id,)).fetchone()
        if not b_row:
            raise HTTPException(status_code=404, detail="Prediction batch not found.")
        res_rows = conn.execute(
            "SELECT * FROM oulad_results WHERE batch_id = ? ORDER BY COALESCE(excel_row, 0) ASC, student_reference ASC",
            (batch_id,),
        ).fetchall()

    batch_meta = {
        "batch_id": b_row["batch_id"],
        "filename": b_row["filename"] or "individual_prediction",
        "checkpoint_day": b_row["checkpoint_day"],
        "total_rows": b_row["total_rows"],
        "valid_rows_count": b_row["valid_rows_count"],
        "invalid_rows_count": b_row["invalid_rows_count"],
        "at_risk_count": b_row["at_risk_count"],
        "not_at_risk_count": b_row["not_at_risk_count"],
        "outcome_distribution": json.loads(b_row["outcome_distribution_json"]),
        "upload_timestamp": b_row["upload_timestamp"],
        "created_at": b_row["created_at"],
    }
    errors = json.loads(b_row["errors_json"])
    results = [
        {
            "excel_row": r["excel_row"],
            "student_reference": r["student_reference"],
            "checkpoint_day": r["checkpoint_day"],
            "risk_status": r["risk_status"],
            "risk_score": r["risk_score"],
            "predicted_outcome": r["predicted_outcome"],
            "class_scores": json.loads(r["class_scores_json"]),
            "data_completeness": r["data_completeness"],
            "imputed_features_count": r["imputed_features_count"],
            "original_inputs": json.loads(r["original_inputs_json"]),
        }
        for r in res_rows
    ]
    workbook_bytes = generate_prediction_export_workbook(batch_meta, results, errors)
    export_name = sanitize_filename(f"Student_Predictions_{batch_id}.xlsx")
    return Response(
        content=workbook_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="{export_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@oulad_core_router.get("/history")
def get_prediction_history():
    """Return real dashboard aggregate statistics and recent individual/bulk history from SQLite."""
    with get_conn() as conn:
        totals = conn.execute(
            """
            SELECT
                COALESCE(SUM(valid_rows_count), 0) AS total_evaluated,
                COALESCE(SUM(at_risk_count), 0) AS at_risk_total,
                COALESCE(SUM(not_at_risk_count), 0) AS not_at_risk_total,
                COALESCE(SUM(CASE WHEN batch_type = 'bulk' THEN 1 ELSE 0 END), 0) AS total_bulk_uploads
            FROM oulad_batches
            """
        ).fetchone()
        batches = conn.execute(
            """
            SELECT * FROM oulad_batches
            ORDER BY created_at DESC
            LIMIT 100
            """
        ).fetchall()
        recent_students = conn.execute(
            """
            SELECT student_reference, batch_id, checkpoint_day, risk_status, risk_score, predicted_outcome, created_at
            FROM oulad_results
            ORDER BY created_at DESC, id DESC
            LIMIT 15
            """
        ).fetchall()

    outcome_totals = {"Distinction": 0, "Pass": 0, "Fail": 0, "Withdrawn": 0}
    for b in batches:
        dist = json.loads(b["outcome_distribution_json"])
        for k in outcome_totals:
            outcome_totals[k] += int(dist.get(k, 0))

    return {
        "summary": {
            "total_students_evaluated": int(totals["total_evaluated"]),
            "at_risk_predictions": int(totals["at_risk_total"]),
            "not_at_risk_predictions": int(totals["not_at_risk_total"]),
            "total_bulk_uploads": int(totals["total_bulk_uploads"]),
            "outcome_distribution": outcome_totals,
        },
        "batches": [
            {
                "batch_id": b["batch_id"],
                "batch_type": b["batch_type"],
                "filename": b["filename"],
                "checkpoint_day": b["checkpoint_day"],
                "total_rows": b["total_rows"],
                "valid_rows_count": b["valid_rows_count"],
                "invalid_rows_count": b["invalid_rows_count"],
                "at_risk_count": b["at_risk_count"],
                "not_at_risk_count": b["not_at_risk_count"],
                "outcome_distribution": json.loads(b["outcome_distribution_json"]),
                "created_at": b["created_at"],
            }
            for b in batches
        ],
        "recent_activity": [
            {
                "student_reference": r["student_reference"],
                "batch_id": r["batch_id"],
                "checkpoint_day": r["checkpoint_day"],
                "risk_status": r["risk_status"],
                "risk_score": r["risk_score"],
                "predicted_outcome": r["predicted_outcome"],
                "created_at": r["created_at"],
            }
            for r in recent_students
        ],
    }


@oulad_core_router.get("/history/{batch_id}")
def get_history_batch_detail(batch_id: str):
    """Retrieve a previously executed individual or bulk batch with its saved predictions."""
    with get_conn() as conn:
        b = conn.execute("SELECT * FROM oulad_batches WHERE batch_id = ?", (batch_id,)).fetchone()
        if not b:
            raise HTTPException(status_code=404, detail="Prediction batch not found.")
        rows = conn.execute(
            "SELECT * FROM oulad_results WHERE batch_id = ? ORDER BY COALESCE(excel_row, 0) ASC, student_reference ASC",
            (batch_id,),
        ).fetchall()

    return {
        "batch_id": b["batch_id"],
        "batch_type": b["batch_type"],
        "filename": b["filename"],
        "checkpoint_day": b["checkpoint_day"],
        "total_rows": b["total_rows"],
        "valid_rows_count": b["valid_rows_count"],
        "invalid_rows_count": b["invalid_rows_count"],
        "at_risk_count": b["at_risk_count"],
        "not_at_risk_count": b["not_at_risk_count"],
        "outcome_distribution": json.loads(b["outcome_distribution_json"]),
        "warnings": json.loads(b["warnings_json"]),
        "errors": json.loads(b["errors_json"]),
        "upload_timestamp": b["upload_timestamp"],
        "created_at": b["created_at"],
        "probabilities_calibrated": False,
        "calibration_warning": UNCALIBRATED_WARNING,
        "results": [
            {
                "excel_row": r["excel_row"],
                "student_reference": r["student_reference"],
                "checkpoint_day": r["checkpoint_day"],
                "risk_status": r["risk_status"],
                "risk_score": r["risk_score"],
                "predicted_outcome": r["predicted_outcome"],
                "class_scores": json.loads(r["class_scores_json"]),
                "data_completeness": r["data_completeness"],
                "imputed_features_count": r["imputed_features_count"],
                "warnings": json.loads(r["warnings_json"]),
            }
            for r in rows
        ],
    }


@oulad_core_router.delete("/history/{batch_id}")
def delete_history_batch(batch_id: str):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM oulad_batches WHERE batch_id = ?", (batch_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Prediction batch not found.")
    return {"deleted": True, "batch_id": batch_id}


@router.get("/health")
def oulad_health():
    """OULAD research domain health status."""
    if not oulad_prediction_service.is_loaded:
        try:
            oulad_prediction_service.ensure_loaded()
        except OuladModelLoadError:
            pass
    return {
        "domain": "oulad_research",
        "enabled": True,
        **oulad_prediction_service.get_health_status(),
    }


@router.get("/model-info")
@legacy_router.get("/model-info")
def oulad_model_info():
    """OULAD research model metadata and verified feature schema."""
    try:
        return oulad_prediction_service.get_model_info()
    except OuladModelLoadError as exc:
        raise HTTPException(status_code=503, detail=f"OULAD model artifacts unavailable: {exc}") from exc


router.include_router(oulad_core_router)
legacy_router.include_router(oulad_core_router)

