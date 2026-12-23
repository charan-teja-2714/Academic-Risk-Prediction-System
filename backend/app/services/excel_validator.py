"""Multi-rule Excel validator built on Pandas and openpyxl.

Validates:
1. File type (.xlsx), size limit, and workbook readability
2. Required & optional columns (with alias resolution and manual overrides)
3. Duplicate student IDs (exact trimmed, case-insensitive)
4. Missing values (blocking for student_id/required metadata; configurable warning/error for features)
5. Invalid / non-numeric / out-of-range scores and integer constraints
6. Attendance ranges against configurable schema bounds
"""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

import openpyxl
import pandas as pd

MAX_ISSUES_RETURNED = 200
MAX_PREVIEW_ROWS = 12


def _normalize_header(header: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", header.strip().lower()).strip("_")


def _is_blank(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, float) and math.isnan(val):
        return True
    if isinstance(val, str) and val.strip() == "":
        return True
    return False


def _scale_to_model(
    value: float | None,
    raw_min: float | None,
    raw_max: float | None,
    model_min: float | None,
    model_max: float | None,
) -> float | None:
    if value is None:
        return None
    if None in (raw_min, raw_max, model_min, model_max):
        return float(value)
    if raw_max == raw_min:
        return float(model_min)
    if raw_min == model_min and raw_max == model_max:
        return float(value)
    ratio = (float(value) - float(raw_min)) / (float(raw_max) - float(raw_min))
    return float(model_min) + ratio * (float(model_max) - float(model_min))


def _resolve_columns(
    headers: list[str],
    schema_columns: list[dict[str, Any]],
    column_overrides: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, str], list[str]]:
    """Map canonical schema columns to actual Excel column headers."""
    overrides = column_overrides or {}
    norm_to_header: dict[str, str] = {}
    for h in headers:
        norm_to_header.setdefault(_normalize_header(h), h)

    header_set = set(headers)
    mappings: list[dict[str, Any]] = []
    canonical_to_header: dict[str, str] = {}
    used_headers: set[str] = set()

    for col in schema_columns:
        cname = col["name"]
        matched: str | None = None
        match_type = "missing"

        # 1. Explicit faculty override takes highest precedence
        override_hdr = overrides.get(cname)
        if override_hdr and override_hdr in header_set and override_hdr not in used_headers:
            matched = override_hdr
            match_type = "override"
        else:
            # 2. Exact match (case-insensitive / whitespace-trimmed)
            canon_norm = _normalize_header(cname)
            if canon_norm in norm_to_header and norm_to_header[canon_norm] not in used_headers:
                matched = norm_to_header[canon_norm]
                match_type = "exact"
            else:
                # 3. Configured alias match
                for alias in col.get("aliases", []):
                    alias_norm = _normalize_header(alias)
                    candidate = norm_to_header.get(alias_norm)
                    if candidate and candidate not in used_headers:
                        matched = candidate
                        match_type = "alias"
                        break

        if matched is not None:
            used_headers.add(matched)
            canonical_to_header[cname] = matched

        raw_range = None
        scale_conversion = None
        if col.get("role") == "feature" and col.get("min_value") is not None and col.get("max_value") is not None:
            raw_range = f"{col['min_value']:g}–{col['max_value']:g}"
            m_min, m_max = col.get("model_min"), col.get("model_max")
            if m_min is not None and m_max is not None and (m_min != col["min_value"] or m_max != col["max_value"]):
                scale_conversion = f"{col['min_value']:g}–{col['max_value']:g} → {m_min:g}–{m_max:g}"

        mappings.append(
            {
                "canonical_name": cname,
                "display_name": col.get("display_name", cname),
                "role": col.get("role", "feature"),
                "required": bool(col.get("required", False)),
                "matched_header": matched,
                "match_type": match_type,
                "raw_range": raw_range,
                "scale_conversion": scale_conversion,
            }
        )

    extra_columns = [h for h in headers if h not in used_headers]
    return mappings, canonical_to_header, extra_columns


def _make_check(
    check_name: str,
    rule_code: str,
    issues: list[dict[str, Any]],
    pass_msg: str,
) -> dict[str, Any]:
    errors = [i for i in issues if i["severity"] == "error"]
    warnings = [i for i in issues if i["severity"] == "warning"]
    if errors:
        status = "failed"
        summary = f"{len(errors)} blocking issue(s) found."
        if warnings:
            summary += f" ({len(warnings)} warning(s))"
        count = len(errors) + len(warnings)
    elif warnings:
        status = "warning"
        summary = f"{len(warnings)} warning(s) found (non-blocking)."
        count = len(warnings)
    else:
        status = "passed"
        summary = pass_msg
        count = 0
    return {
        "check_name": check_name,
        "rule_code": rule_code,
        "status": status,
        "issue_count": count,
        "summary": summary,
    }


def _empty_failed_report(
    filename: str,
    file_size_bytes: int,
    schema: dict[str, Any],
    error_rule: str,
    error_message: str,
) -> dict[str, Any]:
    issue = {
        "severity": "error",
        "rule": error_rule,
        "column": None,
        "row": None,
        "student_id": None,
        "value": None,
        "message": error_message,
    }
    checks = [
        _make_check("File Type & Integrity", "FILE_FORMAT", [issue], ""),
        {"check_name": "Required Columns", "rule_code": "REQUIRED_COLUMNS", "status": "warning", "issue_count": 0, "summary": "Skipped until valid Excel file is provided."},
        {"check_name": "Duplicate Student IDs", "rule_code": "DUPLICATE_ID", "status": "warning", "issue_count": 0, "summary": "Skipped until valid Excel file is provided."},
        {"check_name": "Missing Values", "rule_code": "MISSING_VALUE", "status": "warning", "issue_count": 0, "summary": "Skipped until valid Excel file is provided."},
        {"check_name": "Score & Numeric Validity", "rule_code": "INVALID_SCORE", "status": "warning", "issue_count": 0, "summary": "Skipped until valid Excel file is provided."},
        {"check_name": "Attendance Range", "rule_code": "ATTENDANCE_RANGE", "status": "warning", "issue_count": 0, "summary": "Skipped until valid Excel file is provided."},
    ]
    return {
        "filename": filename,
        "file_size_bytes": file_size_bytes,
        "available_sheets": [],
        "selected_sheet": None,
        "total_rows": 0,
        "valid_row_count": 0,
        "rows_with_errors": 0,
        "rows_with_warnings": 0,
        "error_count": 1,
        "warning_count": 0,
        "can_process": False,
        "status": "invalid",
        "checks": checks,
        "column_mappings": [],
        "available_headers": [],
        "extra_columns": [],
        "scale_conversions": [],
        "issues": [issue],
        "issues_truncated": False,
        "preview_rows": [],
        "schema_version": schema.get("schema_version", "1.0.0"),
    }


def validate_excel_file(
    file_path: Path,
    original_filename: str,
    schema: dict[str, Any],
    sheet_name: str | None = None,
    column_overrides: dict[str, str] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Validate an uploaded Excel file against the configurable academic schema.

    Returns (validation_report_dict, parsed_records_for_inference).
    `parsed_records_for_inference` is populated ONLY when `validation_report["can_process"]` is True.
    """
    file_size = file_path.stat().st_size if file_path.exists() else 0
    allowed_exts = [ext.lower() for ext in schema.get("allowed_extensions", [".xlsx"])]
    ext = Path(original_filename).suffix.lower()

    # 1. File Type Check
    if ext not in allowed_exts:
        hint = ""
        if ext == ".xls":
            hint = " Legacy binary .xls files are not supported by openpyxl — please re-save as .xlsx."
        elif ext == ".csv":
            hint = " Please convert the CSV file to Excel (.xlsx) format before uploading."
        return (
            _empty_failed_report(
                original_filename,
                file_size,
                schema,
                "FILE_FORMAT",
                f"Unsupported file type '{ext or 'unknown'}'. Allowed format(s): {', '.join(allowed_exts)}.{hint}",
            ),
            [],
        )

    # 2. File Size Check
    max_bytes = int(schema.get("max_file_size_mb", 10)) * 1024 * 1024
    if file_size == 0:
        return (
            _empty_failed_report(original_filename, 0, schema, "FILE_EMPTY", "The uploaded Excel file is empty (0 bytes)."),
            [],
        )
    if file_size > max_bytes:
        return (
            _empty_failed_report(
                original_filename,
                file_size,
                schema,
                "FILE_SIZE",
                f"File size ({file_size / (1024 * 1024):.2f} MB) exceeds the {schema.get('max_file_size_mb', 10)} MB limit.",
            ),
            [],
        )

    # 3. Workbook Readability Check
    try:
        wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        available_sheets = list(wb.sheetnames)
        wb.close()
    except Exception as exc:
        return (
            _empty_failed_report(
                original_filename,
                file_size,
                schema,
                "FILE_CORRUPT",
                f"Could not read Excel workbook. Ensure it is a valid, unencrypted .xlsx file ({exc}).",
            ),
            [],
        )

    if not available_sheets:
        return (
            _empty_failed_report(original_filename, file_size, schema, "FILE_EMPTY", "The workbook contains no worksheets."),
            [],
        )

    selected_sheet = sheet_name if sheet_name and sheet_name in available_sheets else available_sheets[0]

    try:
        df = pd.read_excel(file_path, sheet_name=selected_sheet, engine="openpyxl", dtype=object)
    except Exception as exc:
        return (
            _empty_failed_report(
                original_filename,
                file_size,
                schema,
                "FILE_READ_ERROR",
                f"Failed to parse sheet '{selected_sheet}': {exc}",
            ),
            [],
        )

    # Drop completely empty trailing rows and unnamed empty columns
    df = df.dropna(how="all").reset_index(drop=True)
    headers = [str(c).strip() for c in df.columns if not (str(c).startswith("Unnamed:") and df[c].isna().all())]
    df.columns = [str(c).strip() for c in df.columns]
    df = df[headers]

    if df.empty or not headers:
        return (
            _empty_failed_report(
                original_filename,
                file_size,
                schema,
                "FILE_EMPTY",
                f"Worksheet '{selected_sheet}' has no student rows or header columns.",
            ),
            [],
        )

    schema_columns = schema.get("columns", [])
    mappings, canonical_to_header, extra_columns = _resolve_columns(
        headers, schema_columns, column_overrides=column_overrides
    )
    scale_conversions = [
        f"{m['display_name']}: {m['scale_conversion']}"
        for m in mappings
        if m.get("scale_conversion")
    ]

    file_issues: list[dict[str, Any]] = []
    col_issues: list[dict[str, Any]] = []
    dup_issues: list[dict[str, Any]] = []
    missing_issues: list[dict[str, Any]] = []
    score_issues: list[dict[str, Any]] = []
    attendance_issues: list[dict[str, Any]] = []

    row_error_set: set[int] = set()
    row_warning_set: set[int] = set()

    # Check required vs optional column presence
    for m in mappings:
        if m["matched_header"] is None:
            if m["required"]:
                col_issues.append(
                    {
                        "severity": "error",
                        "rule": "REQUIRED_COLUMNS",
                        "column": m["canonical_name"],
                        "row": None,
                        "student_id": None,
                        "value": None,
                        "message": f"Required column '{m['display_name']}' ({m['canonical_name']}) is missing. Map it manually or add it to the Excel file.",
                    }
                )
            elif m["role"] == "feature":
                col_issues.append(
                    {
                        "severity": "warning",
                        "rule": "OPTIONAL_COLUMN_MISSING",
                        "column": m["canonical_name"],
                        "row": None,
                        "student_id": None,
                        "value": None,
                        "message": f"Optional feature column '{m['display_name']}' not found; training median imputation will be applied.",
                    }
                )

    allow_imputation = bool(schema.get("allow_imputation_for_missing_features", True))
    max_missing_pct = float(schema.get("max_missing_required_pct_warning", 20.0))

    # Row-level inspection
    total_rows = len(df)
    seen_ids: dict[str, list[int]] = {}
    parsed_records: list[dict[str, Any]] = []

    # Pre-check missing percentage for required feature columns
    missing_pct_by_col: dict[str, float] = {}
    for col in schema_columns:
        cname = col["name"]
        hdr = canonical_to_header.get(cname)
        if hdr is not None and col.get("role") == "feature":
            miss_cnt = sum(1 for v in df[hdr].tolist() if _is_blank(v))
            missing_pct_by_col[cname] = (miss_cnt / total_rows) * 100.0 if total_rows else 0.0

    # First pass for duplicate student_id tracking
    id_hdr = canonical_to_header.get("student_id")
    if id_hdr is not None:
        for idx in range(total_rows):
            excel_row = idx + 2
            raw_id = df.at[idx, id_hdr]
            if _is_blank(raw_id):
                missing_issues.append(
                    {
                        "severity": "error",
                        "rule": "MISSING_VALUE",
                        "column": "student_id",
                        "row": excel_row,
                        "student_id": None,
                        "value": None,
                        "message": f"Row {excel_row}: Missing required Student ID.",
                    }
                )
                row_error_set.add(excel_row)
            else:
                norm_id = str(raw_id).strip().upper()
                # Clean float-like integer IDs such as 1001.0 from Excel
                if isinstance(raw_id, float) and raw_id.is_integer():
                    norm_id = str(int(raw_id))
                seen_ids.setdefault(norm_id, []).append(excel_row)

        for norm_id, rows in seen_ids.items():
            if len(rows) > 1:
                for r in rows:
                    dup_issues.append(
                        {
                            "severity": "error",
                            "rule": "DUPLICATE_ID",
                            "column": "student_id",
                            "row": r,
                            "student_id": norm_id,
                            "value": norm_id,
                            "message": f"Row {r}: Duplicate Student ID '{norm_id}' also appears in row(s) {', '.join(str(x) for x in rows if x != r)}.",
                        }
                    )
                    row_error_set.add(r)

    # Row-by-row feature and metadata extraction
    for idx in range(total_rows):
        excel_row = idx + 2
        sid_display: str | None = None
        if id_hdr is not None and not _is_blank(df.at[idx, id_hdr]):
            raw_id = df.at[idx, id_hdr]
            sid_display = str(int(raw_id)) if isinstance(raw_id, float) and raw_id.is_integer() else str(raw_id).strip()

        record: dict[str, Any] = {
            "excel_row": excel_row,
            "student_id": sid_display,
            "student_name": None,
            "program": None,
            "semester": None,
            "section": None,
            "raw_features": {},
            "normalized_features": {},
            "imputed_fields": [],
        }

        for col in schema_columns:
            cname = col["name"]
            role = col.get("role", "feature")
            hdr = canonical_to_header.get(cname)

            if role == "identifier":
                continue

            if role == "metadata":
                if hdr is None:
                    record[cname] = None
                    continue
                raw_val = df.at[idx, hdr]
                if _is_blank(raw_val):
                    if col.get("required"):
                        missing_issues.append(
                            {
                                "severity": "error",
                                "rule": "MISSING_VALUE",
                                "column": cname,
                                "row": excel_row,
                                "student_id": sid_display,
                                "value": None,
                                "message": f"Row {excel_row}: Missing required field '{col.get('display_name', cname)}'.",
                            }
                        )
                        row_error_set.add(excel_row)
                    record[cname] = None
                else:
                    if isinstance(raw_val, float) and raw_val.is_integer():
                        record[cname] = str(int(raw_val))
                    else:
                        record[cname] = str(raw_val).strip()
                continue

            # Role == feature
            if hdr is None:
                record["raw_features"][cname] = None
                record["normalized_features"][cname] = None
                if not col.get("required"):
                    record["imputed_fields"].append(cname)
                continue

            raw_val = df.at[idx, hdr]
            if _is_blank(raw_val):
                record["raw_features"][cname] = None
                record["normalized_features"][cname] = None
                record["imputed_fields"].append(cname)
                is_req = bool(col.get("required", False))
                miss_pct = missing_pct_by_col.get(cname, 0.0)
                if is_req and (not allow_imputation or miss_pct > max_missing_pct):
                    missing_issues.append(
                        {
                            "severity": "error",
                            "rule": "MISSING_VALUE",
                            "column": cname,
                            "row": excel_row,
                            "student_id": sid_display,
                            "value": None,
                            "message": f"Row {excel_row}: Missing required feature '{col.get('display_name', cname)}' ({miss_pct:.1f}% missing in column).",
                        }
                    )
                    row_error_set.add(excel_row)
                else:
                    missing_issues.append(
                        {
                            "severity": "warning",
                            "rule": "MISSING_VALUE",
                            "column": cname,
                            "row": excel_row,
                            "student_id": sid_display,
                            "value": None,
                            "message": f"Row {excel_row}: Blank '{col.get('display_name', cname)}' will be imputed with the model's training median.",
                        }
                    )
                    row_warning_set.add(excel_row)
                continue

            # Attempt strict numeric parsing (reject booleans and non-numeric strings)
            num_val: float | None = None
            if isinstance(raw_val, bool):
                num_val = None
            elif isinstance(raw_val, (int, float)):
                if math.isfinite(float(raw_val)):
                    num_val = float(raw_val)
            else:
                text = str(raw_val).strip().replace("%", "")
                try:
                    parsed = float(text)
                    if math.isfinite(parsed):
                        num_val = parsed
                except ValueError:
                    num_val = None

            target_list = attendance_issues if col.get("is_attendance") else score_issues
            rule_code = "ATTENDANCE_RANGE" if col.get("is_attendance") else "INVALID_SCORE"

            if num_val is None:
                target_list.append(
                    {
                        "severity": "error",
                        "rule": rule_code,
                        "column": cname,
                        "row": excel_row,
                        "student_id": sid_display,
                        "value": str(raw_val),
                        "message": f"Row {excel_row}: Invalid non-numeric value '{raw_val}' in '{col.get('display_name', cname)}'.",
                    }
                )
                row_error_set.add(excel_row)
                continue

            if col.get("integer_only") and not num_val.is_integer():
                target_list.append(
                    {
                        "severity": "error",
                        "rule": "INVALID_INTEGER",
                        "column": cname,
                        "row": excel_row,
                        "student_id": sid_display,
                        "value": str(raw_val),
                        "message": f"Row {excel_row}: '{col.get('display_name', cname)}' must be a whole integer (got {raw_val}).",
                    }
                )
                row_error_set.add(excel_row)
                continue

            min_v = col.get("min_value")
            max_v = col.get("max_value")
            if (min_v is not None and num_val < float(min_v)) or (max_v is not None and num_val > float(max_v)):
                target_list.append(
                    {
                        "severity": "error",
                        "rule": rule_code,
                        "column": cname,
                        "row": excel_row,
                        "student_id": sid_display,
                        "value": str(raw_val),
                        "message": (
                            f"Row {excel_row}: '{col.get('display_name', cname)}' value {num_val:g} "
                            f"is outside allowed range [{min_v:g}, {max_v:g}]."
                        ),
                    }
                )
                row_error_set.add(excel_row)
                continue

            record["raw_features"][cname] = round(num_val, 4)
            scaled = _scale_to_model(
                num_val,
                min_v,
                max_v,
                col.get("model_min"),
                col.get("model_max"),
            )
            record["normalized_features"][cname] = round(scaled, 4) if scaled is not None else None

        parsed_records.append(record)

    all_issues = file_issues + col_issues + dup_issues + missing_issues + score_issues + attendance_issues
    error_count = sum(1 for i in all_issues if i["severity"] == "error")
    warning_count = sum(1 for i in all_issues if i["severity"] == "warning")
    can_process = error_count == 0

    checks = [
        _make_check("File Type & Integrity", "FILE_FORMAT", file_issues, f"Valid .xlsx workbook ({selected_sheet}, {total_rows} rows)."),
        _make_check("Required Columns", "REQUIRED_COLUMNS", col_issues, "All required schema columns matched."),
        _make_check("Duplicate Student IDs", "DUPLICATE_ID", dup_issues, "All student IDs are unique."),
        _make_check("Missing Values", "MISSING_VALUE", missing_issues, "No missing values detected."),
        _make_check("Score & Numeric Validity", "INVALID_SCORE", score_issues, "All numeric scores are valid and within range."),
        _make_check("Attendance Range", "ATTENDANCE_RANGE", attendance_issues, "All attendance values are within configured range."),
    ]

    # Preview rows using canonical names (first 12 rows)
    preview_rows: list[dict[str, Any]] = []
    for rec in parsed_records[:MAX_PREVIEW_ROWS]:
        row_obj: dict[str, Any] = {
            "excel_row": rec["excel_row"],
            "student_id": rec["student_id"],
            "student_name": rec["student_name"],
            "program": rec["program"],
            "semester": rec["semester"],
            "section": rec["section"],
            "has_error": rec["excel_row"] in row_error_set,
            "has_warning": rec["excel_row"] in row_warning_set,
        }
        for k, v in rec["raw_features"].items():
            row_obj[k] = v
        preview_rows.append(row_obj)

    report = {
        "filename": original_filename,
        "file_size_bytes": file_size,
        "available_sheets": available_sheets,
        "selected_sheet": selected_sheet,
        "total_rows": total_rows,
        "valid_row_count": total_rows - len(row_error_set),
        "rows_with_errors": len(row_error_set),
        "rows_with_warnings": len(row_warning_set),
        "error_count": error_count,
        "warning_count": warning_count,
        "can_process": can_process,
        "status": "validated" if can_process else "invalid",
        "checks": checks,
        "column_mappings": mappings,
        "available_headers": headers,
        "extra_columns": extra_columns,
        "scale_conversions": scale_conversions,
        "issues": all_issues[:MAX_ISSUES_RETURNED],
        "issues_truncated": len(all_issues) > MAX_ISSUES_RETURNED,
        "preview_rows": preview_rows,
        "schema_version": schema.get("schema_version", "1.0.0"),
    }
    return report, (parsed_records if can_process else [])

