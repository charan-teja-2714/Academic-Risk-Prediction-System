"""Reproducible generator for empty Engineering College v0.3.1 historical Excel templates.

Produces:
  1. Subject_Level_Historical_Template_v0.3.1.xlsx
  2. Semester_Level_Historical_Template_v0.3.1.xlsx

Safety guarantees:
- Strictly OULAD-independent (zero imports from oulad_* or ml_pipeline).
- Generates EMPTY templates only (headers, formatting, dropdowns, validations, instructions).
- ZERO fabricated student records or personal information.
- ZERO Vignan-specific or JNTU-specific hardcoded rules.
- Reads controlled enums from the generic v0.3.0-draft schema/config (or an optional --config file).
- Leaves sheets and cells unprotected for practical faculty/ERP data entry.
- Produces byte-identical .xlsx artifacts across repeated runs with identical inputs.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import zipfile
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Protection, Side
from openpyxl.utils import get_column_letter
from openpyxl.utils.datetime import to_excel
from openpyxl.worksheet.datavalidation import DataValidation

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from src.data.engineering_college.config_validator import (  # noqa: E402
    load_config_schema,
    validate_institution_config,
)

TEMPLATE_VERSION = "0.3.1"
SCHEMA_VERSION = "0.3.0-draft"
FIXED_TIMESTAMP = dt.datetime(2026, 12, 24, 0, 0, 0)
FIXED_TIMESTAMP_ISO = "2026-12-24T00:00:00Z"
FIXED_ZIP_DATE_TIME = (2026, 12, 24, 0, 0, 0)
DATE_MIN_SERIAL = str(int(to_excel(dt.date(1990, 1, 1))))
DATE_MAX_SERIAL = str(int(to_excel(dt.date(2100, 12, 31))))
DEFAULT_OUT_DIR = PROJECT_ROOT / "templates" / "engineering_college"
DEFAULT_MAX_VALIDATION_ROW = 5001

# Visual theme (clean enterprise palette, zero clutter)
_FILL_NAVY = PatternFill("solid", fgColor="0F2747")      # Core / identifiers / metadata
_FILL_BLUE = PatternFill("solid", fgColor="1D4ED8")      # Assessments / academic inputs
_FILL_TEAL = PatternFill("solid", fgColor="0F766E")      # Attendance / snapshots
_FILL_SLATE = PatternFill("solid", fgColor="475569")     # Audit-only sheets
_FILL_MAROON = PatternFill("solid", fgColor="881337")    # Target-only outcomes
_FILL_SUB = PatternFill("solid", fgColor="EBF2FA")
_FILL_ALT = PatternFill("solid", fgColor="F8FAFC")
_FILL_WARN = PatternFill("solid", fgColor="FEF3C7")

_FONT_TITLE = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
_FONT_HEADER = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
_FONT_SECTION = Font(name="Calibri", size=11, bold=True, color="0F2747")
_FONT_BODY = Font(name="Calibri", size=10, color="1E293B")
_FONT_WARN = Font(name="Calibri", size=10, bold=True, color="92400E")
_BORDER = Border(
    left=Side(style="thin", color="CBD5E1"),
    right=Side(style="thin", color="CBD5E1"),
    top=Side(style="thin", color="CBD5E1"),
    bottom=Side(style="thin", color="CBD5E1"),
)

# Column tuple:
# (name, required_flag, data_type, fmt_hint, description, validation_spec)
# validation_spec: None | ("enum", lookup_key) | ("fk", "SheetName!A") | ("bool",)
#                  | ("int", min_v, max_v) | ("dec", min_v, max_v) | ("date",) | ("pct",)
ColumnDef = tuple[str, str, str, str, str, tuple[Any, ...] | None]


def _extract_allowed_values(config: dict[str, Any] | None = None) -> dict[str, list[str]]:
    """Derive dropdown lookup enums from the Draft 2020-12 schema and optional institution config."""
    schema = load_config_schema()
    props = schema["properties"]
    defs = schema["$defs"]

    base: dict[str, list[str]] = {
        "bool": ["TRUE", "FALSE"],
        "export_mode": ["single_checkpoint", "multi_checkpoint"],
        "entry_type": ["regular", "lateral", "transfer"],
        "enrollment_type": ["regular", "backlog", "repeat", "improvement", "audit"],
        "curriculum_bucket": [
            "core",
            "professional_elective",
            "open_elective",
            "minor",
            "honors",
            "mandatory_non_credit",
        ],
        "subject_type": list(props["credit_structure"]["properties"]["subject_types"]["items"]["properties"]["code"]["enum"]),
        "category": list(defs["assessmentComponent"]["properties"]["category"]["enum"]),
        "aggregation_rule": list(defs["assessmentComponent"]["properties"]["aggregation_rule"]["enum"]),
        "attendance_scope": ["classroom_theory", "laboratory", "tutorial", "combined"],
        "attendance_data_status": list(props["missing_value_policy"]["properties"]["allowed_attendance_statuses"]["items"]["enum"]),
        "condonation_status": list(props["missing_value_policy"]["properties"]["allowed_condonation_statuses"]["items"]["enum"]),
        "attempt_status": list(props["missing_value_policy"]["properties"]["allowed_attempt_statuses"]["items"]["enum"]),
        "prior_missing_reason": [
            "none",
            "first_semester_entrant",
            "lateral_entry_no_prior_gpa",
            "late_result_not_published",
            "missing_unrecorded",
        ],
        "subject_status": [
            "enrolled",
            "active",
            "approved_drop",
            "academic_withdrawal",
            "detained",
            "completed",
        ],
        "semester_status": [
            "enrolled",
            "active",
            "leave_of_absence",
            "medical_break",
            "withdrawn",
            "detained",
            "completed",
        ],
        "outcome_type": ["initial_regular", "revaluation", "supplementary", "improvement"],
        "result_status": ["pass", "fail", "absent", "withdrawn", "detained", "incomplete"],
        "outcome_event_type": ["initial_declaration", "revaluation", "post_supplementary", "correction"],
        "semester_result_status": [
            "promoted",
            "pass_all",
            "pass_with_backlogs",
            "detained",
            "withdrawn",
            "incomplete",
        ],
        "detention_reason": ["attendance_shortage", "credit_deficit", "disciplinary"],
        "term_structure": list(props["academic_calendar"]["properties"]["term_structure"]["enum"]),
        "term_type": ["odd", "even", "summer", "trimester", "quarter", "annual"],
        "scale_type": list(props["grading_system"]["properties"]["scale_type"]["enum"]),
        "derivation_mode": ["computed_from_subject_sheet", "institution_supplied"],
        "data_completeness_tier": ["complete", "partial_missing_optional", "limited_missing_core"],
        "missing_graded_at_policy": list(props["missing_value_policy"]["properties"]["missing_graded_at_policy"]["enum"]),
        "checkpoint_code": ["CHECKPOINT_EARLY", "CHECKPOINT_MID", "CHECKPOINT_LATE"],
    }

    if config:
        mvp = config.get("missing_value_policy") or {}
        if mvp.get("allowed_attempt_statuses"):
            base["attempt_status"] = list(mvp["allowed_attempt_statuses"])
        if mvp.get("allowed_attendance_statuses"):
            base["attendance_data_status"] = list(mvp["allowed_attendance_statuses"])
        if mvp.get("allowed_condonation_statuses"):
            base["condonation_status"] = list(mvp["allowed_condonation_statuses"])
        stypes = (config.get("credit_structure") or {}).get("subject_types")
        if stypes:
            base["subject_type"] = [s["code"] for s in stypes if isinstance(s, dict) and s.get("code")]
        cps = config.get("prediction_checkpoints")
        if cps:
            base["checkpoint_code"] = [c["checkpoint_code"] for c in cps if isinstance(c, dict) and c.get("checkpoint_code")]
        tlabels = (config.get("academic_calendar") or {}).get("term_labels")
        if tlabels:
            base["term_type"] = list(tlabels)
    return base


def _init_workbook(title: str) -> openpyxl.Workbook:
    wb = openpyxl.Workbook()
    wb.properties.creator = "Academic Prediction Platform Template Generator"
    wb.properties.lastModifiedBy = "Academic Prediction Platform Template Generator"
    wb.properties.title = title
    wb.properties.description = f"Empty historical data collection template (Template v{TEMPLATE_VERSION}, Schema {SCHEMA_VERSION})"
    wb.properties.created = FIXED_TIMESTAMP
    wb.properties.modified = FIXED_TIMESTAMP
    return wb


def _build_allowed_values_sheet(wb: openpyxl.Workbook, allowed: dict[str, list[str]]) -> dict[str, str]:
    ws = wb.create_sheet("_AllowedValues")
    ws.sheet_state = "hidden"
    refs: dict[str, str] = {}
    for col_idx, (key, vals) in enumerate(sorted(allowed.items()), start=1):
        col_letter = get_column_letter(col_idx)
        ws.cell(row=1, column=col_idx, value=key).font = Font(bold=True)
        for r_idx, v in enumerate(vals, start=2):
            ws.cell(row=r_idx, column=col_idx, value=v)
        end_row = max(2, len(vals) + 1)
        refs[key] = f"'_AllowedValues'!${col_letter}$2:${col_letter}${end_row}"
        ws.column_dimensions[col_letter].width = 24
    return refs


def _normalize_xlsx_reproducibility(xlsx_path: Path) -> None:
    """Rewrite core.xml timestamps and ZIP entry metadata for byte-identical output."""
    tmp_path = xlsx_path.with_suffix(".tmp.xlsx")
    with zipfile.ZipFile(xlsx_path, "r") as zin, zipfile.ZipFile(tmp_path, "w") as zout:
        for name in sorted(zin.namelist()):
            data = zin.read(name)
            if name == "docProps/core.xml":
                text = data.decode("utf-8")
                text = re.sub(
                    r"(<dcterms:created[^>]*>)[^<]*(</dcterms:created>)",
                    rf"\g<1>{FIXED_TIMESTAMP_ISO}\g<2>",
                    text,
                )
                text = re.sub(
                    r"(<dcterms:modified[^>]*>)[^<]*(</dcterms:modified>)",
                    rf"\g<1>{FIXED_TIMESTAMP_ISO}\g<2>",
                    text,
                )
                data = text.encode("utf-8")
            info = zipfile.ZipInfo(filename=name, date_time=FIXED_ZIP_DATE_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 0
            info.external_attr = 0o600 << 16
            zout.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    tmp_path.replace(xlsx_path)


def _apply_column_validation(
    ws,
    col_idx: int,
    spec: tuple[Any, ...] | None,
    lookup_refs: dict[str, str],
    max_row: int = DEFAULT_MAX_VALIDATION_ROW,
) -> None:
    col_letter = get_column_letter(col_idx)
    rng = f"{col_letter}2:{col_letter}{max_row}"
    if spec is None:
        return
    kind = spec[0]
    if kind == "enum":
        ref = lookup_refs[spec[1]]
        dv = DataValidation(
            type="list",
            formula1=ref,
            allow_blank=True,
            showErrorMessage=True,
            errorStyle="stop",
            showInputMessage=False,
        )
        dv.errorTitle = "Invalid Value"
        dv.error = f"Select an allowed value from the dropdown ({spec[1]})."
        ws.add_data_validation(dv)
        dv.add(rng)
    elif kind == "bool":
        dv = DataValidation(
            type="list",
            formula1=lookup_refs["bool"],
            allow_blank=True,
            showErrorMessage=True,
            errorStyle="stop",
            showInputMessage=False,
        )
        dv.errorTitle = "Invalid Boolean"
        dv.error = "Choose TRUE or FALSE (or leave blank if optional)."
        ws.add_data_validation(dv)
        dv.add(rng)
    elif kind == "fk":
        sheet_name, fk_col = spec[1].split("!")
        custom_prompt = spec[2] if len(spec) > 2 else None
        dv = DataValidation(
            type="list",
            formula1=f"'{sheet_name}'!${fk_col}$2:${fk_col}${max_row}",
            allow_blank=True,
            showErrorMessage=False,  # assistive non-blocking dropdown
            errorStyle="information",
            showInputMessage=True,
        )
        dv.promptTitle = "Cross-Sheet Reference"
        dv.prompt = custom_prompt or f"Must match a value on '{sheet_name}' column {fk_col}."
        ws.add_data_validation(dv)
        dv.add(rng)
    elif kind == "int":
        lo, hi = spec[1], spec[2]
        dv = DataValidation(
            type="whole",
            operator="between",
            formula1=str(lo),
            formula2=str(hi),
            allow_blank=True,
            showErrorMessage=True,
            errorStyle="stop",
            showInputMessage=False,
        )
        dv.errorTitle = "Invalid Whole Number"
        dv.error = f"Enter a whole number between {lo} and {hi}."
        ws.add_data_validation(dv)
        dv.add(rng)
    elif kind == "dec":
        lo, hi = spec[1], spec[2]
        dv = DataValidation(
            type="decimal",
            operator="between",
            formula1=str(lo),
            formula2=str(hi),
            allow_blank=True,
            showErrorMessage=True,
            errorStyle="stop",
            showInputMessage=False,
        )
        dv.errorTitle = "Out of Range"
        dv.error = f"Enter a number between {lo} and {hi}."
        ws.add_data_validation(dv)
        dv.add(rng)
    elif kind == "pct":
        dv = DataValidation(
            type="decimal",
            operator="between",
            formula1="0",
            formula2="100",
            allow_blank=True,
            showErrorMessage=True,
            errorStyle="stop",
            showInputMessage=False,
        )
        dv.errorTitle = "Invalid Percentage"
        dv.error = "Enter a percentage between 0 and 100 (leave blank if unavailable)."
        ws.add_data_validation(dv)
        dv.add(rng)
    elif kind == "date":
        dv = DataValidation(
            type="date",
            operator="between",
            formula1=DATE_MIN_SERIAL,
            formula2=DATE_MAX_SERIAL,
            allow_blank=True,
            showErrorMessage=True,
            errorStyle="stop",
            showInputMessage=False,
        )
        dv.errorTitle = "Invalid Date"
        dv.error = "Enter a valid calendar date formatted YYYY-MM-DD (1990–2100)."
        ws.add_data_validation(dv)
        dv.add(rng)


def _apply_column_number_format(ws, col_idx: int, spec: tuple[Any, ...] | None) -> None:
    col_letter = get_column_letter(col_idx)
    fmt = None
    if spec is None:
        fmt = "@"
    elif spec[0] == "date":
        fmt = "yyyy-mm-dd"
    elif spec[0] == "int":
        fmt = "0"
    elif spec[0] == "pct":
        fmt = "0.00"
    elif spec[0] == "dec":
        fmt = "0.00"
    if fmt:
        ws.column_dimensions[col_letter].number_format = fmt


def _build_data_sheet(
    wb: openpyxl.Workbook,
    name: str,
    fill: PatternFill,
    columns: list[ColumnDef],
    lookup_refs: dict[str, str],
) -> None:
    ws = wb.create_sheet(name)
    ws.views.sheetView[0].showGridLines = True
    for c_idx, (col_name, req, _dtype, _hint, _desc, val_spec) in enumerate(columns, start=1):
        cell = ws.cell(row=1, column=c_idx, value=col_name)
        cell.font = _FONT_HEADER
        cell.fill = fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = _BORDER
        cell.protection = Protection(locked=False)
        width = max(18, min(34, len(col_name) + 5))
        ws.column_dimensions[get_column_letter(c_idx)].width = width
        _apply_column_number_format(ws, c_idx, val_spec)
        _apply_column_validation(ws, c_idx, val_spec, lookup_refs)
    ws.row_dimensions[1].height = 36
    ws.freeze_panes = "B2" if len(columns) > 1 else "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(columns))}{DEFAULT_MAX_VALIDATION_ROW}"
    # Intentionally NOT protected so faculty/ERP users can enter or paste rows freely.
    ws.protection.sheet = False


def _build_metadata_sheet(
    wb: openpyxl.Workbook,
    rows: list[tuple[str, str, str, str, tuple[Any, ...] | None]],
    lookup_refs: dict[str, str],
    prefill: dict[str, Any],
) -> None:
    ws = wb.create_sheet("Metadata")
    ws.views.sheetView[0].showGridLines = True
    headers = ["Field", "Value", "Required?", "Description"]
    for c_idx, h in enumerate(headers, start=1):
        c = ws.cell(row=1, column=c_idx, value=h)
        c.font = _FONT_HEADER
        c.fill = _FILL_NAVY
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = _BORDER
    for r_idx, (key, req, desc, _fmt, val_spec) in enumerate(rows, start=2):
        ck = ws.cell(row=r_idx, column=1, value=key)
        ck.font = _FONT_SECTION
        ck.fill = _FILL_SUB
        ck.border = _BORDER

        cv = ws.cell(row=r_idx, column=2, value=prefill.get(key))
        cv.font = _FONT_BODY
        cv.border = _BORDER
        if val_spec and val_spec[0] == "date":
            cv.number_format = "yyyy-mm-dd"
        elif val_spec and val_spec[0] == "dec":
            cv.number_format = "0.00"
        elif val_spec and val_spec[0] == "pct":
            cv.number_format = "0.00"
        if val_spec:
            _apply_single_cell_validation(ws, r_idx, 2, key, val_spec, lookup_refs)

        cr = ws.cell(row=r_idx, column=3, value=req)
        cr.font = _FONT_BODY
        cr.alignment = Alignment(horizontal="center")
        cr.border = _BORDER

        cd = ws.cell(row=r_idx, column=4, value=desc)
        cd.font = _FONT_BODY
        cd.alignment = Alignment(wrap_text=True, vertical="center")
        cd.border = _BORDER
        ws.row_dimensions[r_idx].height = 24
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 34
    ws.column_dimensions["C"].width = 12
    ws.column_dimensions["D"].width = 68
    ws.freeze_panes = "A2"
    ws.protection.sheet = False


def _apply_single_cell_validation(
    ws,
    row_idx: int,
    col_idx: int,
    field_name: str,
    spec: tuple[Any, ...],
    lookup_refs: dict[str, str],
) -> None:
    addr = f"{get_column_letter(col_idx)}{row_idx}"
    kind = spec[0]
    if kind == "enum":
        dv = DataValidation(
            type="list",
            formula1=lookup_refs[spec[1]],
            allow_blank=True,
            showErrorMessage=True,
            errorStyle="stop",
            showInputMessage=False,
        )
        dv.errorTitle = "Invalid Metadata Value"
        dv.error = f"Select an allowed value for '{field_name}' from the dropdown ({spec[1]})."
    elif kind == "date":
        dv = DataValidation(
            type="date",
            operator="between",
            formula1=DATE_MIN_SERIAL,
            formula2=DATE_MAX_SERIAL,
            allow_blank=True,
            showErrorMessage=True,
            errorStyle="stop",
            showInputMessage=False,
        )
        dv.errorTitle = "Invalid Metadata Date"
        dv.error = f"Enter a valid YYYY-MM-DD date (1990–2100) for '{field_name}'."
    elif kind == "dec":
        dv = DataValidation(
            type="decimal",
            operator="between",
            formula1=str(spec[1]),
            formula2=str(spec[2]),
            allow_blank=True,
            showErrorMessage=True,
            errorStyle="stop",
            showInputMessage=False,
        )
        dv.errorTitle = "Invalid Metadata Number"
        dv.error = f"Enter a number between {spec[1]} and {spec[2]} for '{field_name}'."
    elif kind == "pct":
        dv = DataValidation(
            type="decimal",
            operator="between",
            formula1="0",
            formula2="100",
            allow_blank=True,
            showErrorMessage=True,
            errorStyle="stop",
            showInputMessage=False,
        )
        dv.errorTitle = "Invalid Metadata Percentage"
        dv.error = f"Enter a percentage between 0 and 100 for '{field_name}'."
    else:
        return
    ws.add_data_validation(dv)
    dv.add(addr)


def _build_instructions_sheet(
    wb: openpyxl.Workbook,
    title: str,
    overview_notes: list[tuple[str, str]],
    unique_keys: list[tuple[str, str, str]],
    sheet_specs: list[tuple[str, list[ColumnDef]]],
) -> None:
    ws = wb.active
    ws.title = "Instructions"
    ws.views.sheetView[0].showGridLines = True

    ws.merge_cells("A1:F1")
    t_cell = ws["A1"]
    t_cell.value = title
    t_cell.font = _FONT_TITLE
    t_cell.fill = _FILL_NAVY
    t_cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 32

    r = 3
    for label, text in overview_notes:
        c1 = ws.cell(row=r, column=1, value=label)
        c1.font = _FONT_WARN if "Warning" in label or "Privacy" in label else _FONT_SECTION
        c1.fill = _FILL_WARN if "Warning" in label or "Privacy" in label else _FILL_SUB
        c1.border = _BORDER
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=6)
        c2 = ws.cell(row=r, column=2, value=text)
        c2.font = _FONT_BODY
        c2.alignment = Alignment(wrap_text=True, vertical="center")
        for ci in range(2, 7):
            ws.cell(row=r, column=ci).border = _BORDER
        ws.row_dimensions[r].height = 30
        r += 1

    # Unique key & duplicate-detection guidance
    r += 1
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
    sec = ws.cell(row=r, column=1, value="Sheet Row Grain, Unique Keys & Duplicate-Detection Rules")
    sec.font = _FONT_HEADER
    sec.fill = _FILL_BLUE
    sec.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[r].height = 24
    r += 1
    for ci, h in enumerate(["Sheet", "Exact Row Grain / Unique Key", "Cross-Sheet Relationship / Duplicate Rule"], start=1):
        end_c = ci if ci == 1 else (3 if ci == 2 else 6)
        start_c = ci if ci == 1 else (2 if ci == 2 else 4)
        if end_c > start_c:
            ws.merge_cells(start_row=r, start_column=start_c, end_row=r, end_column=end_c)
        ch = ws.cell(row=r, column=start_c, value=h)
        ch.font = _FONT_SECTION
        ch.fill = _FILL_SUB
        for k in range(start_c, end_c + 1):
            ws.cell(row=r, column=k).border = _BORDER
    r += 1
    for s_name, uk, fk_note in unique_keys:
        ws.cell(row=r, column=1, value=s_name).font = Font(name="Calibri", size=10, bold=True, color="0F2747")
        ws.cell(row=r, column=1).border = _BORDER
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=3)
        c_uk = ws.cell(row=r, column=2, value=uk)
        c_uk.font = _FONT_BODY
        c_uk.alignment = Alignment(wrap_text=True, vertical="center")
        ws.cell(row=r, column=2).border = _BORDER
        ws.cell(row=r, column=3).border = _BORDER
        ws.merge_cells(start_row=r, start_column=4, end_row=r, end_column=6)
        c_fk = ws.cell(row=r, column=4, value=fk_note)
        c_fk.font = _FONT_BODY
        c_fk.alignment = Alignment(wrap_text=True, vertical="center")
        for k in range(4, 7):
            ws.cell(row=r, column=k).border = _BORDER
        ws.row_dimensions[r].height = 28
        r += 1

    # Full column dictionary across data sheets
    r += 1
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
    sec2 = ws.cell(row=r, column=1, value="Column Dictionary (Example Formats Are Syntax Only — NOT Student Records)")
    sec2.font = _FONT_HEADER
    sec2.fill = _FILL_TEAL
    sec2.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[r].height = 24
    r += 1
    dict_hdrs = ["Sheet", "Column Name", "Required?", "Data Type", "Example Format (Syntax Only)", "Description & Validation"]
    for ci, h in enumerate(dict_hdrs, start=1):
        ch = ws.cell(row=r, column=ci, value=h)
        ch.font = _FONT_SECTION
        ch.fill = _FILL_SUB
        ch.border = _BORDER
    r += 1
    for s_name, cols in sheet_specs:
        for col_name, req, dtype, fmt_hint, desc, _val in cols:
            vals = [s_name, col_name, req, dtype, fmt_hint, desc]
            for ci, v in enumerate(vals, start=1):
                c = ws.cell(row=r, column=ci, value=v)
                c.font = _FONT_BODY
                c.alignment = Alignment(wrap_text=True, vertical="center")
                if r % 2 == 1:
                    c.fill = _FILL_ALT
                c.border = _BORDER
            ws.row_dimensions[r].height = 22
            r += 1

    for idx, w in enumerate([26, 34, 13, 16, 26, 62], start=1):
        ws.column_dimensions[get_column_letter(idx)].width = w
    ws.freeze_panes = "A2"
    ws.protection.sheet = False


def _subject_template_specs() -> tuple[list[tuple[str, str, str, str, tuple[Any, ...] | None]], list[tuple[str, PatternFill, list[ColumnDef]]], list[tuple[str, str, str]]]:
    meta_rows = [
        ("institution_code", "Yes", "Unique institution identifier (regex ^[A-Z0-9_-]{2,32}$). Configured externally — no hardcoded college rules.", "INST_CODE", None),
        ("regulation_code", "Yes", "Primary regulation code governing this export.", "REG_CODE", None),
        ("academic_year", "Yes", "Academic year label (e.g., YYYY-YY format).", "YYYY-YY", None),
        ("semester_label", "Yes", "Semester/term label covered by this export.", "TERM_LABEL", None),
        ("template_version", "Yes", "Auto-populated template version.", TEMPLATE_VERSION, None),
        ("schema_version", "Yes", "Auto-populated schema specification version.", SCHEMA_VERSION, None),
        ("export_mode", "Yes", "Choose 'single_checkpoint' (one cutoff date) or 'multi_checkpoint'.", "dropdown", ("enum", "export_mode")),
        ("cutoff_checkpoint_code", "Cond.", "Required for single_checkpoint; leave blank for multi_checkpoint.", "dropdown", ("enum", "checkpoint_code")),
        ("cutoff_date", "Cond.", "Required for single_checkpoint (YYYY-MM-DD); leave blank for multi_checkpoint.", "YYYY-MM-DD", ("date",)),
        ("missing_graded_at_policy", "Yes", "Active ML snapshots require 'exclude_from_cutoff_snapshot'.", "dropdown", ("enum", "missing_graded_at_policy")),
        ("deidentification_version", "Yes", "Version of institutional anonymization script/salt used.", "DEID_V1", None),
        ("ethics_approval_ref", "Opt.", "Institutional ethics / DPDP approval reference ID.", "ETHICS_REF", None),
        ("exported_by_role", "Yes", "Role responsible for exporting this sheet (no personal names).", "ROLE_LABEL", None),
        ("notes", "Opt.", "Optional export notes (never include personal student information).", "free text", None),
    ]

    offerings_cols: list[ColumnDef] = [
        ("offering_code", "Yes", "Code", "OFFER_CODE_01", "Unique offering identifier (^[A-Z0-9_-]{2,32}$).", None),
        ("department_code", "Yes", "Code", "DEPT_CODE", "Owning department code.", None),
        ("programme_code", "Yes", "Code", "PROG_CODE", "Programme code.", None),
        ("batch_code", "Opt.", "Code", "BATCH_CODE", "Target admission cohort code (blank if shared across batches).", None),
        ("section_code", "Opt.", "Code", "SEC_A", "Optional class section identifier.", None),
        ("semester_label", "Yes", "Text", "TERM_LABEL", "Term label matching Metadata or multi-term export.", None),
        ("subject_code", "Yes", "Code", "SUBJ_101", "Catalog subject code.", None),
        ("subject_name", "Yes", "Text", "Course Title", "Subject display name.", None),
        ("curriculum_bucket", "Yes", "Enum", "dropdown", "Curriculum role (core, elective, minor, honors, etc.).", ("enum", "curriculum_bucket")),
        ("subject_type", "Yes", "Enum", "dropdown", "Selects matching institution assessment pattern.", ("enum", "subject_type")),
        ("credits", "Yes", "Decimal", "0.00", "Subject credit weight (>= 0).", ("dec", 0, 40)),
        ("is_credit_bearing", "Yes", "Boolean", "TRUE / FALSE", "TRUE if counted toward SGPA/CGPA.", ("bool",)),
        ("blocks_promotion_if_failed", "Yes", "Boolean", "TRUE / FALSE", "TRUE for mandatory non-credit pass courses too.", ("bool",)),
        ("has_external_exam", "Yes", "Boolean", "TRUE / FALSE", "TRUE if subject has an external/end-term exam.", ("bool",)),
        ("internal_weight_pct", "Yes", "Percent", "0.00 - 100.00", "Internal weight % (sum with external must be 100 for non-audit, 0 for audit).", ("pct",)),
        ("external_weight_pct", "Yes", "Percent", "0.00 - 100.00", "External weight %.", ("pct",)),
        ("internal_max_marks", "Yes", "Decimal", ">= 0", "Maximum internal marks.", ("dec", 0, 1000)),
        ("external_max_marks", "Yes", "Decimal", ">= 0", "Maximum external marks.", ("dec", 0, 1000)),
    ]

    components_cols: list[ColumnDef] = [
        ("offering_code", "Yes", "FK Code", "dropdown/code", "Must exist on Subjects_Offerings.", ("fk", "Subjects_Offerings!A")),
        ("component_code", "Yes", "Code", "COMP_01", "Unique component code within offering (^[A-Z0-9_-]{2,32}$).", None),
        ("component_label", "Yes", "Text", "Component Name", "Human-readable component label.", None),
        ("category", "Yes", "Enum", "dropdown", "Assessment category.", ("enum", "category")),
        ("max_score", "Cond.", "Decimal", ">= 0", "Max marks (leave blank only for ungraded audit pass/fail).", ("dec", 0, 1000)),
        ("weight_within_internal_pct", "Cond.", "Percent", "0.00 - 100.00", "Weight within internal total (must be 0 if is_external_final=TRUE).", ("pct",)),
        ("weight_within_total_pct", "Cond.", "Percent", "0.00 - 100.00", "Weight within total course marks.", ("pct",)),
        ("is_external_final", "Yes", "Boolean", "TRUE / FALSE", "TRUE excludes this component from all early-warning features.", ("bool",)),
        ("is_mandatory", "Yes", "Boolean", "TRUE / FALSE", "TRUE if mandatory component.", ("bool",)),
        ("min_pass_pct", "Opt.", "Percent", "0.00 - 100.00", "Optional component-level minimum pass %.", ("pct",)),
        ("aggregation_rule", "Yes", "Enum", "dropdown", "Applied strictly to components conducted <= cutoff.", ("enum", "aggregation_rule")),
        ("best_of_group", "Cond.", "Code", "GRP_CODE", "Required when aggregation_rule is best_k_of_n or drop_lowest.", None),
        ("best_k", "Cond.", "Integer", ">= 1", "Required when aggregation_rule is best_k_of_n (<= group size).", ("int", 1, 50)),
        ("scaling_target", "Opt.", "Decimal", "> 0", "Optional scaling target score.", ("dec", 0.01, 1000)),
        ("scheduled_date", "Yes", "Date", "YYYY-MM-DD", "Scheduled assessment date.", ("date",)),
        ("publish_date", "Opt.", "Date", "YYYY-MM-DD", "Official publication date (if applicable).", ("date",)),
    ]

    enrollments_cols: list[ColumnDef] = [
        ("anonymous_student_id", "Yes", "Token", "ANON_TOKEN", "Pseudonymized ID only (^[A-Za-z0-9_-]{4,64}$). NEVER raw roll no/name.", None),
        ("offering_code", "Yes", "FK Code", "dropdown/code", "Must exist on Subjects_Offerings.", ("fk", "Subjects_Offerings!A")),
        ("programme_code", "Yes", "Code", "PROG_CODE", "Student programme code as-of this offering's term.", None),
        ("department_code", "Yes", "Code", "DEPT_CODE", "Student department code as-of this offering's term.", None),
        ("applicable_regulation_code", "Yes", "Code", "REG_CODE", "Regulation governing this student's subject attempt (important for backlogs).", None),
        ("entry_type", "Yes", "Enum", "dropdown", "Admission entry mode.", ("enum", "entry_type")),
        ("starting_semester_index", "Yes", "Integer", ">= 1", "1 for regular entrants; >1 for lateral/transfer entrants.", ("int", 1, 20)),
        ("attempt_number", "Yes", "Integer", ">= 1", "1 for first sit; increments for repeats/re-enrollments.", ("int", 1, 20)),
        ("enrollment_type", "Yes", "Enum", "dropdown", "regular, backlog, repeat, improvement, or audit.", ("enum", "enrollment_type")),
        ("previous_offering_code", "Opt.", "Code", "OFFER_CODE_PREV", "Prior attempt offering code (lookup across historical batches by institution+student+offering).", None),
        ("enrollment_date", "Yes", "Date", "YYYY-MM-DD", "Date student enrolled in this offering.", ("date",)),
        ("prior_cgpa", "Opt.", "Decimal", ">= 0", "Cumulative GPA published <= cutoff (blank if first term or late result).", ("dec", 0, 100)),
        ("prior_last_sgpa", "Opt.", "Decimal", ">= 0", "Previous term SGPA published <= cutoff (blank if unavailable).", ("dec", 0, 100)),
        ("prior_active_backlogs", "Opt.", "Integer", ">= 0", "Active backlogs as-of cutoff (blank only if unrecorded; never fabricate 0).", ("int", 0, 100)),
        ("prior_outcomes_as_of_date", "Opt.", "Date", "YYYY-MM-DD", "Latest publication date included in prior_* values (leakage guard).", ("date",)),
        ("prior_missing_reason", "Yes", "Enum", "dropdown", "Explicit reason when prior_* fields are blank ('none' if complete).", ("enum", "prior_missing_reason")),
    ]

    attendance_cols: list[ColumnDef] = [
        ("anonymous_student_id", "Yes", "FK Token", "dropdown/token", "Must exist on Student_Enrollments.", ("fk", "Student_Enrollments!A")),
        ("offering_code", "Yes", "FK Code", "dropdown/code", "Must exist on Subjects_Offerings & match Student_Enrollments.", ("fk", "Subjects_Offerings!A")),
        ("checkpoint_code", "Opt.", "Enum", "dropdown", "Optional checkpoint label from institution config.", ("enum", "checkpoint_code")),
        ("attendance_scope", "Yes", "Enum", "dropdown", "Physical classroom/lab scope (NEVER online LMS clicks).", ("enum", "attendance_scope")),
        ("period_start_date", "Yes", "Date", "YYYY-MM-DD", "Start date of attendance period.", ("date",)),
        ("as_of_date", "Yes", "Date", "YYYY-MM-DD", "Immutable close date of this attendance snapshot.", ("date",)),
        ("classes_conducted", "Cond.", "Integer", ">= 0", "Classes held up to as_of_date (leave blank if missing — do NOT enter 0).", ("int", 0, 1000)),
        ("classes_attended", "Cond.", "Integer", ">= 0", "Classes attended (must be <= classes_conducted).", ("int", 0, 1000)),
        ("classes_approved_leave", "Opt.", "Integer", ">= 0", "Approved/condoned leave count (<= conducted - attended).", ("int", 0, 1000)),
        ("condonation_status", "Yes", "Enum", "dropdown", "raw_pre_condonation (eligible), condoned_adjusted, or unknown.", ("enum", "condonation_status")),
        ("attendance_pct_raw", "Cond.", "Percent", "0.00 - 100.00", "Raw exported attendance % (when counts are unavailable).", ("pct",)),
        ("attendance_data_status", "Yes", "Enum", "dropdown", "Explicit status (recorded, pending_sync, missing_unrecorded, etc.).", ("enum", "attendance_data_status")),
    ]

    marks_cols: list[ColumnDef] = [
        ("anonymous_student_id", "Yes", "FK Token", "dropdown/token", "Must exist on Student_Enrollments.", ("fk", "Student_Enrollments!A")),
        ("offering_code", "Yes", "FK Code", "dropdown/code", "Must match BOTH Student_Enrollments and Assessment_Components.", ("fk", "Subjects_Offerings!A")),
        ("component_code", "Yes", "FK Code", "dropdown/code", "Must exist on Assessment_Components FOR THIS EXACT offering_code.", ("fk", "Assessment_Components!B", "Assistive list only. Downstream ingestion enforces composite FK (offering_code, component_code).")),
        ("attempt_seq", "Yes", "Integer", ">= 1", "Immutable attempt number (1=initial, 2+=makeup/retake).", ("int", 1, 20)),
        ("is_initial_attempt", "Yes", "Boolean", "TRUE / FALSE", "TRUE only when attempt_seq=1 and is_retake=FALSE.", ("bool",)),
        ("is_retake", "Yes", "Boolean", "TRUE / FALSE", "TRUE for makeup/retest attempts (append new row; NEVER overwrite attempt 1!).", ("bool",)),
        ("retake_date", "Cond.", "Date", "YYYY-MM-DD", "Required when is_retake=TRUE.", ("date",)),
        ("raw_score", "Cond.", "Decimal", ">= 0", "Blank unless attempt_status='scored' (NEVER fill 0 for pending/missing!).", ("dec", 0, 1000)),
        ("max_score_at_entry", "Cond.", "Decimal", "> 0", "Positive active max score at entry (leave blank only for ungraded audit).", ("dec", 0.01, 1000)),
        ("attempt_status", "Yes", "Enum", "dropdown", "scored, absent, exempt, pending_grading, not_yet_conducted, missing_unrecorded.", ("enum", "attempt_status")),
        ("submitted_date", "Opt.", "Date", "YYYY-MM-DD", "Student submission date (YYYY-MM-DD).", ("date",)),
        ("graded_date", "Opt.", "Date", "YYYY-MM-DD", "Date mark was recorded/graded (required for active ML cutoff snapshots!).", ("date",)),
    ]

    sub_status_cols: list[ColumnDef] = [
        ("anonymous_student_id", "Yes", "FK Token", "dropdown/token", "Must exist on Student_Enrollments.", ("fk", "Student_Enrollments!A")),
        ("offering_code", "Yes", "FK Code", "dropdown/code", "Must exist on Subjects_Offerings.", ("fk", "Subjects_Offerings!A")),
        ("status", "Yes", "Enum", "dropdown", "Subject enrollment status (AUDIT/COHORT FILTER ONLY — never a feature!).", ("enum", "subject_status")),
        ("effective_date", "Yes", "Date", "YYYY-MM-DD", "Date status took effect.", ("date",)),
        ("reason_code", "Opt.", "Text", "REASON_CODE", "Optional administrative reason code (no PII).", None),
    ]

    sem_status_cols: list[ColumnDef] = [
        ("anonymous_student_id", "Yes", "FK Token", "dropdown/token", "Must exist on Student_Enrollments.", ("fk", "Student_Enrollments!A")),
        ("semester_label", "Yes", "Text", "TERM_LABEL", "Semester/term label.", None),
        ("status", "Yes", "Enum", "dropdown", "Term-wide status (leave, medical break, detention — AUDIT ONLY!).", ("enum", "semester_status")),
        ("effective_date", "Yes", "Date", "YYYY-MM-DD", "Date term status took effect.", ("date",)),
        ("reason_code", "Opt.", "Text", "REASON_CODE", "Optional administrative reason code (no PII).", None),
    ]

    outcomes_cols: list[ColumnDef] = [
        ("anonymous_student_id", "Yes", "FK Token", "dropdown/token", "Must exist on Student_Enrollments.", ("fk", "Student_Enrollments!A")),
        ("offering_code", "Yes", "FK Code", "dropdown/code", "Must exist on Subjects_Offerings.", ("fk", "Subjects_Offerings!A")),
        ("outcome_type", "Yes", "Enum", "dropdown", "initial_regular, revaluation, supplementary, or improvement.", ("enum", "outcome_type")),
        ("outcome_attempt_seq", "Yes", "Integer", ">= 1", "Sequence number within outcome_type.", ("int", 1, 20)),
        ("is_primary_first_sit", "Yes", "Boolean", "TRUE / FALSE", "TRUE at most once per enrollment & only for initial_regular.", ("bool",)),
        ("internal_final_score", "Opt.", "Decimal", ">= 0", "Official final internal score (TARGET-ONLY — never feature!).", ("dec", 0, 1000)),
        ("external_final_score", "Opt.", "Decimal", ">= 0", "Official external/end-term score (TARGET-ONLY — never feature!).", ("dec", 0, 1000)),
        ("grace_marks_added", "Yes", "Decimal", ">= 0", "Grace marks applied (0 if none).", ("dec", 0, 100)),
        ("moderation_adjustment", "Yes", "Decimal", "-100..100", "Moderation delta (0 if none).", ("dec", -100, 100)),
        ("total_score_raw", "Opt.", "Decimal", ">= 0", "Final total raw score.", ("dec", 0, 2000)),
        ("total_score_pct", "Opt.", "Percent", "0.00 - 100.00", "Final total percentage.", ("pct",)),
        ("letter_grade", "Opt.", "Text", "GRADE_LABEL", "Official letter grade per regulation.", None),
        ("grade_point", "Opt.", "Decimal", ">= 0", "Official grade point within regulation scale_max.", ("dec", 0, 100)),
        ("credits_earned", "Yes", "Decimal", ">= 0", "Credits earned (0 if failed).", ("dec", 0, 40)),
        ("result_status", "Yes", "Enum", "dropdown", "Official subject result.", ("enum", "result_status")),
        ("outcome_recorded_date", "Yes", "Date", "YYYY-MM-DD", "Official result publication date (leakage guard).", ("date",)),
    ]

    sheet_defs = [
        ("Subjects_Offerings", _FILL_NAVY, offerings_cols),
        ("Assessment_Components", _FILL_BLUE, components_cols),
        ("Student_Enrollments", _FILL_NAVY, enrollments_cols),
        ("Attendance_Snapshots", _FILL_TEAL, attendance_cols),
        ("Assessment_Marks", _FILL_BLUE, marks_cols),
        ("Enrollment_Status_Audit", _FILL_SLATE, sub_status_cols),
        ("Semester_Status_Audit", _FILL_SLATE, sem_status_cols),
        ("Final_Outcomes_TargetOnly", _FILL_MAROON, outcomes_cols),
    ]

    unique_keys = [
        ("Subjects_Offerings", "UNIQUE(offering_code)", "One row per course offering. internal_weight_pct + external_weight_pct = 100 (0 for audit)."),
        ("Assessment_Components", "UNIQUE(offering_code, component_code)", "FK offering_code -> Subjects_Offerings. is_external_final=TRUE forces weight_within_internal_pct=0."),
        ("Student_Enrollments", "UNIQUE(anonymous_student_id, offering_code)", "FK offering_code -> Subjects_Offerings. Zero attendance or end-of-term status columns allowed here!"),
        ("Attendance_Snapshots", "UNIQUE(anonymous_student_id, offering_code, attendance_scope, as_of_date, condonation_status)", "Composite FK -> Student_Enrollments. Append new rows for new dates/condonation; never overwrite raw_pre_condonation."),
        ("Assessment_Marks", "UNIQUE(anonymous_student_id, offering_code, component_code, attempt_seq)", "Offering-scoped FKs -> Student_Enrollments AND Assessment_Components(offering_code, component_code). Append retakes as attempt_seq >= 2."),
        ("Enrollment_Status_Audit", "Append-only event log (no overwrite)", "Composite FK -> Student_Enrollments. Cohort eligibility / audit ONLY."),
        ("Semester_Status_Audit", "Append-only term event log", "Identifies term-wide leave/medical break/detention via (anonymous_student_id, semester_label)."),
        ("Final_Outcomes_TargetOnly", "UNIQUE(anonymous_student_id, offering_code, outcome_type, outcome_attempt_seq)", "Composite FK -> Student_Enrollments. At most one is_primary_first_sit=TRUE per enrollment."),
    ]
    return meta_rows, sheet_defs, unique_keys


def _semester_template_specs() -> tuple[list[tuple[str, str, str, str, tuple[Any, ...] | None]], list[tuple[str, PatternFill, list[ColumnDef]]], list[tuple[str, str, str]]]:
    meta_rows = [
        ("institution_code", "Yes", "Unique institution identifier (regex ^[A-Z0-9_-]{2,32}$).", "INST_CODE", None),
        ("template_version", "Yes", "Auto-populated template version.", TEMPLATE_VERSION, None),
        ("schema_version", "Yes", "Auto-populated schema specification version.", SCHEMA_VERSION, None),
        ("scale_type", "Yes", "Grading scale category (gpa_10, gpa_4, percentage_100, custom).", "dropdown", ("enum", "scale_type")),
        ("scale_max", "Yes", "Maximum SGPA/CGPA scale value (e.g., 10, 4, 100).", "> 0", ("dec", 0.01, 1000)),
        ("attendance_min_pct_applied", "Opt.", "Minimum attendance % applied under the institution regulation.", "0.00 - 100.00", ("pct",)),
        ("source_subject_batch_ref", "Opt.", "Ingestion batch ref of Subject_Level workbook if derived.", "BATCH_REF", None),
        ("derivation_mode", "Yes", "computed_from_subject_sheet (preferred) or institution_supplied.", "dropdown", ("enum", "derivation_mode")),
        ("deidentification_version", "Yes", "Version of institutional anonymization script/salt used.", "DEID_V1", None),
        ("ethics_approval_ref", "Opt.", "Institutional ethics / DPDP approval reference ID.", "ETHICS_REF", None),
        ("notes", "Opt.", "Optional export notes (never include personal student information).", "free text", None),
    ]

    snap_cols: list[ColumnDef] = [
        ("anonymous_student_id", "Yes", "Token", "ANON_TOKEN", "Pseudonymized ID only (^[A-Za-z0-9_-]{4,64}$). NEVER raw roll no/name.", None),
        ("semester_label", "Yes", "Text", "TERM_LABEL", "Semester/term label (part of unique key).", None),
        ("cutoff_checkpoint_code", "Yes", "Enum", "dropdown", "Checkpoint code (part of unique key).", ("enum", "checkpoint_code")),
        ("cutoff_date", "Yes", "Date", "YYYY-MM-DD", "Exact cutoff date for all aggregated inputs.", ("date",)),
        ("programme_code", "Yes", "Code", "PROG_CODE", "Programme code as-of term start.", None),
        ("department_code", "Yes", "Code", "DEPT_CODE", "Department code as-of term start.", None),
        ("batch_code", "Yes", "Code", "BATCH_CODE", "Admission cohort code.", None),
        ("regulation_code", "Yes", "Code", "REG_CODE", "Regulation code governing this term.", None),
        ("program_semester_number", "Yes", "Integer", ">= 1", "Student's cumulative term index (e.g., 1..N).", ("int", 1, 20)),
        ("entry_type", "Yes", "Enum", "dropdown", "Admission entry mode.", ("enum", "entry_type")),
        ("gap_semesters_count", "Yes", "Integer", ">= 0", "Gap/break terms prior to this term (0 if continuous).", ("int", 0, 20)),
        ("registered_subject_count", "Yes", "Integer", ">= 1", "Total subjects registered at term start.", ("int", 1, 30)),
        ("registered_credits", "Yes", "Decimal", ">= 0", "Total credits registered at term start.", ("dec", 0, 100)),
        ("theory_subject_count", "Opt.", "Integer", ">= 0", "Theory subjects registered.", ("int", 0, 30)),
        ("lab_subject_count", "Opt.", "Integer", ">= 0", "Lab subjects registered.", ("int", 0, 30)),
        ("backlog_repeat_subject_count", "Opt.", "Integer", ">= 0", "Backlog/repeat subjects registered this term.", ("int", 0, 30)),
        ("backlog_repeat_credits", "Opt.", "Decimal", ">= 0", "Credits from backlog/repeat subjects.", ("dec", 0, 100)),
        ("prior_completed_semesters", "Yes", "Integer", ">= 0", "Completed prior terms (0 for first-term entrants).", ("int", 0, 20)),
        ("prior_sgpa_last_term", "Opt.", "Decimal", ">= 0", "Prior term SGPA published <= cutoff_date.", ("dec", 0, 100)),
        ("prior_cgpa", "Opt.", "Decimal", ">= 0", "Cumulative GPA published <= cutoff_date.", ("dec", 0, 100)),
        ("prior_active_backlogs", "Opt.", "Integer", ">= 0", "Active backlogs as-of cutoff_date.", ("int", 0, 100)),
        ("prior_total_failed_attempts", "Opt.", "Integer", ">= 0", "Total failed attempts as-of cutoff_date.", ("int", 0, 200)),
        ("prior_outcomes_as_of_date", "Opt.", "Date", "YYYY-MM-DD", "Latest prior outcome date included (leakage guard).", ("date",)),
        ("prior_missing_reason", "Yes", "Enum", "dropdown", "Explicit reason if prior_* fields are blank.", ("enum", "prior_missing_reason")),
        ("mean_subject_attendance_pct", "Opt.", "Percent", "0.00 - 100.00", "Mean raw classroom attendance across subjects <= cutoff_date.", ("pct",)),
        ("min_subject_attendance_pct", "Opt.", "Percent", "0.00 - 100.00", "Lowest raw subject attendance <= cutoff_date.", ("pct",)),
        ("credit_weighted_attendance_pct", "Opt.", "Percent", "0.00 - 100.00", "Credit-weighted raw attendance <= cutoff_date.", ("pct",)),
        ("subjects_below_attendance_min_count", "Opt.", "Integer", ">= 0", "Subjects below attendance eligibility threshold.", ("int", 0, 30)),
        ("subjects_below_condonation_min_count", "Opt.", "Integer", ">= 0", "Subjects below condonation band minimum.", ("int", 0, 30)),
        ("subjects_missing_attendance_count", "Opt.", "Integer", ">= 0", "Subjects missing raw attendance at cutoff.", ("int", 0, 30)),
        ("mean_internal_pct_conducted", "Opt.", "Percent", "0.00 - 100.00", "Mean internal % over conducted components <= cutoff_date.", ("pct",)),
        ("credit_weighted_internal_pct_conducted", "Opt.", "Percent", "0.00 - 100.00", "Credit-weighted internal % <= cutoff_date.", ("pct",)),
        ("min_subject_internal_pct", "Opt.", "Percent", "0.00 - 100.00", "Lowest subject internal % <= cutoff_date.", ("pct",)),
        ("std_subject_internal_pct", "Opt.", "Decimal", ">= 0", "Std dev of subject internal % (blank if <2 subjects).", ("dec", 0, 100)),
        ("total_components_due_to_cutoff", "Opt.", "Integer", ">= 0", "Non-external components due <= cutoff (excl. exempt).", ("int", 0, 200)),
        ("total_components_scored_to_cutoff", "Opt.", "Integer", ">= 0", "Components scored <= cutoff.", ("int", 0, 200)),
        ("total_components_absent_to_cutoff", "Opt.", "Integer", ">= 0", "Components marked absent <= cutoff.", ("int", 0, 200)),
        ("total_components_pending_to_cutoff", "Opt.", "Integer", ">= 0", "Components pending grading <= cutoff.", ("int", 0, 200)),
        ("total_components_exempt_to_cutoff", "Opt.", "Integer", ">= 0", "Components marked exempt <= cutoff (excluded from completion denom).", ("int", 0, 200)),
        ("mean_lab_pct_conducted", "Opt.", "Percent", "0.00 - 100.00", "Mean lab internal % conducted <= cutoff.", ("pct",)),
        ("mean_theory_pct_conducted", "Opt.", "Percent", "0.00 - 100.00", "Mean theory internal % conducted <= cutoff.", ("pct",)),
        ("data_completeness_tier", "Yes", "Enum", "dropdown", "complete, partial_missing_optional, or limited_missing_core.", ("enum", "data_completeness_tier")),
        ("missing_data_notes", "Opt.", "Text", "free text", "Optional notes explaining missingness (no PII).", None),
    ]

    sem_status_cols: list[ColumnDef] = [
        ("anonymous_student_id", "Yes", "FK Token", "dropdown/token", "Must exist on Semester_Snapshot_Inputs.", ("fk", "Semester_Snapshot_Inputs!A")),
        ("semester_label", "Yes", "Text", "TERM_LABEL", "Semester/term label.", None),
        ("status", "Yes", "Enum", "dropdown", "Term-wide status (AUDIT/COHORT FILTER ONLY — never feature!).", ("enum", "semester_status")),
        ("effective_date", "Yes", "Date", "YYYY-MM-DD", "Date status took effect.", ("date",)),
        ("reason_code", "Opt.", "Text", "REASON_CODE", "Optional administrative reason code (no PII).", None),
    ]

    outcomes_cols: list[ColumnDef] = [
        ("anonymous_student_id", "Yes", "FK Token", "dropdown/token", "Must exist on Semester_Snapshot_Inputs.", ("fk", "Semester_Snapshot_Inputs!A")),
        ("semester_label", "Yes", "Text", "TERM_LABEL", "Semester/term label.", None),
        ("outcome_revision_seq", "Yes", "Integer", ">= 1", "Immutable revision number (1=initial declaration).", ("int", 1, 50)),
        ("outcome_event_type", "Yes", "Enum", "dropdown", "initial_declaration, revaluation, post_supplementary, correction.", ("enum", "outcome_event_type")),
        ("is_initial_declaration", "Yes", "Boolean", "TRUE / FALSE", "TRUE only for rev 1 & initial_declaration.", ("bool",)),
        ("sgpa", "Opt.", "Decimal", "0..scale_max", "Official semester GPA (TARGET-ONLY).", ("dec", 0, 100)),
        ("cgpa_after_term", "Opt.", "Decimal", "0..scale_max", "Official cumulative GPA after term.", ("dec", 0, 100)),
        ("credits_registered", "Yes", "Decimal", ">= 0", "Total credits registered.", ("dec", 0, 100)),
        ("credits_earned", "Yes", "Decimal", ">= 0", "Total credits earned (<= credits_registered).", ("dec", 0, 100)),
        ("subjects_passed", "Yes", "Integer", ">= 0", "Subjects passed in term.", ("int", 0, 30)),
        ("subjects_failed", "Yes", "Integer", ">= 0", "Subjects failed in term.", ("int", 0, 30)),
        ("new_backlogs_count", "Yes", "Integer", ">= 0", "New backlogs incurred in term.", ("int", 0, 30)),
        ("cumulative_backlogs_after_term", "Yes", "Integer", ">= 0", "Cumulative unresolved backlogs after term.", ("int", 0, 200)),
        ("semester_result_status", "Yes", "Enum", "dropdown", "Official semester progression result.", ("enum", "semester_result_status")),
        ("detention_reason", "Opt.", "Enum", "dropdown", "Optional detention cause.", ("enum", "detention_reason")),
        ("outcome_recorded_date", "Yes", "Date", "YYYY-MM-DD", "Official declaration date (gates future prior_* features!).", ("date",)),
    ]

    sheet_defs = [
        ("Semester_Snapshot_Inputs", _FILL_TEAL, snap_cols),
        ("Semester_Status_Audit", _FILL_SLATE, sem_status_cols),
        ("Final_Semester_Outcomes", _FILL_MAROON, outcomes_cols),
    ]

    unique_keys = [
        ("Semester_Snapshot_Inputs", "UNIQUE(anonymous_student_id, semester_label, cutoff_checkpoint_code)", "Zero end-of-term outcomes or same-semester final subject results allowed!"),
        ("Semester_Status_Audit", "Append-only term event log", "FK -> Semester_Snapshot_Inputs(anonymous_student_id, semester_label). Audit/cohort filter only."),
        ("Final_Semester_Outcomes", "UNIQUE(anonymous_student_id, semester_label, outcome_revision_seq)", "Keep initial declaration (rev=1) permanently; append reval/supplementary updates as rev>=2."),
    ]
    return meta_rows, sheet_defs, unique_keys


def generate_subject_template(out_path: Path, config: dict[str, Any] | None = None) -> Path:
    allowed = _extract_allowed_values(config)
    wb = _init_workbook(f"Subject-Level Historical Academic Data Template (v{TEMPLATE_VERSION})")
    meta_rows, sheet_defs, unique_keys = _subject_template_specs()
    overview = [
        ("Template / Schema", f"Subject_Level_Historical_Template_v{TEMPLATE_VERSION}.xlsx  |  Template v{TEMPLATE_VERSION}  |  Schema {SCHEMA_VERSION}"),
        ("How to use", "Fill Metadata first, then Subjects_Offerings, Assessment_Components, Student_Enrollments, Attendance_Snapshots, Assessment_Marks, audit logs, and Final_Outcomes_TargetOnly. Do NOT modify Row 1 headers."),
        ("Privacy Warning", "Use pseudonymized anonymous_student_id tokens ONLY. NEVER enter student names, roll numbers, phone numbers, emails, photos, or government IDs."),
        ("Missing Values Warning", "Leave unavailable optional marks/attendance BLANK and record the explicit status enum. NEVER fill 0 for pending, missing, or not-yet-conducted records."),
        ("Separation Rule", "Keep Assessment_Marks (in-progress attempts), Attendance_Snapshots (classroom/lab only — NEVER LMS clicks), Status Audits, and Final_Outcomes_TargetOnly strictly on their own sheets."),
        ("No Fabricated Rows", "This template ships EMPTY on purpose. Do not keep dummy/example rows in real uploads."),
        ("Cross-Sheet Checks", "Dropdowns assist single-column lookups (offering_code, anonymous_student_id, component_code). Downstream ingestion additionally enforces composite offering-scoped FKs: (offering_code, component_code) and (anonymous_student_id, offering_code)."),
    ]
    _build_instructions_sheet(
        wb,
        f"Engineering College Subject-Level Historical Data Template (v{TEMPLATE_VERSION})",
        overview,
        unique_keys,
        [(s, cols) for s, _, cols in sheet_defs],
    )
    lookup_refs = _build_allowed_values_sheet(wb, allowed)
    prefill = {
        "template_version": TEMPLATE_VERSION,
        "schema_version": SCHEMA_VERSION,
        "missing_graded_at_policy": "exclude_from_cutoff_snapshot",
    }
    if config:
        prefill["institution_code"] = (config.get("institution") or {}).get("institution_code")
        prefill["regulation_code"] = (config.get("academic_regulation") or {}).get("regulation_code")
    _build_metadata_sheet(wb, meta_rows, lookup_refs, prefill)
    for s_name, fill, cols in sheet_defs:
        _build_data_sheet(wb, s_name, fill, cols, lookup_refs)
    # Keep _AllowedValues as the final hidden sheet
    wb.move_sheet("_AllowedValues", offset=len(wb.sheetnames))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    _normalize_xlsx_reproducibility(out_path)
    return out_path


def generate_semester_template(out_path: Path, config: dict[str, Any] | None = None) -> Path:
    allowed = _extract_allowed_values(config)
    wb = _init_workbook(f"Semester-Level Historical Academic Data Template (v{TEMPLATE_VERSION})")
    meta_rows, sheet_defs, unique_keys = _semester_template_specs()
    overview = [
        ("Template / Schema", f"Semester_Level_Historical_Template_v{TEMPLATE_VERSION}.xlsx  |  Template v{TEMPLATE_VERSION}  |  Schema {SCHEMA_VERSION}"),
        ("How to use", "Fill Metadata first, then Semester_Snapshot_Inputs (point-in-time aggregates <= cutoff_date), Semester_Status_Audit, and Final_Semester_Outcomes. Prefer deriving snapshots programmatically from the Subject-Level workbook when available."),
        ("Privacy Warning", "Use pseudonymized anonymous_student_id tokens ONLY. NEVER enter student names, roll numbers, phone numbers, emails, photos, or government IDs."),
        ("Missing Values Warning", "Leave unavailable fields BLANK (e.g., first-semester students have blank prior_sgpa/prior_cgpa) and set prior_missing_reason explicitly. NEVER substitute fake zeros."),
        ("Separation Rule", "NEVER include same-semester final subject outcomes inside Semester_Snapshot_Inputs, and NEVER mix end-of-term outcomes or status audits onto the feature sheet."),
        ("No Fabricated Rows", "This template ships EMPTY on purpose. No sample student records are included."),
        ("Institution Rules", "No Vignan-specific or JNTU-specific grading/attendance thresholds are hardcoded. Declare scale_type, scale_max, and attendance_min_pct_applied in Metadata."),
    ]
    _build_instructions_sheet(
        wb,
        f"Engineering College Semester-Level Historical Data Template (v{TEMPLATE_VERSION})",
        overview,
        unique_keys,
        [(s, cols) for s, _, cols in sheet_defs],
    )
    lookup_refs = _build_allowed_values_sheet(wb, allowed)
    prefill = {
        "template_version": TEMPLATE_VERSION,
        "schema_version": SCHEMA_VERSION,
        "derivation_mode": "computed_from_subject_sheet",
    }
    if config:
        prefill["institution_code"] = (config.get("institution") or {}).get("institution_code")
        gs = config.get("grading_system") or {}
        if gs.get("scale_type"):
            prefill["scale_type"] = gs["scale_type"]
        if gs.get("scale_max") is not None:
            prefill["scale_max"] = gs["scale_max"]
        ap = config.get("attendance_policy") or {}
        if ap.get("minimum_pct_for_eligibility") is not None:
            prefill["attendance_min_pct_applied"] = ap["minimum_pct_for_eligibility"]
    _build_metadata_sheet(wb, meta_rows, lookup_refs, prefill)
    for s_name, fill, cols in sheet_defs:
        _build_data_sheet(wb, s_name, fill, cols, lookup_refs)
    wb.move_sheet("_AllowedValues", offset=len(wb.sheetnames))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    _normalize_xlsx_reproducibility(out_path)
    return out_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=f"Generate empty v{TEMPLATE_VERSION} Engineering College Excel templates.")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="Output directory for generated .xlsx templates.")
    parser.add_argument("--config", type=Path, default=None, help="Optional institution config JSON (validated before populating dropdowns).")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    config: dict[str, Any] | None = None
    if args.config is not None:
        raw = json.loads(args.config.read_text(encoding="utf-8"))
        res = validate_institution_config(raw)
        if not res.is_valid:
            codes = ", ".join(e.code for e in res.errors[:10])
            raise SystemExit(f"Config validation failed ({len(res.errors)} error(s)): {codes}")
        config = raw

    sub_path = generate_subject_template(args.out_dir / f"Subject_Level_Historical_Template_v{TEMPLATE_VERSION}.xlsx", config=config)
    sem_path = generate_semester_template(args.out_dir / f"Semester_Level_Historical_Template_v{TEMPLATE_VERSION}.xlsx", config=config)
    print(f"Generated: {sub_path}")
    print(f"Generated: {sem_path}")


if __name__ == "__main__":
    main()

