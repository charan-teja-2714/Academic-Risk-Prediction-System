"""Downloadable multi-sheet Excel (.xlsx) and CSV prediction report generator."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


RISK_FILLS = {
    "High": PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid"),
    "Moderate": PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid"),
    "Low": PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid"),
}
RISK_FONTS = {
    "High": Font(color="991B1B", bold=True),
    "Moderate": Font(color="92400E", bold=True),
    "Low": Font(color="166534", bold=True),
}
HEADER_FILL = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True)


def _auto_fit(ws) -> None:
    for col_idx in range(1, ws.max_column + 1):
        max_len = 12
        for row_idx in range(1, min(ws.max_row + 1, 200)):
            val = ws.cell(row=row_idx, column=col_idx).value
            if val is not None:
                max_len = max(max_len, min(len(str(val)) + 3, 46))
        ws.column_dimensions[get_column_letter(col_idx)].width = max_len


def build_excel_report(batch: dict[str, Any], students: list[dict[str, Any]], feature_display_map: dict[str, str]) -> bytes:
    """Build a professionally formatted multi-sheet .xlsx prediction report."""
    wb = openpyxl.Workbook()

    # Sheet 1: Summary & Provenance
    ws_sum = wb.active
    ws_sum.title = "Summary"
    ws_sum.append(["Academic Risk Prediction Report", ""])
    ws_sum["A1"].font = Font(size=15, bold=True, color="0F172A")

    summary_rows = [
        ("Batch Label", batch["label"]),
        ("Source File", batch["filename"]),
        ("Generated At (UTC)", batch["created_at"]),
        ("Model Version", batch["model_version"]),
        ("Classifier Algorithm", batch["classifier_algorithm"]),
        ("Regressor Algorithm", batch["regressor_algorithm"]),
        ("Training Dataset", batch["dataset_source_label"]),
        ("Academic Level", batch["academic_level"]),
        ("Demo / Synthetic Model?", "YES — DEMO / SYNTHETIC DATA" if batch["is_demo"] else "No"),
        ("Disclaimer", batch["disclaimer"]),
        ("", ""),
        ("Cohort Metrics", ""),
        ("Total Students", batch["student_count"]),
        ("High Risk Count", batch["high_risk_count"]),
        ("Moderate Risk Count", batch["moderate_risk_count"]),
        ("Low Risk Count", batch["low_risk_count"]),
        ("Average Predicted Score", round(batch["avg_predicted_score"], 2)),
        ("Average Attendance (%)", round(batch["avg_attendance_pct"], 2) if batch.get("avg_attendance_pct") is not None else "N/A"),
        ("Imputed Feature Cells", batch.get("imputed_cell_count", 0)),
    ]
    for r_idx, (k, v) in enumerate(summary_rows, start=3):
        ws_sum.cell(row=r_idx, column=1, value=k).font = Font(bold=True, color="334155")
        cell_v = ws_sum.cell(row=r_idx, column=2, value=v)
        cell_v.alignment = Alignment(wrap_text=True)
        if k == "Disclaimer" and batch["is_demo"]:
            cell_v.fill = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")
            cell_v.font = Font(color="92400E", bold=True)
    _auto_fit(ws_sum)
    ws_sum.column_dimensions["B"].width = 68

    # Sheet 2: Student Predictions
    ws_pred = wb.create_sheet("Student Predictions")
    headers = [
        "Student ID",
        "Student Name",
        "Program",
        "Semester",
        "Section",
        "Predicted Final Score",
        "Risk Category",
        "P(Low)",
        "P(Moderate)",
        "P(High)",
        "P(Moderate+High)",
        "Attendance (%)",
        "IA 1",
        "IA 2",
        "Assignments",
        "Quizzes",
        "Lab",
        "Previous GPA",
        "Prior Backlogs",
        "Top Risk Driver (SHAP High-Risk)",
        "Top Protective Driver (SHAP High-Risk)",
        "Imputed Fields",
    ]
    ws_pred.append(headers)
    for col_idx in range(1, len(headers) + 1):
        c = ws_pred.cell(row=1, column=col_idx)
        c.fill = HEADER_FILL
        c.font = HEADER_FONT
        c.alignment = Alignment(horizontal="center")

    for row_idx, s in enumerate(students, start=2):
        imputed = json.loads(s["imputed_fields_json"]) if isinstance(s.get("imputed_fields_json"), str) else []
        ws_pred.append(
            [
                s["student_id"],
                s["student_name"],
                s.get("program") or "",
                s.get("semester") or "",
                s.get("section") or "",
                round(float(s["predicted_final_score"]), 2),
                s["predicted_risk_category"],
                round(float(s["prob_low"]), 4),
                round(float(s["prob_moderate"]), 4),
                round(float(s["prob_high"]), 4),
                round(float(s["elevated_risk_prob"]), 4),
                s.get("attendance_pct"),
                s.get("internal_assessment_1"),
                s.get("internal_assessment_2"),
                s.get("assignment_avg"),
                s.get("quiz_avg"),
                s.get("lab_score"),
                s.get("previous_gpa"),
                s.get("prior_backlogs"),
                s.get("top_risk_driver") or "",
                s.get("top_protective_driver") or "",
                ", ".join(feature_display_map.get(f, f) for f in imputed),
            ]
        )
        risk_cell = ws_pred.cell(row=row_idx, column=7)
        cat = s["predicted_risk_category"]
        if cat in RISK_FILLS:
            risk_cell.fill = RISK_FILLS[cat]
            risk_cell.font = RISK_FONTS[cat]
    ws_pred.freeze_panes = "C2"
    ws_pred.auto_filter.ref = ws_pred.dimensions
    _auto_fit(ws_pred)

    # Sheet 3: Per-Student SHAP Contributions (High-Risk Class & Score Regressor)
    ws_shap = wb.create_sheet("SHAP Explanations")
    shap_headers = [
        "Student ID",
        "Student Name",
        "Risk Category",
        "Feature",
        "SHAP High-Risk Contribution",
        "SHAP Unit (Classifier)",
        "SHAP Score Contribution (pts)",
    ]
    ws_shap.append(shap_headers)
    for col_idx in range(1, len(shap_headers) + 1):
        c = ws_shap.cell(row=1, column=col_idx)
        c.fill = HEADER_FILL
        c.font = HEADER_FONT

    for s in students:
        shap_obj = json.loads(s["shap_explanation_json"]) if isinstance(s.get("shap_explanation_json"), str) else s["shap_explanation_json"]
        high_map = shap_obj["classifier_shap_values"]["High"]
        reg_map = shap_obj["regressor_shap_values"]
        unit = shap_obj.get("classifier_output_unit", "log-odds")
        ranked = sorted(high_map.items(), key=lambda kv: abs(kv[1]), reverse=True)[:5]
        for fname, val in ranked:
            ws_shap.append(
                [
                    s["student_id"],
                    s["student_name"],
                    s["predicted_risk_category"],
                    feature_display_map.get(fname, fname),
                    round(float(val), 4),
                    unit,
                    round(float(reg_map.get(fname, 0.0)), 4),
                ]
            )
    ws_shap.freeze_panes = "A2"
    _auto_fit(ws_shap)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_csv_report(batch: dict[str, Any], students: list[dict[str, Any]], feature_display_map: dict[str, str]) -> bytes:
    """Build a flat UTF-8 CSV export with explicit demo/model metadata header comments."""
    buf = io.StringIO()
    if batch["is_demo"]:
        buf.write(f"# DEMO/SYNTHETIC MODEL WARNING: {batch['disclaimer']}\n")
    buf.write(
        f"# Model Version: {batch['model_version']} | Classifier: {batch['classifier_algorithm']} | "
        f"Regressor: {batch['regressor_algorithm']} | Dataset: {batch['dataset_source_label']}\n"
    )
    writer = csv.writer(buf)
    writer.writerow(
        [
            "student_id",
            "student_name",
            "program",
            "semester",
            "section",
            "predicted_final_score",
            "predicted_risk_category",
            "prob_low",
            "prob_moderate",
            "prob_high",
            "prob_moderate_plus_high",
            "attendance_pct",
            "internal_assessment_1",
            "internal_assessment_2",
            "assignment_avg",
            "quiz_avg",
            "lab_score",
            "previous_gpa",
            "prior_backlogs",
            "top_risk_driver",
            "top_protective_driver",
            "imputed_fields",
        ]
    )
    for s in students:
        imputed = json.loads(s["imputed_fields_json"]) if isinstance(s.get("imputed_fields_json"), str) else []
        writer.writerow(
            [
                s["student_id"],
                s["student_name"],
                s.get("program") or "",
                s.get("semester") or "",
                s.get("section") or "",
                round(float(s["predicted_final_score"]), 2),
                s["predicted_risk_category"],
                round(float(s["prob_low"]), 4),
                round(float(s["prob_moderate"]), 4),
                round(float(s["prob_high"]), 4),
                round(float(s["elevated_risk_prob"]), 4),
                s.get("attendance_pct"),
                s.get("internal_assessment_1"),
                s.get("internal_assessment_2"),
                s.get("assignment_avg"),
                s.get("quiz_avg"),
                s.get("lab_score"),
                s.get("previous_gpa"),
                s.get("prior_backlogs"),
                s.get("top_risk_driver") or "",
                s.get("top_protective_driver") or "",
                "|".join(feature_display_map.get(f, f) for f in imputed),
            ]
        )
    return buf.getvalue().encode("utf-8")

