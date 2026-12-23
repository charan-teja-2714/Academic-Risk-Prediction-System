"""Batch listing, cohort analytics, searchable/sortable student table, and downloadable reports."""

from __future__ import annotations

import json
import re
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from app.database import get_conn
from app.services.model_service import model_service
from app.services.report_service import build_csv_report, build_excel_report

router = APIRouter(prefix="/api/batches", tags=["batches"])

SORT_COLUMN_ALLOWLIST = {
    "student_id": "student_id",
    "student_name": "student_name",
    "predicted_final_score": "predicted_final_score",
    "prob_high": "prob_high",
    "elevated_risk_prob": "elevated_risk_prob",
    "attendance_pct": "attendance_pct",
    "internal_assessment_1": "internal_assessment_1",
    "internal_assessment_2": "internal_assessment_2",
    "previous_gpa": "previous_gpa",
    "prior_backlogs": "prior_backlogs",
    "predicted_risk_category": (
        "CASE predicted_risk_category WHEN 'High' THEN 3 WHEN 'Moderate' THEN 2 ELSE 1 END"
    ),
}


@router.get("")
def list_batches():
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT batch_id, upload_id, label, filename, model_version,
                   classifier_algorithm, regressor_algorithm, is_demo,
                   academic_level, dataset_source_label, disclaimer,
                   student_count, high_risk_count, moderate_risk_count, low_risk_count,
                   avg_predicted_score, avg_attendance_pct, imputed_cell_count, created_at
            FROM prediction_batches
            ORDER BY created_at DESC
            """
        ).fetchall()
    return [
        {
            **dict(r),
            "is_demo": bool(r["is_demo"]),
            "risk_counts": {
                "Low": r["low_risk_count"],
                "Moderate": r["moderate_risk_count"],
                "High": r["high_risk_count"],
            },
        }
        for r in rows
    ]


@router.get("/{batch_id}")
def get_batch_summary(batch_id: str):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM prediction_batches WHERE batch_id = ?", (batch_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Prediction batch not found.")
    summary = json.loads(row["summary_json"] or "{}")
    return {
        "batch_id": row["batch_id"],
        "upload_id": row["upload_id"],
        "label": row["label"],
        "filename": row["filename"],
        "model_version": row["model_version"],
        "classifier_algorithm": row["classifier_algorithm"],
        "regressor_algorithm": row["regressor_algorithm"],
        "is_demo": bool(row["is_demo"]),
        "academic_level": row["academic_level"],
        "dataset_source_label": row["dataset_source_label"],
        "disclaimer": row["disclaimer"],
        "schema_version": row["schema_version"],
        "student_count": row["student_count"],
        "risk_counts": {
            "Low": row["low_risk_count"],
            "Moderate": row["moderate_risk_count"],
            "High": row["high_risk_count"],
        },
        "avg_predicted_score": row["avg_predicted_score"],
        "avg_attendance_pct": row["avg_attendance_pct"],
        "imputed_cell_count": row["imputed_cell_count"],
        "score_histogram": summary.get("score_histogram", []),
        "program_breakdown": summary.get("program_breakdown", []),
        "scatter_points": summary.get("scatter_points", []),
        "mean_abs_shap_global": summary.get("mean_abs_shap_global", []),
        "created_at": row["created_at"],
    }


@router.delete("/{batch_id}")
def delete_batch(batch_id: str):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM prediction_batches WHERE batch_id = ?", (batch_id,))
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="Prediction batch not found.")
    return {"deleted": True, "batch_id": batch_id}


@router.get("/{batch_id}/students")
def list_batch_students(
    batch_id: str,
    search: str = Query(default=""),
    risk: Literal["All", "Low", "Moderate", "High"] = Query(default="All"),
    program: str = Query(default="All"),
    section: str = Query(default="All"),
    sort_by: str = Query(default="prob_high"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
):
    sort_expr = SORT_COLUMN_ALLOWLIST.get(sort_by, "prob_high")
    direction_sql = "ASC" if sort_dir == "asc" else "DESC"

    with get_conn() as conn:
        exists = conn.execute("SELECT 1 FROM prediction_batches WHERE batch_id = ?", (batch_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Prediction batch not found.")

        where_clauses = ["batch_id = ?"]
        params: list = [batch_id]

        if search.strip():
            like = f"%{search.strip()}%"
            where_clauses.append("(student_id LIKE ? OR student_name LIKE ? OR COALESCE(program, '') LIKE ?)")
            params.extend([like, like, like])

        if risk != "All":
            where_clauses.append("predicted_risk_category = ?")
            params.append(risk)

        if program != "All" and program.strip():
            where_clauses.append("program = ?")
            params.append(program.strip())

        if section != "All" and section.strip():
            where_clauses.append("section = ?")
            params.append(section.strip())

        where_sql = " AND ".join(where_clauses)
        total = conn.execute(f"SELECT COUNT(*) FROM student_predictions WHERE {where_sql}", params).fetchone()[0]

        offset = (page - 1) * page_size
        rows = conn.execute(
            f"""
            SELECT record_id, batch_id, student_id, student_name, program, semester, section,
                   attendance_pct, internal_assessment_1, internal_assessment_2,
                   assignment_avg, quiz_avg, lab_score, previous_gpa, prior_backlogs,
                   predicted_final_score, predicted_risk_category,
                   prob_low, prob_moderate, prob_high, elevated_risk_prob,
                   top_risk_driver, top_protective_driver, imputed_fields_json
            FROM student_predictions
            WHERE {where_sql}
            ORDER BY {sort_expr} {direction_sql}, student_id ASC
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, offset],
        ).fetchall()

        prog_rows = conn.execute(
            "SELECT DISTINCT program FROM student_predictions WHERE batch_id = ? AND program IS NOT NULL ORDER BY program",
            (batch_id,),
        ).fetchall()
        sec_rows = conn.execute(
            "SELECT DISTINCT section FROM student_predictions WHERE batch_id = ? AND section IS NOT NULL ORDER BY section",
            (batch_id,),
        ).fetchall()

    items = []
    for r in rows:
        imputed = json.loads(r["imputed_fields_json"] or "[]")
        d = dict(r)
        d.pop("imputed_fields_json", None)
        d["has_imputed_values"] = len(imputed) > 0
        items.append(d)

    return {
        "batch_id": batch_id,
        "total": total,
        "page": page,
        "page_size": page_size,
        "available_programs": [r["program"] for r in prog_rows],
        "available_sections": [r["section"] for r in sec_rows],
        "items": items,
    }


@router.get("/{batch_id}/report")
def download_batch_report(
    batch_id: str,
    format: Literal["xlsx", "csv"] = Query(default="xlsx"),
):
    with get_conn() as conn:
        batch_row = conn.execute("SELECT * FROM prediction_batches WHERE batch_id = ?", (batch_id,)).fetchone()
        if not batch_row:
            raise HTTPException(status_code=404, detail="Prediction batch not found.")
        student_rows = conn.execute(
            """
            SELECT * FROM student_predictions
            WHERE batch_id = ?
            ORDER BY prob_high DESC, student_id ASC
            """,
            (batch_id,),
        ).fetchall()

    batch = dict(batch_row)
    students = [dict(r) for r in student_rows]
    try:
        feature_display_map = model_service.get_model_info()["metadata"].get("feature_display_map", {})
    except Exception:
        feature_display_map = {}

    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", batch["label"])[:48].strip("_") or "academic_risk"
    if format == "csv":
        content = build_csv_report(batch, students, feature_display_map)
        return Response(
            content=content,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{slug}_report.csv"'},
        )

    content = build_excel_report(batch, students, feature_display_map)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{slug}_report.xlsx"'},
    )

