"""Programmatic Excel template generation, strict upload validation, and report export.

Uses openpyxl and pandas strictly without executing macros or formulas.
- Enforces file-size (10 MB) and row-count (5,000 rows) safeguards.
- Sanitizes filenames and never logs complete student records.
- Never silently drops invalid rows or coerces invalid values to zero.
"""

from __future__ import annotations

import io
import math
import re
from pathlib import Path
from typing import Any

import openpyxl
import numpy as np
import pandas as pd
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from app.services.oulad_schema import (
    CATEGORICAL_ALLOWED_VALUES,
    CHECKPOINT_DAYS,
    CORE_FIELD_SPECS,
    CORE_SPEC_BY_FEATURE,
    EXAMPLE_REF_PREFIX,
    GRANULAR_VLE_ACTIVITY_COLUMNS,
    NORMALIZED_HEADER_TO_TARGET,
    REQUIRED_EXCEL_HEADERS,
    STUDENT_REF_COLUMN,
)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_UPLOAD_ROWS = 5000
ALLOWED_EXTENSIONS: tuple[str, ...] = (".xlsx", ".csv")

_NAVY_FILL = PatternFill("solid", fgColor="0F2747")
_BLUE_FILL = PatternFill("solid", fgColor="1E40AF")
_SUB_FILL = PatternFill("solid", fgColor="EBF2FA")
_ALT_FILL = PatternFill("solid", fgColor="F8FAFC")
_EX_FILL = PatternFill("solid", fgColor="FEF9C3")
_GREEN_FILL = PatternFill("solid", fgColor="DCFCE7")
_RED_FILL = PatternFill("solid", fgColor="FEE2E2")
_AMBER_FILL = PatternFill("solid", fgColor="FEF3C7")
_HEADER_FONT = Font(color="FFFFFF", bold=True, size=10, name="Calibri")
_BOLD_NAVY = Font(color="0F2747", bold=True, size=11, name="Calibri")
_TITLE_FONT = Font(color="FFFFFF", bold=True, size=14, name="Calibri")
_BODY_FONT = Font(color="1E293B", size=10, name="Calibri")
_THIN_BORDER = Border(
    left=Side(style="thin", color="CBD5E1"),
    right=Side(style="thin", color="CBD5E1"),
    top=Side(style="thin", color="CBD5E1"),
    bottom=Side(style="thin", color="CBD5E1"),
)


def sanitize_filename(filename: str | None) -> str:
    raw = Path(filename or "upload.xlsx").name
    cleaned = re.sub(r"[^A-Za-z0-9._\- ]+", "_", raw).strip()
    return cleaned[:120] or "upload.xlsx"


def _is_empty_cell(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, float) and math.isnan(val):
        return True
    if isinstance(val, str) and val.strip() == "":
        return True
    return False


_SECTION_LABELS = {
    "background": "Student Information",
    "assessment": "Academic Performance",
    "vle": "Learning Activity",
}
_SECTION_FILLS = {
    "background": PatternFill("solid", fgColor="0F2747"),
    "assessment": PatternFill("solid", fgColor="1D4ED8"),
    "vle": PatternFill("solid", fgColor="0F766E"),
}
_COMPLETENESS_LABELS = {
    "complete_oulad": "Complete Record",
    "partial_core_oulad": "Partial Information",
    "limited_missing_vle": "Limited (Missing Learning Activity)",
}


def generate_template_workbook() -> bytes:
    """Create the official two-sheet faculty Excel template with clear, friendly headers."""
    wb = openpyxl.Workbook()

    # Sheet 1: Instructions
    ws_inst = wb.active
    ws_inst.title = "Instructions"
    ws_inst.views.sheetView[0].showGridLines = True

    ws_inst.merge_cells("A1:E1")
    title_cell = ws_inst["A1"]
    title_cell.value = "Student Academic Prediction — Faculty Excel Template"
    title_cell.font = _TITLE_FONT
    title_cell.fill = _NAVY_FILL
    title_cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws_inst.row_dimensions[1].height = 30

    notes = [
        ("How to use", "Enter one student per row on the 'Student Data' sheet starting at row 2. Delete or overwrite the highlighted EXAMPLE-001 row before uploading."),
        ("Organization", "Columns are grouped by color on 'Student Data': Student Information (navy), Academic Performance (blue), and Learning Activity (teal)."),
        ("Required vs Optional", "Fill in the required columns marked 'Yes' below. Optional columns may be left blank if unavailable — do NOT type 'N/A', '-', or fake zeros."),
        ("Checkpoint", "After uploading, choose the course checkpoint (Day 28, Day 60, Day 90, or Day 120) in the web app before confirming predictions."),
        ("Learning Activity note", "Learning Activity reflects online course platform interactions only. Do NOT enter classroom attendance into these columns."),
        ("Incomplete records", "Predictions made with blank optional fields rely on incomplete information, which can reduce prediction quality."),
        ("Score disclaimer", "Displayed risk scores are uncalibrated estimates meant to guide supportive check-ins — not guaranteed outcomes or final grades."),
    ]
    row_i = 3
    for label, text in notes:
        ws_inst.cell(row=row_i, column=1, value=label).font = _BOLD_NAVY
        ws_inst.cell(row=row_i, column=1).fill = _SUB_FILL
        ws_inst.merge_cells(start_row=row_i, start_column=2, end_row=row_i, end_column=5)
        body_cell = ws_inst.cell(row=row_i, column=2, value=text)
        body_cell.font = _BODY_FONT
        body_cell.alignment = Alignment(wrap_text=True, vertical="center")
        ws_inst.row_dimensions[row_i].height = 28
        for c in range(1, 6):
            ws_inst.cell(row=row_i, column=c).border = _THIN_BORDER
        row_i += 1

    # Field specification table on Instructions sheet
    row_i += 1
    spec_headers = ["Column Name", "Section", "Required?", "Allowed Values / Range", "Description"]
    for c_idx, h in enumerate(spec_headers, start=1):
        cell = ws_inst.cell(row=row_i, column=c_idx, value=h)
        cell.font = _HEADER_FONT
        cell.fill = _BLUE_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = _THIN_BORDER
    row_i += 1

    # Student ID row
    ref_row = [STUDENT_REF_COLUMN, "Student Information", "Yes", "Unique text ID", "Identifier used to track each student's result in your report."]
    for c_idx, val in enumerate(ref_row, start=1):
        cell = ws_inst.cell(row=row_i, column=c_idx, value=val)
        cell.font = _BODY_FONT
        cell.border = _THIN_BORDER
    row_i += 1

    for s in CORE_FIELD_SPECS:
        if s.allowed_values:
            allowed_txt = ", ".join(s.allowed_values)
        elif s.min_value is not None and s.max_value is not None:
            allowed_txt = f"{s.kind}: {s.min_value:g} to {s.max_value:g}" + (" (and <= checkpoint)" if s.cutoff_bounded else "")
        else:
            allowed_txt = s.kind
        vals = [s.excel_header, _SECTION_LABELS[s.section], "Yes" if s.required else "Optional", allowed_txt, s.description]
        for c_idx, val in enumerate(vals, start=1):
            cell = ws_inst.cell(row=row_i, column=c_idx, value=val)
            cell.font = _BODY_FONT
            cell.alignment = Alignment(wrap_text=True, vertical="center")
            if row_i % 2 == 1:
                cell.fill = _ALT_FILL
            cell.border = _THIN_BORDER
        ws_inst.row_dimensions[row_i].height = 24
        row_i += 1

    inst_widths = [34, 15, 11, 44, 62]
    for idx, w in enumerate(inst_widths, start=1):
        ws_inst.column_dimensions[get_column_letter(idx)].width = w

    # Sheet 2: Student Data (color-coded by section: Student Information, Academic Performance, Learning Activity)
    ws_data = wb.create_sheet("Student Data")
    headers = [STUDENT_REF_COLUMN, *(s.excel_header for s in CORE_FIELD_SPECS)]
    header_fills = [_NAVY_FILL, *(_SECTION_FILLS[s.section] for s in CORE_FIELD_SPECS)]
    for col_idx, header in enumerate(headers, start=1):
        cell = ws_data.cell(row=1, column=col_idx, value=header)
        cell.font = _HEADER_FONT
        cell.fill = header_fills[col_idx - 1]
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = _THIN_BORDER
        ws_data.column_dimensions[get_column_letter(col_idx)].width = max(18, min(30, len(header) + 4))
    ws_data.row_dimensions[1].height = 34
    ws_data.freeze_panes = "B2"
    ws_data.auto_filter.ref = f"A1:{get_column_letter(len(headers))}501"

    # Clearly marked example row (Row 2)
    ex_ref_cell = ws_data.cell(row=2, column=1, value=f"{EXAMPLE_REF_PREFIX}001")
    ex_ref_cell.fill = _EX_FILL
    ex_ref_cell.border = _THIN_BORDER
    ex_ref_cell.font = Font(color="713F12", italic=True, size=10, name="Calibri")
    for idx, s in enumerate(CORE_FIELD_SPECS, start=2):
        c = ws_data.cell(row=2, column=idx, value=s.example_value)
        c.fill = _EX_FILL
        c.border = _THIN_BORDER
        c.font = Font(color="713F12", italic=True, size=10, name="Calibri")

    # Add Excel dropdown list validations & numeric range validations across rows 2..501
    for idx, s in enumerate(CORE_FIELD_SPECS, start=2):
        col_letter = get_column_letter(idx)
        cell_range = f"{col_letter}2:{col_letter}501"
        if s.kind == "categorical" and s.allowed_values:
            formula = '"' + ",".join(s.allowed_values) + '"'
            if len(formula) <= 255:
                dv = DataValidation(type="list", formula1=formula, allow_blank=True)
                dv.error = f"Select a valid value for {s.excel_header}."
                dv.errorTitle = "Invalid Category"
                ws_data.add_data_validation(dv)
                dv.add(cell_range)
        elif s.kind in {"integer", "number"} and s.min_value is not None and s.max_value is not None:
            dv_type = "whole" if s.kind == "integer" else "decimal"
            dv = DataValidation(
                type=dv_type,
                operator="between",
                formula1=str(s.min_value),
                formula2=str(s.max_value),
                allow_blank=True,
            )
            dv.error = f"Enter a {s.kind} between {s.min_value:g} and {s.max_value:g}."
            dv.errorTitle = "Out of Range"
            ws_data.add_data_validation(dv)
            dv.add(cell_range)

    # Put long categorical list (region) on a hidden lookup sheet to avoid Excel's 255-char list formula limit
    region_idx = next((i for i, s in enumerate(CORE_FIELD_SPECS, start=2) if s.model_feature == "region"), None)
    if region_idx is not None:
        ws_lookup = wb.create_sheet("_AllowedValues")
        ws_lookup.sheet_state = "hidden"
        for r_i, val in enumerate(CATEGORICAL_ALLOWED_VALUES["region"], start=1):
            ws_lookup.cell(row=r_i, column=1, value=val)
        col_letter = get_column_letter(region_idx)
        dv_reg = DataValidation(
            type="list",
            formula1=f"'_AllowedValues'!$A$1:$A${len(CATEGORICAL_ALLOWED_VALUES['region'])}",
            allow_blank=True,
        )
        ws_data.add_data_validation(dv_reg)
        dv_reg.add(f"{col_letter}2:{col_letter}501")

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _parse_numeric_value(raw: Any, kind: str) -> tuple[int | float | None, str | None]:
    if isinstance(raw, (bool, np.bool_)):
        return None, f"Must be numeric ({kind}), not boolean"
    if isinstance(raw, (int, float, np.integer, np.floating)):
        val = float(raw)
        if math.isnan(val) or math.isinf(val):
            return None, "Must be a finite number"
    elif isinstance(raw, str):
        txt = raw.strip().replace(",", "")
        if txt == "":
            return None, None
        try:
            val = float(txt)
        except ValueError:
            return None, f"Must be numeric (received text: {txt[:30]!r})"
        if math.isnan(val) or math.isinf(val):
            return None, "Must be a finite number"
    else:
        return None, f"Must be numeric ({kind})"

    if kind == "integer":
        if abs(val - round(val)) > 1e-9:
            return None, f"Must be a whole integer (received {val})"
        return int(round(val)), None
    return float(val), None


def _match_categorical(raw: Any, allowed: tuple[str, ...]) -> tuple[str | None, str | None]:
    txt = str(raw).strip()
    if txt == "":
        return None, None
    by_low = {v.lower(): v for v in allowed}
    if txt.lower() in by_low:
        return by_low[txt.lower()], None
    return None, f"Invalid category {txt[:40]!r}; allowed: {', '.join(allowed[:6])}{'...' if len(allowed) > 6 else ''}"


def read_upload_dataframe(file_bytes: bytes, filename: str) -> tuple[pd.DataFrame, list[str], str]:
    """Read .xlsx or .csv safely from memory bytes without executing macros or saving permanently."""
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported file format {ext!r}. Allowed formats: .xlsx, .csv")
    if len(file_bytes) == 0:
        raise ValueError("Uploaded file is empty (0 bytes).")
    if len(file_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError(f"File exceeds maximum allowed size of {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")

    if ext == ".csv":
        try:
            df = pd.read_csv(io.BytesIO(file_bytes), dtype=object, keep_default_na=True)
        except Exception as exc:
            raise ValueError(f"Could not parse CSV file: {exc}") from exc
        sheet_used = "CSV"
    else:
        try:
            wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True, read_only=True)
        except Exception as exc:
            raise ValueError(f"Could not open Excel workbook: {exc}") from exc
        try:
            sheet_names = [s for s in wb.sheetnames if not s.startswith("_")]
            if not sheet_names:
                raise ValueError("Excel workbook contains no readable sheets.")
            if "Student Data" in sheet_names:
                sheet_used = "Student Data"
            else:
                non_inst = [s for s in sheet_names if s.lower() != "instructions"]
                sheet_used = non_inst[0] if non_inst else sheet_names[0]
            ws = wb[sheet_used]
            rows_iter = ws.iter_rows(values_only=True)
            header_row = next(rows_iter, None)
            if not header_row or all(_is_empty_cell(h) for h in header_row):
                raise ValueError(f"Sheet '{sheet_used}' is empty or missing a header row.")
            headers = [str(h).strip() if h is not None else "" for h in header_row]
            data_rows = []
            for r in rows_iter:
                if r is None or all(_is_empty_cell(v) for v in r):
                    continue
                data_rows.append(list(r[: len(headers)]) + [None] * max(0, len(headers) - len(r)))
                if len(data_rows) > MAX_UPLOAD_ROWS:
                    raise ValueError(f"Upload exceeds maximum allowed limit of {MAX_UPLOAD_ROWS} data rows.")
            df = pd.DataFrame(data_rows, columns=headers)
        finally:
            wb.close()

    # Drop trailing completely empty columns and completely blank rows
    df = df.dropna(how="all")
    keep_cols = [c for c in df.columns if str(c).strip() != ""]
    df = df[keep_cols]
    if len(df) == 0:
        raise ValueError("Uploaded file contains headers but zero data rows.")
    if len(df) > MAX_UPLOAD_ROWS:
        raise ValueError(f"Upload exceeds maximum allowed limit of {MAX_UPLOAD_ROWS} data rows.")
    return df.reset_index(drop=True), list(df.columns), sheet_used


def validate_bulk_upload(
    file_bytes: bytes,
    filename: str,
    checkpoint_day: int,
) -> dict[str, Any]:
    """Perform all 12 requested validation checks on an uploaded .xlsx / .csv workbook.

    Does NOT silently drop invalid rows or coerce invalid values to zero.
    """
    safe_name = sanitize_filename(filename)
    if checkpoint_day not in CHECKPOINT_DAYS:
        raise ValueError(f"Invalid checkpoint day {checkpoint_day}; must be one of {CHECKPOINT_DAYS}.")

    df, raw_headers, sheet_used = read_upload_dataframe(file_bytes, safe_name)

    # Map uploaded columns -> canonical targets
    col_mapping: dict[str, str] = {}
    unexpected_columns: list[str] = []
    warnings: list[str] = []

    for h in raw_headers:
        norm = re.sub(r"[^a-z0-9]+", "", str(h).strip().lower())
        target = NORMALIZED_HEADER_TO_TARGET.get(norm)
        if target is not None:
            if target in col_mapping.values():
                warnings.append(f"Duplicate mapped column detected for '{h}' (using first occurrence).")
            else:
                col_mapping[h] = target
        else:
            unexpected_columns.append(str(h))
            if "attend" in norm:
                warnings.append(
                    f"Column '{h}' looks like classroom attendance. Attendance is not equivalent to online learning activity and was ignored."
                )

    if unexpected_columns:
        warnings.append(
            f"Unexpected column(s) ignored: {', '.join(unexpected_columns[:15])}{'...' if len(unexpected_columns) > 15 else ''}."
        )

    mapped_targets = set(col_mapping.values())
    missing_required_cols: list[str] = []
    if "__student_ref__" not in mapped_targets:
        missing_required_cols.append(STUDENT_REF_COLUMN)
    for spec in CORE_FIELD_SPECS:
        if spec.required and spec.model_feature not in mapped_targets:
            missing_required_cols.append(spec.excel_header)

    if "vle_total_clicks" not in mapped_targets:
        warnings.append(
            "No 'Total Learning Activities' column found. Predictions made without online activity details use incomplete information, which can affect result quality."
        )

    row_errors: list[dict[str, Any]] = []
    if missing_required_cols:
        for mcol in missing_required_cols:
            row_errors.append(
                {
                    "excel_row": 1,
                    "student_reference": "",
                    "column": mcol,
                    "error": f"Missing required column: {mcol}",
                }
            )
        return {
            "filename": safe_name,
            "sheet_name": sheet_used,
            "checkpoint_day": checkpoint_day,
            "total_rows": len(df),
            "valid_rows_count": 0,
            "invalid_rows_count": len(df),
            "missing_required_columns": missing_required_cols,
            "unexpected_columns": unexpected_columns,
            "mapped_columns": col_mapping,
            "warnings": warnings,
            "errors": row_errors,
            "valid_records": [],
            "invalid_records": [],
        }

    # Invert target -> original header name for clear reporting
    target_to_header = {v: k for k, v in col_mapping.items()}
    seen_refs: dict[str, int] = {}
    seen_feature_sigs: dict[tuple, str] = {}
    valid_records: list[dict[str, Any]] = []
    invalid_records: list[dict[str, Any]] = []

    for idx in range(len(df)):
        excel_row = idx + 2  # Row 1 is header
        raw_row = df.iloc[idx]
        ref_raw = raw_row[target_to_header["__student_ref__"]]
        ref = "" if _is_empty_cell(ref_raw) else str(ref_raw).strip()
        this_errors: list[dict[str, Any]] = []

        def add_err(col_label: str, msg: str) -> None:
            this_errors.append(
                {
                    "excel_row": excel_row,
                    "student_reference": ref,
                    "column": col_label,
                    "error": msg,
                }
            )

        if not ref:
            add_err(target_to_header["__student_ref__"], "Missing required student reference")
        elif ref.upper().startswith(EXAMPLE_REF_PREFIX):
            add_err(
                target_to_header["__student_ref__"],
                "Example template row detected — delete or replace with an actual student record before prediction.",
            )
        elif ref in seen_refs:
            add_err(
                target_to_header["__student_ref__"],
                f"Duplicate student reference (first seen on row {seen_refs[ref]})",
            )
        else:
            seen_refs[ref] = excel_row

        core_values: dict[str, Any] = {}
        orig_display_values: dict[str, Any] = {}
        for orig_col, target_feat in col_mapping.items():
            if target_feat == "__student_ref__":
                continue
            cell_val = raw_row[orig_col]
            if _is_empty_cell(cell_val):
                orig_display_values[orig_col] = None
            elif isinstance(cell_val, (bool, np.bool_)):
                orig_display_values[orig_col] = bool(cell_val)
            elif isinstance(cell_val, np.integer):
                orig_display_values[orig_col] = int(cell_val)
            elif isinstance(cell_val, np.floating):
                orig_display_values[orig_col] = float(cell_val)
            elif isinstance(cell_val, (int, float, str)):
                orig_display_values[orig_col] = cell_val
            else:
                orig_display_values[orig_col] = str(cell_val)
            if target_feat in CORE_SPEC_BY_FEATURE:
                spec = CORE_SPEC_BY_FEATURE[target_feat]
                if _is_empty_cell(cell_val):
                    if spec.required:
                        add_err(orig_col, "Missing required value")
                    core_values[target_feat] = None
                    continue
                if spec.kind == "categorical":
                    parsed_cat, cat_err = _match_categorical(cell_val, spec.allowed_values or ())
                    if cat_err:
                        add_err(orig_col, cat_err)
                    core_values[target_feat] = parsed_cat
                else:
                    parsed_num, num_err = _parse_numeric_value(cell_val, spec.kind)
                    if num_err:
                        add_err(orig_col, num_err)
                        core_values[target_feat] = None
                    else:
                        if parsed_num is not None:
                            if spec.min_value is not None and parsed_num < spec.min_value:
                                add_err(orig_col, f"Value {parsed_num} below minimum {spec.min_value:g}")
                            if spec.max_value is not None and parsed_num > spec.max_value:
                                add_err(orig_col, f"Value {parsed_num} exceeds maximum {spec.max_value:g}")
                            if spec.cutoff_bounded and parsed_num > checkpoint_day:
                                add_err(orig_col, f"Day {parsed_num:g} exceeds selected checkpoint Day {checkpoint_day}")
                        core_values[target_feat] = parsed_num
            elif target_feat in GRANULAR_VLE_ACTIVITY_COLUMNS:
                if _is_empty_cell(cell_val):
                    core_values[target_feat] = None
                else:
                    parsed_num, num_err = _parse_numeric_value(cell_val, "integer")
                    if num_err:
                        add_err(orig_col, num_err)
                    elif parsed_num is not None and parsed_num < 0:
                        add_err(orig_col, f"Click count cannot be negative ({parsed_num})")
                    else:
                        core_values[target_feat] = parsed_num

        # Cross-field logical consistency checks
        sub_c = core_values.get("assess_submitted_count")
        scored_c = core_values.get("assess_scored_count")
        due_c = core_values.get("assess_due_count_by_cutoff")
        due_sub_c = core_values.get("assess_due_submitted_count")
        min_sc = core_values.get("assess_min_score")
        max_sc = core_values.get("assess_max_score")
        vle_first = core_values.get("vle_first_click_day")
        vle_last = core_values.get("vle_last_click_day")
        if sub_c is not None and scored_c is not None and scored_c > sub_c:
            add_err(target_to_header.get("assess_scored_count", "Assessments Scored"), "Cannot exceed Assessments Submitted")
        if due_c is not None and due_sub_c is not None and due_sub_c > due_c:
            add_err(target_to_header.get("assess_due_submitted_count", "Due Assessments Submitted"), "Cannot exceed Assessments Due by Checkpoint")
        if min_sc is not None and max_sc is not None and min_sc > max_sc:
            add_err(target_to_header.get("assess_min_score", "Minimum Assessment Score"), "Minimum score cannot exceed maximum score")
        if vle_first is not None and vle_last is not None and vle_first > vle_last:
            add_err(target_to_header.get("vle_first_click_day", "First Activity Day"), "First activity day cannot be after last activity day")

        if this_errors:
            row_errors.extend(this_errors)
            invalid_records.append(
                {
                    "excel_row": excel_row,
                    "student_reference": ref,
                    "errors": this_errors,
                }
            )
        else:
            sig = tuple(sorted((k, str(v)) for k, v in core_values.items()))
            if sig in seen_feature_sigs:
                warnings.append(
                    f"Row {excel_row} ({ref}) has identical input values to {seen_feature_sigs[sig]}."
                )
            else:
                seen_feature_sigs[sig] = ref
            valid_records.append(
                {
                    "excel_row": excel_row,
                    "student_reference": ref,
                    "core_values": core_values,
                    "original_inputs": orig_display_values,
                }
            )

    return {
        "filename": safe_name,
        "sheet_name": sheet_used,
        "checkpoint_day": checkpoint_day,
        "total_rows": len(df),
        "valid_rows_count": len(valid_records),
        "invalid_rows_count": len(invalid_records),
        "missing_required_columns": [],
        "unexpected_columns": unexpected_columns,
        "mapped_columns": col_mapping,
        "warnings": list(dict.fromkeys(warnings)),
        "errors": row_errors,
        "valid_records": valid_records,
        "invalid_records": invalid_records,
    }


def generate_validation_report_workbook(validation_summary: dict[str, Any]) -> bytes:
    """Create a downloadable Excel report listing row-level validation errors and summary."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Validation Errors"
    headers = ["Excel Row", STUDENT_REF_COLUMN, "Column", "Error Description"]
    for c_i, h in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=c_i, value=h)
        cell.font = _HEADER_FONT
        cell.fill = _NAVY_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = _THIN_BORDER
    ws.freeze_panes = "A2"

    errors = validation_summary.get("errors", [])
    if not errors:
        ws.cell(row=2, column=1, value="No validation errors found.").font = _BODY_FONT
    else:
        for r_i, err in enumerate(errors, start=2):
            vals = [err.get("excel_row"), err.get("student_reference"), err.get("column"), err.get("error")]
            for c_i, v in enumerate(vals, start=1):
                c = ws.cell(row=r_i, column=c_i, value=v)
                c.font = _BODY_FONT
                c.border = _THIN_BORDER
                c.alignment = Alignment(wrap_text=True, vertical="center")
    ws.auto_filter.ref = f"A1:D{max(2, len(errors) + 1)}"
    for idx, w in enumerate([12, 22, 32, 65], start=1):
        ws.column_dimensions[get_column_letter(idx)].width = w

    ws_sum = wb.create_sheet("Summary")
    sum_rows = [
        ("Filename", validation_summary.get("filename")),
        ("Sheet Used", validation_summary.get("sheet_name")),
        ("Checkpoint", f"Day {validation_summary.get('checkpoint_day')}"),
        ("Total Rows", validation_summary.get("total_rows")),
        ("Valid Rows", validation_summary.get("valid_rows_count")),
        ("Invalid Rows", validation_summary.get("invalid_rows_count")),
        ("Error Items", len(errors)),
        ("Warnings", " | ".join(validation_summary.get("warnings", [])) or "None"),
    ]
    for r_i, (k, v) in enumerate(sum_rows, start=1):
        ck = ws_sum.cell(row=r_i, column=1, value=k)
        ck.font = _BOLD_NAVY
        ck.fill = _SUB_FILL
        ck.border = _THIN_BORDER
        cv = ws_sum.cell(row=r_i, column=2, value=v)
        cv.font = _BODY_FONT
        cv.alignment = Alignment(wrap_text=True)
        cv.border = _THIN_BORDER
    ws_sum.column_dimensions["A"].width = 22
    ws_sum.column_dimensions["B"].width = 75

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def generate_prediction_export_workbook(batch_meta: dict[str, Any], result_rows: list[dict[str, Any]], errors: list[dict[str, Any]]) -> bytes:
    """Create the multi-sheet faculty Prediction Results Excel workbook (.xlsx)."""
    wb = openpyxl.Workbook()

    # Sheet 1: Prediction Results (preserving original Excel row order)
    ws = wb.active
    ws.title = "Prediction Results"

    input_cols: list[str] = []
    for r in result_rows:
        for k in (r.get("original_inputs") or {}).keys():
            if k not in input_cols:
                input_cols.append(k)

    headers = [
        "Excel Row",
        STUDENT_REF_COLUMN,
        *input_cols,
        "Academic Risk Status",
        "Risk Score (Uncalibrated)",
        "Predicted Academic Outcome",
        "Checkpoint",
        "Data Completeness",
        "Prediction Timestamp (UTC)",
    ]
    for c_i, h in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=c_i, value=h)
        cell.font = _HEADER_FONT
        cell.fill = _NAVY_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = _THIN_BORDER
        ws.column_dimensions[get_column_letter(c_i)].width = max(16, min(30, len(h) + 3))
    ws.row_dimensions[1].height = 34
    ws.freeze_panes = "C2"

    ordered = sorted(result_rows, key=lambda x: (x.get("excel_row") or 0, x.get("student_reference", "")))
    for r_i, item in enumerate(ordered, start=2):
        orig = item.get("original_inputs") or {}
        vals = [
            item.get("excel_row"),
            item.get("student_reference"),
            *[orig.get(k) for k in input_cols],
            item.get("risk_status"),
            item.get("risk_score"),
            item.get("predicted_outcome"),
            f"Day {item.get('checkpoint_day')}",
            _COMPLETENESS_LABELS.get(item.get("data_completeness", ""), item.get("data_completeness")),
            batch_meta.get("created_at"),
        ]
        risk_col_idx = 3 + len(input_cols)
        score_col_idx = risk_col_idx + 1
        out_col_idx = risk_col_idx + 2
        for c_i, v in enumerate(vals, start=1):
            c = ws.cell(row=r_i, column=c_i, value=v)
            c.font = _BODY_FONT
            c.border = _THIN_BORDER
            if c_i == score_col_idx and isinstance(v, (int, float)):
                c.number_format = "0.0%"
            if c_i == risk_col_idx:
                if v == "At Risk":
                    c.fill = _RED_FILL
                    c.font = Font(color="991B1B", bold=True, size=10, name="Calibri")
                elif v == "Not At Risk":
                    c.fill = _GREEN_FILL
                    c.font = Font(color="166534", bold=True, size=10, name="Calibri")
            if c_i == out_col_idx:
                if v in {"Fail", "Withdrawn"}:
                    c.fill = _RED_FILL
                elif v == "Distinction":
                    c.fill = _GREEN_FILL
                elif v == "Pass":
                    c.fill = _AMBER_FILL
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(2, len(ordered) + 1)}"

    # Sheet 2: Summary
    ws_sum = wb.create_sheet("Summary")
    outcomes = batch_meta.get("outcome_distribution") or {}
    summary_pairs = [
        ("Batch Reference", batch_meta.get("batch_id")),
        ("Uploaded Filename", batch_meta.get("filename")),
        ("Upload Timestamp (UTC)", batch_meta.get("upload_timestamp")),
        ("Prediction Timestamp (UTC)", batch_meta.get("created_at")),
        ("Selected Checkpoint", f"Day {batch_meta.get('checkpoint_day')}"),
        ("Total Rows", batch_meta.get("total_rows")),
        ("Valid Records Predicted", batch_meta.get("valid_rows_count")),
        ("Invalid Records", batch_meta.get("invalid_rows_count")),
        ("At-Risk Count", batch_meta.get("at_risk_count")),
        ("Not-At-Risk Count", batch_meta.get("not_at_risk_count")),
        ("Outcome — Distinction", outcomes.get("Distinction", 0)),
        ("Outcome — Pass", outcomes.get("Pass", 0)),
        ("Outcome — Fail", outcomes.get("Fail", 0)),
        ("Outcome — Withdrawn", outcomes.get("Withdrawn", 0)),
        ("Important Note", "Risk scores are uncalibrated estimates from historical online-learning data — not guaranteed probabilities. Online learning activity is not classroom attendance. Use alongside instructor judgment."),
    ]
    ws_sum.cell(row=1, column=1, value="Metric").font = _HEADER_FONT
    ws_sum.cell(row=1, column=1).fill = _NAVY_FILL
    ws_sum.cell(row=1, column=2, value="Value").font = _HEADER_FONT
    ws_sum.cell(row=1, column=2).fill = _NAVY_FILL
    for r_i, (k, v) in enumerate(summary_pairs, start=2):
        ck = ws_sum.cell(row=r_i, column=1, value=k)
        ck.font = _BOLD_NAVY
        ck.fill = _SUB_FILL
        ck.border = _THIN_BORDER
        cv = ws_sum.cell(row=r_i, column=2, value=v)
        cv.font = _BODY_FONT
        cv.alignment = Alignment(wrap_text=True)
        cv.border = _THIN_BORDER
    ws_sum.column_dimensions["A"].width = 30
    ws_sum.column_dimensions["B"].width = 75

    # Sheet 3: Validation Errors (created only when validation errors exist)
    if errors:
        ws_err = wb.create_sheet("Validation Errors")
        err_headers = ["Excel Row", STUDENT_REF_COLUMN, "Column", "Error Reason"]
        for c_i, h in enumerate(err_headers, start=1):
            c = ws_err.cell(row=1, column=c_i, value=h)
            c.font = _HEADER_FONT
            c.fill = _NAVY_FILL
            c.border = _THIN_BORDER
        for r_i, err in enumerate(errors, start=2):
            for c_i, v in enumerate(
                [err.get("excel_row"), err.get("student_reference"), err.get("column"), err.get("error")],
                start=1,
            ):
                c = ws_err.cell(row=r_i, column=c_i, value=v)
                c.font = _BODY_FONT
                c.border = _THIN_BORDER
        ws_err.freeze_panes = "A2"
        ws_err.auto_filter.ref = f"A1:D{len(errors) + 1}"
        for idx, w in enumerate([12, 22, 32, 65], start=1):
            ws_err.column_dimensions[get_column_letter(idx)].width = w

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()

