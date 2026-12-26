"""Channel A — Excel Upload Adapter (v0.3.1 templates, zero database writes).

Accepts either already-parsed worksheet dicts (`adapt_excel_sheets`) or an `.xlsx` file path
(`parse_xlsx_to_sheets` using openpyxl read-only + defusedxml archive safety checks).
"""

from __future__ import annotations

import hashlib
import uuid
import zipfile
from pathlib import Path
from typing import Any

import defusedxml.ElementTree as DET
import openpyxl

from .. import error_codes as ec
from ..dto import CanonicalIngestionBatch, RawRecordEnvelope, SourceLocation, SourceProvenance
from ..enums import IssueCategory, IssueSeverity, SourceChannel, TemplateScope
from ..normalization import is_blank
from ..validation_result import IngestionIssue

SUPPORTED_TEMPLATE_VERSIONS: frozenset[str] = frozenset({"0.3.1"})
MAX_UPLOAD_BYTES: int = 15 * 1024 * 1024  # 15 MB per Task 8 spec
MAX_ZIP_EXPANSION_RATIO: float = 100.0  # Reject potential zip bombs (>100x expansion)
NON_DATA_SHEETS: frozenset[str] = frozenset({"Instructions", "Metadata", "_AllowedValues"})

FORBIDDEN_PII_HEADERS: frozenset[str] = frozenset(
    {
        "student_name",
        "full_name",
        "first_name",
        "last_name",
        "name",
        "roll_no",
        "roll_number",
        "reg_no",
        "registration_number",
        "email",
        "student_email",
        "phone",
        "mobile",
        "contact_number",
        "aadhaar",
        "pan",
        "dob",
        "date_of_birth",
        "address",
        "photo",
    }
)

SUBJECT_SHEET_HEADERS: dict[str, tuple[str, ...]] = {
    "Subjects_Offerings": (
        "offering_code", "department_code", "programme_code", "batch_code", "section_code",
        "semester_label", "subject_code", "subject_name", "curriculum_bucket", "subject_type",
        "credits", "is_credit_bearing", "blocks_promotion_if_failed", "has_external_exam",
        "internal_weight_pct", "external_weight_pct", "internal_max_marks", "external_max_marks",
    ),
    "Assessment_Components": (
        "offering_code", "component_code", "component_label", "category", "max_score",
        "weight_within_internal_pct", "weight_within_total_pct", "is_external_final",
        "is_mandatory", "min_pass_pct", "aggregation_rule", "best_of_group", "best_k",
        "scaling_target", "scheduled_date", "publish_date",
    ),
    "Student_Enrollments": (
        "anonymous_student_id", "offering_code", "programme_code", "department_code",
        "applicable_regulation_code", "entry_type", "starting_semester_index", "attempt_number",
        "enrollment_type", "previous_offering_code", "enrollment_date", "prior_cgpa",
        "prior_last_sgpa", "prior_active_backlogs", "prior_outcomes_as_of_date", "prior_missing_reason",
    ),
    "Attendance_Snapshots": (
        "anonymous_student_id", "offering_code", "checkpoint_code", "attendance_scope",
        "period_start_date", "as_of_date", "classes_conducted", "classes_attended",
        "classes_approved_leave", "condonation_status", "attendance_pct_raw", "attendance_data_status",
    ),
    "Assessment_Marks": (
        "anonymous_student_id", "offering_code", "component_code", "attempt_seq",
        "is_initial_attempt", "is_retake", "retake_date", "raw_score", "max_score_at_entry",
        "attempt_status", "submitted_date", "graded_date",
    ),
    "Enrollment_Status_Audit": (
        "anonymous_student_id", "offering_code", "status", "effective_date", "reason_code",
    ),
    "Semester_Status_Audit": (
        "anonymous_student_id", "semester_label", "status", "effective_date", "reason_code",
    ),
    "Final_Outcomes_TargetOnly": (
        "anonymous_student_id", "offering_code", "outcome_type", "outcome_attempt_seq",
        "is_primary_first_sit", "internal_final_score", "external_final_score", "grace_marks_added",
        "moderation_adjustment", "total_score_raw", "total_score_pct", "letter_grade",
        "grade_point", "credits_earned", "result_status", "outcome_recorded_date",
    ),
}

SEMESTER_SHEET_HEADERS: dict[str, tuple[str, ...]] = {
    "Semester_Snapshot_Inputs": (
        "anonymous_student_id", "semester_label", "cutoff_checkpoint_code", "cutoff_date",
        "programme_code", "department_code", "batch_code", "regulation_code",
        "program_semester_number", "entry_type", "gap_semesters_count", "registered_subject_count",
        "registered_credits", "theory_subject_count", "lab_subject_count",
        "backlog_repeat_subject_count", "backlog_repeat_credits", "prior_completed_semesters",
        "prior_sgpa_last_term", "prior_cgpa", "prior_active_backlogs", "prior_total_failed_attempts",
        "prior_outcomes_as_of_date", "prior_missing_reason", "mean_subject_attendance_pct",
        "min_subject_attendance_pct", "credit_weighted_attendance_pct",
        "subjects_below_attendance_min_count", "subjects_below_condonation_min_count",
        "subjects_missing_attendance_count", "mean_internal_pct_conducted",
        "credit_weighted_internal_pct_conducted", "min_subject_internal_pct",
        "std_subject_internal_pct", "total_components_due_to_cutoff",
        "total_components_scored_to_cutoff", "total_components_absent_to_cutoff",
        "total_components_pending_to_cutoff", "total_components_exempt_to_cutoff",
        "mean_lab_pct_conducted", "mean_theory_pct_conducted", "data_completeness_tier",
        "missing_data_notes",
    ),
    "Semester_Status_Audit": (
        "anonymous_student_id", "semester_label", "status", "effective_date", "reason_code",
    ),
    "Final_Semester_Outcomes": (
        "anonymous_student_id", "semester_label", "outcome_revision_seq", "outcome_event_type",
        "is_initial_declaration", "sgpa", "cgpa_after_term", "credits_registered", "credits_earned",
        "subjects_passed", "subjects_failed", "new_backlogs_count", "cumulative_backlogs_after_term",
        "semester_result_status", "detention_reason", "outcome_recorded_date",
    ),
}

OPTIONAL_EMPTY_SHEETS: frozenset[str] = frozenset(
    {"Enrollment_Status_Audit", "Semester_Status_Audit", "Final_Outcomes_TargetOnly", "Final_Semester_Outcomes"}
)


def parse_xlsx_to_sheets(xlsx_path: Path) -> tuple[dict[str, tuple[list[str], list[tuple[int, list[Any]]]]], dict[str, Any], str, list[IngestionIssue]]:
    """Safely parse an `.xlsx` file into worksheet headers/rows and Metadata key-values without DB writes."""
    issues: list[IngestionIssue] = []
    if xlsx_path.suffix.lower() != ".xlsx":
        issues.append(
            IngestionIssue(
                error_code=ec.FILE_UNSUPPORTED_TYPE,
                severity=IssueSeverity.ERROR,
                category=IssueCategory.FILE,
                message=f"Unsupported file extension '{xlsx_path.suffix}'; only .xlsx is allowed.",
                suggested_correction="Download and complete the official v0.3.1 .xlsx template.",
                blocks_submission=True,
            )
        )
        return {}, {}, "", issues

    file_bytes = xlsx_path.read_bytes()
    if len(file_bytes) > MAX_UPLOAD_BYTES:
        issues.append(
            IngestionIssue(
                error_code=ec.FILE_SIZE_OR_ZIP_LIMIT,
                severity=IssueSeverity.ERROR,
                category=IssueCategory.FILE,
                message=f"Workbook size ({len(file_bytes)} bytes) exceeds maximum allowed limit ({MAX_UPLOAD_BYTES} bytes).",
                suggested_correction="Split historical data into smaller batches under 15 MB.",
                blocks_submission=True,
            )
        )
        return {}, {}, "", issues

    file_sha = hashlib.sha256(file_bytes).hexdigest()
    try:
        with zipfile.ZipFile(xlsx_path, "r") as z:
            infos = z.infolist()
            total_uncompressed = sum(i.file_size for i in infos)
            total_compressed = sum(i.compress_size for i in infos)
            if total_uncompressed > 0 and (
                total_compressed == 0 or (total_uncompressed / total_compressed) > MAX_ZIP_EXPANSION_RATIO
            ):
                issues.append(
                    IngestionIssue(
                        error_code=ec.FILE_SIZE_OR_ZIP_LIMIT,
                        severity=IssueSeverity.ERROR,
                        category=IssueCategory.FILE,
                        message="Workbook ZIP expansion ratio exceeds the safe 100x limit.",
                        suggested_correction="Re-export a clean, uncompressed-safe .xlsx file using the official v0.3.1 template.",
                        blocks_submission=True,
                    )
                )
                return {}, {}, file_sha, issues

            names = [i.filename for i in infos]
            if any("vba" in n.lower() or "externalLink" in n or "oleObject" in n for n in names):
                issues.append(
                    IngestionIssue(
                        error_code=ec.FILE_UNSAFE_CONTENT,
                        severity=IssueSeverity.ERROR,
                        category=IssueCategory.FILE,
                        message="Workbook contains prohibited active content (macros, external links, or OLE objects).",
                        suggested_correction="Remove all macros and external links and resubmit a clean .xlsx workbook.",
                        blocks_submission=True,
                    )
                )
                return {}, {}, file_sha, issues
            for n in names:
                if n.endswith(".xml") or n.endswith(".rels"):
                    DET.fromstring(z.read(n))
    except Exception:
        issues.append(
            IngestionIssue(
                error_code=ec.FILE_UNSUPPORTED_TYPE,
                severity=IssueSeverity.ERROR,
                category=IssueCategory.FILE,
                message="Uploaded file is not a valid OOXML .xlsx archive.",
                suggested_correction="Re-export using the official v0.3.1 template.",
                blocks_submission=True,
            )
        )
        return {}, {}, file_sha, issues

    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=False)
    try:
        metadata: dict[str, Any] = {}
        if "Metadata" in wb.sheetnames:
            ws_meta = wb["Metadata"]
            for row_idx, row in enumerate(ws_meta.iter_rows(values_only=True), start=1):
                if row_idx == 1 or not row:
                    continue
                k = row[0]
                v = row[1] if len(row) > 1 else None
                if isinstance(k, str) and k.strip():
                    metadata[k.strip()] = v

        sheets: dict[str, tuple[list[str], list[tuple[int, list[Any]]]]] = {}
        for sname in wb.sheetnames:
            if sname in NON_DATA_SHEETS:
                continue
            ws = wb[sname]
            rows_iter = ws.iter_rows(values_only=True)
            header_row = next(rows_iter, None)
            headers = [str(h).strip() if h is not None else "" for h in (header_row or ())]
            data_rows: list[tuple[int, list[Any]]] = []
            for r_idx, row in enumerate(rows_iter, start=2):
                vals = list(row)
                for c_idx, cell_val in enumerate(vals):
                    if isinstance(cell_val, str) and cell_val.startswith("="):
                        issues.append(
                            IngestionIssue(
                                error_code=ec.FILE_FORMULAS_NOT_ALLOWED,
                                severity=IssueSeverity.ERROR,
                                category=IssueCategory.FILE,
                                sheet_name=sname,
                                row_number=r_idx,
                                field_path=headers[c_idx] if c_idx < len(headers) else None,
                                message="Formula cells are not allowed in uploaded academic data sheets.",
                                suggested_correction="Replace formulas with static values before uploading.",
                                blocks_submission=True,
                            )
                        )
                data_rows.append((r_idx, vals))
            sheets[sname] = (headers, data_rows)
        return sheets, metadata, file_sha, issues
    finally:
        wb.close()


def adapt_excel_sheets(
    *,
    sheets: dict[str, tuple[list[str], list[tuple[int, list[Any]]]]],
    metadata: dict[str, Any],
    template_scope: TemplateScope,
    institution_id: str | None = None,
    original_filename: str | None = None,
    file_sha256: str | None = None,
    submitted_by_faculty_id: str | None = None,
    idempotency_key: str | None = None,
    ingestion_batch_id: str | None = None,
    pre_issues: list[IngestionIssue] | None = None,
) -> CanonicalIngestionBatch:
    """Map parsed worksheet headers/rows into a source-independent CanonicalIngestionBatch."""
    batch_id = ingestion_batch_id or str(uuid.uuid4())
    issues: list[IngestionIssue] = list(pre_issues or [])
    expected_map = SUBJECT_SHEET_HEADERS if template_scope == TemplateScope.SUBJECT_LEVEL else SEMESTER_SHEET_HEADERS
    other_map = SEMESTER_SHEET_HEADERS if template_scope == TemplateScope.SUBJECT_LEVEL else SUBJECT_SHEET_HEADERS
    other_exclusive = set(other_map) - set(expected_map)

    raw_version = metadata.get("template_version")
    tpl_version = str(raw_version).strip() if raw_version is not None else None
    if tpl_version not in SUPPORTED_TEMPLATE_VERSIONS:
        issues.append(
            IngestionIssue(
                error_code=ec.FILE_TEMPLATE_UNRECOGNIZED,
                severity=IssueSeverity.ERROR,
                category=IssueCategory.FILE,
                field_path="Metadata.template_version",
                sheet_name="Metadata",
                message=f"Unsupported or missing template_version '{tpl_version}'. Supported: {sorted(SUPPORTED_TEMPLATE_VERSIONS)}.",
                suggested_correction="Download and populate the approved v0.3.1 Excel template.",
                blocks_submission=True,
            )
        )

    # Detect mixed subject + semester workbooks
    for sname in sheets:
        if sname in other_exclusive:
            issues.append(
                IngestionIssue(
                    error_code=ec.FILE_MIXED_SCOPE,
                    severity=IssueSeverity.ERROR,
                    category=IssueCategory.FILE,
                    sheet_name=sname,
                    message=f"Sheet '{sname}' belongs to the opposite template scope and cannot be mixed in a {template_scope.value} upload.",
                    suggested_correction="Separate subject-level and semester-level records into their respective templates.",
                    blocks_submission=True,
                )
            )
        elif sname not in expected_map:
            issues.append(
                IngestionIssue(
                    error_code=ec.SHEET_UNEXPECTED,
                    severity=IssueSeverity.ERROR,
                    category=IssueCategory.SHEET,
                    sheet_name=sname,
                    message=f"Unexpected worksheet '{sname}' found in workbook.",
                    suggested_correction="Remove extra scratch tabs before uploading.",
                    blocks_submission=True,
                )
            )

    records: list[RawRecordEnvelope] = []
    blank_rows_skipped = 0

    for req_sheet, expected_cols in expected_map.items():
        if req_sheet not in sheets:
            issues.append(
                IngestionIssue(
                    error_code=ec.SHEET_MISSING,
                    severity=IssueSeverity.ERROR,
                    category=IssueCategory.SHEET,
                    sheet_name=req_sheet,
                    message=f"Required worksheet '{req_sheet}' is missing.",
                    suggested_correction=f"Restore the '{req_sheet}' sheet from the official v0.3.1 template.",
                    blocks_submission=True,
                )
            )
            continue

        headers, rows = sheets[req_sheet]
        clean_headers = [h.strip() for h in headers if h is not None and h.strip() != ""]
        expected_set = set(expected_cols)
        actual_set = set(clean_headers)

        for col in expected_cols:
            if col not in actual_set:
                issues.append(
                    IngestionIssue(
                        error_code=ec.COLUMN_MISSING,
                        severity=IssueSeverity.ERROR,
                        category=IssueCategory.SCHEMA,
                        sheet_name=req_sheet,
                        field_path=f"{req_sheet}.{col}",
                        message=f"Required column '{col}' is missing from sheet '{req_sheet}'.",
                        suggested_correction="Restore Row 1 headers from the official v0.3.1 template.",
                        blocks_submission=True,
                    )
                )

        for col in clean_headers:
            if col not in expected_set:
                low = col.lower()
                is_pii = low in FORBIDDEN_PII_HEADERS
                issues.append(
                    IngestionIssue(
                        error_code=ec.PRIV_PII_COLUMN_FORBIDDEN if is_pii else ec.COLUMN_UNEXPECTED,
                        severity=IssueSeverity.ERROR,
                        category=IssueCategory.PRIVACY if is_pii else IssueCategory.SCHEMA,
                        sheet_name=req_sheet,
                        field_path=f"{req_sheet}.{col}",
                        message=(
                            f"Prohibited PII column '{col}' detected on sheet '{req_sheet}'."
                            if is_pii
                            else f"Unexpected column '{col}' found on sheet '{req_sheet}'."
                        ),
                        suggested_correction=(
                            "Remove all personal-identifier columns and use anonymous_student_id only."
                            if is_pii
                            else "Remove or rename extra columns to match the v0.3.1 template exactly."
                        ),
                        blocks_submission=True,
                    )
                )

        non_blank_count = 0
        for row_num, vals in rows:
            if all(is_blank(v) for v in vals):
                blank_rows_skipped += 1
                continue
            non_blank_count += 1
            raw_dict: dict[str, Any] = {}
            for c_idx, col_name in enumerate(headers):
                key = col_name.strip() if isinstance(col_name, str) else ""
                if not key:
                    continue
                raw_dict[key] = vals[c_idx] if c_idx < len(vals) else None
            records.append(
                RawRecordEnvelope(
                    entity_type=req_sheet,
                    location=SourceLocation(sheet_name=req_sheet, row_number=row_num),
                    raw_data=raw_dict,
                )
            )
        if non_blank_count == 0 and req_sheet in OPTIONAL_EMPTY_SHEETS:
            issues.append(
                IngestionIssue(
                    error_code=ec.SHEET_EMPTY_OPTIONAL,
                    severity=IssueSeverity.WARNING,
                    category=IssueCategory.SHEET,
                    sheet_name=req_sheet,
                    message=f"Optional sheet '{req_sheet}' contains headers only (0 data rows).",
                    suggested_correction="No action required if this record type is not part of the current export.",
                    blocks_submission=False,
                )
            )

    provenance = SourceProvenance(
        source_channel=SourceChannel.EXCEL_UPLOAD,
        institution_id=institution_id,
        institution_code=str(metadata["institution_code"]).strip() if metadata.get("institution_code") else None,
        regulation_code=str(metadata["regulation_code"]).strip() if metadata.get("regulation_code") else None,
        template_scope=template_scope,
        template_version=tpl_version,
        original_filename=Path(original_filename).name if original_filename else None,
        file_sha256=file_sha256,
        submitted_by_faculty_id=submitted_by_faculty_id,
        idempotency_key=idempotency_key,
    )

    return CanonicalIngestionBatch(
        ingestion_batch_id=batch_id,
        provenance=provenance,
        raw_metadata=dict(metadata),
        records=records,
        adapter_issues=issues,
        blank_rows_skipped=blank_rows_skipped,
    )

