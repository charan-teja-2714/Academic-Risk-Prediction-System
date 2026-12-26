"""Shared, source-independent validation stages (Stages 2-8) for Engineering College ingestion.

Reuses Task 6 `validate_institution_config()` and `compute_canonical_config_checksum()` directly.
Never writes to SQLite, never invents defaults, never hardcodes Vignan/JNTU rules.
"""

from __future__ import annotations

import datetime as dt
import re
import typing
from collections import defaultdict
from enum import Enum
from typing import Any

from pydantic import BaseModel, ValidationError

from ..config_validator import compute_canonical_config_checksum, validate_institution_config
from . import error_codes as ec
from .dto import (
    ENTITY_DTO_MAP,
    AssessmentComponentDTO,
    AssessmentMarkDTO,
    AttendanceSnapshotDTO,
    BatchMetadataDTO,
    CanonicalIngestionBatch,
    CourseOfferingDTO,
    EnrollmentStatusEventDTO,
    FinalSemesterOutcomeDTO,
    FinalSubjectOutcomeDTO,
    RawRecordEnvelope,
    SemesterSnapshotInputDTO,
    SemesterStatusEventDTO,
    StudentEnrollmentDTO,
)
from .enums import (
    AggregationRule,
    AttemptStatus,
    CondonationStatus,
    DerivationMode,
    ExportMode,
    IssueCategory,
    IssueSeverity,
    MissingGradedAtPolicy,
    OutcomeEventType,
    OutcomeType,
    PriorMissingReason,
    SubjectType,
)
from .normalization import (
    NormalizationError,
    normalize_academic_year,
    normalize_bool,
    normalize_date,
    normalize_enum,
    normalize_int,
    normalize_number,
    normalize_text,
)
from .reference_provider import ReferenceDataProvider
from .validation_result import IngestionIssue

# H-3: Word/underscore boundaries prevent false positives on pseudonyms like ANON_9876543210.
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<![A-Za-z0-9_])(?:\+?91[-\s]?)?[6-9]\d{9}(?![A-Za-z0-9_])")
AADHAAR_RE = re.compile(r"(?<![A-Za-z0-9_])[2-9]\d{3}[-\s]?\d{4}[-\s]?\d{4}(?![A-Za-z0-9_])")
PAN_RE = re.compile(r"(?<![A-Za-z0-9_])[A-Z]{5}\d{4}[A-Z](?![A-Za-z0-9_])")

# Allowlist of data-row fields screened for PII patterns (no unreliable free-text person-name heuristics).
PII_SCANNED_ROW_FIELDS: frozenset[str] = frozenset(
    {"anonymous_student_id", "reason_code", "missing_data_notes"}
)
WEIGHT_TOL = 0.01
ATTENDANCE_PCT_TOL = 1.0


def _issue(
    code: str,
    severity: IssueSeverity,
    category: IssueCategory,
    message: str,
    suggestion: str,
    *,
    env: RawRecordEnvelope | None = None,
    field_path: str | None = None,
    student_ref: str | None = None,
    blocks: bool | None = None,
) -> IngestionIssue:
    is_blocking = (severity == IssueSeverity.ERROR) if blocks is None else blocks
    return IngestionIssue(
        error_code=code,
        severity=severity,
        category=category,
        field_path=field_path,
        entity_type=env.entity_type if env else None,
        sheet_name=env.location.sheet_name if env else None,
        row_number=env.location.row_number if env else None,
        item_id=env.location.item_id if env else None,
        student_reference=student_ref,
        message=message,
        suggested_correction=suggestion,
        blocks_submission=is_blocking,
    )


def _contains_pii(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    return bool(
        EMAIL_RE.search(value)
        or PHONE_RE.search(value)
        or AADHAAR_RE.search(value)
        or PAN_RE.search(value)
    )


def _safe_student_ref(raw_value: Any) -> str | None:
    if not isinstance(raw_value, str):
        return None
    text = raw_value.strip()
    if not text or _contains_pii(text):
        return None
    return text


def _iso_or_none(d: dt.date | None) -> str | None:
    return d.isoformat() if d is not None else None


# ---------------------------------------------------------------------------
# Stage 2-3: Normalization & Structural DTO Validation
# ---------------------------------------------------------------------------

def _normalize_value_for_field(field_name: str, raw_value: Any, dto_cls: type[BaseModel]) -> Any:
    """Normalize raw Excel/JSON scalar into the exact Python type expected by the canonical DTO."""
    if raw_value is None:
        return None
    field_info = dto_cls.model_fields[field_name]
    ann_str = str(field_info.annotation)

    if field_name == "academic_year":
        return normalize_academic_year(raw_value)
    if "bool" in ann_str:
        return normalize_bool(raw_value)
    if "datetime.date" in ann_str or ann_str == "date" or "dt.date" in ann_str:
        return normalize_date(raw_value)
    if "int" in ann_str and "float" not in ann_str:
        return normalize_int(raw_value)
    if "float" in ann_str:
        return normalize_number(raw_value)

    args = typing.get_args(field_info.annotation)
    for cand in (field_info.annotation, *args):
        if isinstance(cand, type) and issubclass(cand, Enum):
            return normalize_enum(raw_value, cand, field_label=field_name)

    return normalize_text(raw_value)


def normalize_and_parse_metadata(
    raw_metadata: dict[str, Any],
    issues: list[IngestionIssue],
) -> BatchMetadataDTO | None:
    allowed = set(BatchMetadataDTO.model_fields.keys())
    unknown = set(raw_metadata.keys()) - allowed
    for key in sorted(unknown):
        issues.append(
            _issue(
                ec.COLUMN_UNEXPECTED,
                IssueSeverity.ERROR,
                IssueCategory.SCHEMA,
                f"Unexpected Metadata field '{key}'.",
                "Remove unsupported Metadata fields.",
                field_path=f"Metadata.{key}",
            )
        )

    normalized: dict[str, Any] = {}
    had_norm_err = False
    for key in allowed:
        if key not in raw_metadata:
            continue
        raw_val = raw_metadata[key]
        if _contains_pii(raw_val):
            issues.append(
                _issue(
                    ec.PRIV_PII_DETECTED,
                    IssueSeverity.ERROR,
                    IssueCategory.PRIVACY,
                    f"Prohibited PII pattern detected in Metadata field '{key}'.",
                    "Remove emails, phone numbers, Aadhaar, or PAN identifiers from Metadata.",
                    field_path=f"Metadata.{key}",
                )
            )
            had_norm_err = True
            continue
        try:
            normalized[key] = _normalize_value_for_field(key, raw_val, BatchMetadataDTO)
        except NormalizationError as exc:
            issues.append(
                _issue(
                    exc.code,
                    IssueSeverity.ERROR,
                    IssueCategory.SCHEMA,
                    exc.message,
                    exc.suggestion,
                    field_path=f"Metadata.{key}",
                )
            )
            had_norm_err = True

    if had_norm_err:
        return None
    try:
        return BatchMetadataDTO(**normalized)
    except ValidationError as exc:
        for err in exc.errors():
            loc = ".".join(str(p) for p in err["loc"])
            code = ec.SCHEMA_REQUIRED_FIELD_MISSING if err["type"] == "missing" else ec.SCHEMA_INVALID_FORMAT
            issues.append(
                _issue(
                    code,
                    IssueSeverity.ERROR,
                    IssueCategory.SCHEMA,
                    f"Metadata.{loc}: {err['msg']}",
                    "Correct the Metadata field to match schema v0.3.0-draft.",
                    field_path=f"Metadata.{loc}",
                )
            )
        return None


def normalize_and_parse_records(
    batch: CanonicalIngestionBatch,
    issues: list[IngestionIssue],
) -> list[RawRecordEnvelope]:
    """Run Stages 2-3 on every record envelope, returning structurally valid envelopes."""
    valid_envelopes: list[RawRecordEnvelope] = []
    for env in batch.records:
        dto_cls = ENTITY_DTO_MAP.get(env.entity_type)
        if dto_cls is None:
            issues.append(
                _issue(
                    ec.FILE_TEMPLATE_UNRECOGNIZED,
                    IssueSeverity.ERROR,
                    IssueCategory.SCHEMA,
                    f"Unknown entity type '{env.entity_type}'.",
                    f"Use one of: {', '.join(sorted(ENTITY_DTO_MAP))}.",
                    env=env,
                )
            )
            continue

        sref = _safe_student_ref(env.raw_data.get("anonymous_student_id"))
        raw_data = env.raw_data
        allowed = set(dto_cls.model_fields.keys())
        extra_keys = set(raw_data.keys()) - allowed
        had_err = False

        for k in sorted(extra_keys):
            issues.append(
                _issue(
                    ec.COLUMN_UNEXPECTED,
                    IssueSeverity.ERROR,
                    IssueCategory.SCHEMA,
                    f"Unexpected field '{k}' on '{env.entity_type}'.",
                    "Remove unapproved fields; canonical DTOs forbid extra fields.",
                    env=env,
                    field_path=f"{env.entity_type}.{k}",
                    student_ref=sref,
                )
            )
            had_err = True

        normalized: dict[str, Any] = {}
        for k in allowed:
            if k not in raw_data:
                continue
            raw_val = raw_data[k]
            if k in PII_SCANNED_ROW_FIELDS and _contains_pii(raw_val):
                issues.append(
                    _issue(
                        ec.PRIV_PII_DETECTED,
                        IssueSeverity.ERROR,
                        IssueCategory.PRIVACY,
                        f"Prohibited PII pattern detected in '{k}'.",
                        "Remove emails, phone numbers, Aadhaar, or PAN identifiers and use pseudonymized tokens only.",
                        env=env,
                        field_path=f"{env.entity_type}.{k}",
                        student_ref=None if k == "anonymous_student_id" else sref,
                    )
                )
                had_err = True
                continue
            try:
                normalized[k] = _normalize_value_for_field(k, raw_val, dto_cls)
            except NormalizationError as exc:
                issues.append(
                    _issue(
                        exc.code,
                        IssueSeverity.ERROR,
                        IssueCategory.SCHEMA,
                        exc.message,
                        exc.suggestion,
                        env=env,
                        field_path=f"{env.entity_type}.{k}",
                        student_ref=sref,
                    )
                )
                had_err = True

        if had_err:
            continue

        try:
            dto = dto_cls(**normalized)
            env.parsed_dto = dto
            valid_envelopes.append(env)
        except ValidationError as exc:
            for err in exc.errors():
                loc = ".".join(str(p) for p in err["loc"])
                etype = err["type"]
                if etype in {"missing", "string_type", "none_forbidden"} and normalized.get(loc) is None:
                    code = ec.SCHEMA_REQUIRED_FIELD_MISSING
                elif "greater_than" in etype or "less_than" in etype:
                    code = ec.SCHEMA_VALUE_OUT_OF_RANGE
                else:
                    code = ec.SCHEMA_INVALID_FORMAT
                issues.append(
                    _issue(
                        code,
                        IssueSeverity.ERROR,
                        IssueCategory.SCHEMA,
                        f"{loc}: {err['msg']}",
                        f"Provide a valid value for '{loc}'.",
                        env=env,
                        field_path=f"{env.entity_type}.{loc}",
                        student_ref=sref,
                    )
                )
    return valid_envelopes


# ---------------------------------------------------------------------------
# Stage 4: Institution Configuration Validation (reuses Task 6 validator!)
# ---------------------------------------------------------------------------

def validate_institution_config_stage(
    batch: CanonicalIngestionBatch,
    metadata: BatchMetadataDTO | None,
    institution_config: dict[str, Any] | None,
    *,
    institution_id: str | None,
    reference_provider: ReferenceDataProvider | None,
    require_active_config: bool,
    authorized_institution_code: str | None,
    issues: list[IngestionIssue],
) -> tuple[float | None, set[str], str | None]:
    """Delegate JSON Schema + INV-01..INV-15 checks, checksum check, and tenant checks."""
    scale_max: float | None = metadata.scale_max if metadata else None
    checkpoint_codes: set[str] = set()
    verified_checksum: str | None = None

    # H-4: Never silently skip tenant authorization context in active mode.
    if require_active_config and (not authorized_institution_code or not institution_id):
        issues.append(
            _issue(
                ec.CFG_TENANT_MISMATCH,
                IssueSeverity.ERROR,
                IssueCategory.CONFIG,
                "Missing authorization context (institution_id or authorized_institution_code) for active-mode validation.",
                "Supply authenticated institution_id and authorized_institution_code from the server session.",
                field_path="authorization_context",
            )
        )
    elif metadata and authorized_institution_code and metadata.institution_code != authorized_institution_code:
        issues.append(
            _issue(
                ec.CFG_TENANT_MISMATCH,
                IssueSeverity.ERROR,
                IssueCategory.CONFIG,
                f"Metadata institution_code '{metadata.institution_code}' does not match authorized tenant '{authorized_institution_code}'.",
                "Submit records only for your authenticated institution.",
                field_path="Metadata.institution_code",
            )
        )

    # H-4: Verify institution exists in read-only reference provider when provided.
    if reference_provider is not None and institution_id is not None:
        if not reference_provider.has_institution(institution_id):
            issues.append(
                _issue(
                    ec.CFG_TENANT_MISMATCH,
                    IssueSeverity.ERROR,
                    IssueCategory.CONFIG,
                    f"Institution '{institution_id}' does not exist in reference data.",
                    "Onboard the institution before submitting academic records.",
                    field_path="institution_id",
                )
            )

    if institution_config is None:
        if require_active_config:
            issues.append(
                _issue(
                    ec.CFG_VALIDATION_FAILED,
                    IssueSeverity.ERROR,
                    IssueCategory.CONFIG,
                    "No institution regulation configuration was provided for active-mode validation.",
                    "Supply a validated active institution configuration JSON.",
                    field_path="config",
                )
            )
        return scale_max, checkpoint_codes, None

    res = validate_institution_config(institution_config)
    verified_checksum = res.checksum_computed or compute_canonical_config_checksum(institution_config)

    # H-4: Explicitly emit CFG_CHECKSUM_MISMATCH if declared checksum or DB stored checksum disagrees.
    schema_meta = institution_config.get("schema_meta") if isinstance(institution_config.get("schema_meta"), dict) else {}
    declared_checksum = schema_meta.get("config_checksum_sha256")
    if isinstance(declared_checksum, str) and declared_checksum != verified_checksum:
        issues.append(
            _issue(
                ec.CFG_CHECKSUM_MISMATCH,
                IssueSeverity.ERROR,
                IssueCategory.CONFIG,
                "Declared config_checksum_sha256 does not match the canonical checksum of the supplied configuration.",
                "Recompute config_checksum_sha256 using compute_canonical_config_checksum() or fetch the approved active config.",
                field_path="$.schema_meta.config_checksum_sha256",
            )
        )

    if reference_provider is not None and institution_id is not None and metadata and metadata.regulation_code:
        _, stored_checksum = reference_provider.get_regulation_config(institution_id, metadata.regulation_code)
        if stored_checksum is not None and stored_checksum != verified_checksum:
            issues.append(
                _issue(
                    ec.CFG_CHECKSUM_MISMATCH,
                    IssueSeverity.ERROR,
                    IssueCategory.CONFIG,
                    "Supplied configuration checksum does not match the stored active regulation checksum in the database.",
                    "Use the approved regulation configuration matching the stored checksum.",
                    field_path="$.schema_meta.config_checksum_sha256",
                )
            )

    for err in res.errors:
        issues.append(
            _issue(
                ec.CFG_VALIDATION_FAILED,
                IssueSeverity.ERROR,
                IssueCategory.CONFIG,
                f"[{err.code}] {err.message}",
                "Fix the institution configuration JSON so it passes Task 6 validation.",
                field_path=err.field_path,
            )
        )
    for warn in res.warnings:
        issues.append(
            _issue(
                ec.CFG_VALIDATION_FAILED,
                IssueSeverity.WARNING,
                IssueCategory.CONFIG,
                f"[{warn.code}] {warn.message}",
                "Review the draft configuration warning before promotion to active mode.",
                field_path=warn.field_path,
                blocks=False,
            )
        )

    if require_active_config and res.config_mode != "active":
        issues.append(
            _issue(
                ec.CFG_DRAFT_NOT_ALLOWED_ACTIVE,
                IssueSeverity.ERROR,
                IssueCategory.CONFIG,
                f"Draft configuration (config_mode='{res.config_mode}') cannot be used for active ingestion.",
                "Approve and promote an active configuration explicitly; draft configs are never auto-activated.",
                field_path="$.schema_meta.config_mode",
            )
        )

    gs = institution_config.get("grading_system") or {}
    if scale_max is None and isinstance(gs.get("scale_max"), (int, float)):
        scale_max = float(gs["scale_max"])
    for cp in institution_config.get("prediction_checkpoints") or []:
        if isinstance(cp, dict) and isinstance(cp.get("checkpoint_code"), str):
            checkpoint_codes.add(cp["checkpoint_code"])

    if metadata and metadata.cutoff_checkpoint_code and checkpoint_codes:
        if metadata.cutoff_checkpoint_code not in checkpoint_codes:
            issues.append(
                _issue(
                    ec.CFG_UNKNOWN_CHECKPOINT,
                    IssueSeverity.ERROR,
                    IssueCategory.CONFIG,
                    f"cutoff_checkpoint_code '{metadata.cutoff_checkpoint_code}' is not defined in the supplied regulation config.",
                    f"Choose one of: {', '.join(sorted(checkpoint_codes))}.",
                    field_path="Metadata.cutoff_checkpoint_code",
                )
            )
    return scale_max, checkpoint_codes, verified_checksum


# ---------------------------------------------------------------------------
# Stages 5-8: Reference, Academic Rules, Duplicate/Revision & Temporal Checks
# ---------------------------------------------------------------------------

def validate_domain_stages(
    *,
    envelopes: list[RawRecordEnvelope],
    metadata: BatchMetadataDTO | None,
    institution_id: str | None,
    reference_provider: ReferenceDataProvider | None,
    scale_max: float | None,
    checkpoint_codes: set[str],
    require_active_config: bool,
    issues: list[IngestionIssue],
) -> tuple[list[RawRecordEnvelope], int]:
    """Run Stages 5-8 identically for Excel and Manual envelopes."""
    batch_offerings: dict[str, CourseOfferingDTO] = {}
    batch_components: dict[tuple[str, str], AssessmentComponentDTO] = {}
    batch_enrollments: set[tuple[str, str]] = set()
    batch_sem_enrollments: set[tuple[str, str]] = set()

    for env in envelopes:
        dto = env.parsed_dto
        if isinstance(dto, CourseOfferingDTO):
            batch_offerings[dto.offering_code] = dto
        elif isinstance(dto, AssessmentComponentDTO):
            batch_components[(dto.offering_code, dto.component_code)] = dto
        elif isinstance(dto, StudentEnrollmentDTO):
            batch_enrollments.add((dto.anonymous_student_id, dto.offering_code))
        elif isinstance(dto, SemesterSnapshotInputDTO):
            batch_sem_enrollments.add((dto.anonymous_student_id, dto.semester_label))

    # Metadata single vs multi checkpoint rules (H-4)
    cutoff_date: dt.date | None = metadata.cutoff_date if metadata else None
    if metadata and metadata.export_mode == ExportMode.SINGLE_CHECKPOINT:
        if not metadata.cutoff_checkpoint_code or not metadata.cutoff_date:
            issues.append(
                _issue(
                    ec.SCHEMA_CONDITIONAL_REQUIRED,
                    IssueSeverity.ERROR,
                    IssueCategory.SCHEMA,
                    "single_checkpoint export requires both cutoff_checkpoint_code and cutoff_date.",
                    "Populate both Metadata.cutoff_checkpoint_code and Metadata.cutoff_date.",
                    field_path="Metadata.cutoff_date",
                )
            )
    elif metadata and metadata.export_mode == ExportMode.MULTI_CHECKPOINT:
        if metadata.cutoff_checkpoint_code is not None or metadata.cutoff_date is not None:
            issues.append(
                _issue(
                    ec.SCHEMA_INVALID_FORMAT,
                    IssueSeverity.ERROR,
                    IssueCategory.SCHEMA,
                    "multi_checkpoint export requires both cutoff_checkpoint_code and cutoff_date to be blank.",
                    "Clear Metadata.cutoff_checkpoint_code and Metadata.cutoff_date when export_mode='multi_checkpoint'.",
                    field_path="Metadata.cutoff_date",
                )
            )

    if metadata and metadata.derivation_mode == DerivationMode.COMPUTED_FROM_SUBJECT_SHEET:
        if not metadata.source_subject_batch_ref:
            issues.append(
                _issue(
                    ec.SCHEMA_CONDITIONAL_REQUIRED,
                    IssueSeverity.WARNING,
                    IssueCategory.SCHEMA,
                    "source_subject_batch_ref is recommended when derivation_mode='computed_from_subject_sheet'.",
                    "Record the source subject-level ingestion batch reference for provenance.",
                    field_path="Metadata.source_subject_batch_ref",
                    blocks=False,
                )
            )

    seen_keys: dict[tuple[Any, ...], RawRecordEnvelope] = {}
    seen_initial_attempt: set[tuple[str, str, str]] = set()
    seen_primary_subject_outcome: set[tuple[str, str]] = set()
    seen_initial_sem_outcome: set[tuple[str, str]] = set()
    valid_count_envelopes: list[RawRecordEnvelope] = []
    skipped_identical = 0

    def _emit(
        row_err_flag: list[bool],
        code: str,
        severity: IssueSeverity,
        category: IssueCategory,
        message: str,
        suggestion: str,
        *,
        env: RawRecordEnvelope,
        field_path: str | None = None,
        student_ref: str | None = None,
        blocks: bool | None = None,
    ) -> None:
        # M-4: O(1) per-row blocking error tracking without fragile item_id scans.
        iss = _issue(
            code,
            severity,
            category,
            message,
            suggestion,
            env=env,
            field_path=field_path,
            student_ref=student_ref,
            blocks=blocks,
        )
        issues.append(iss)
        if iss.blocks_submission:
            row_err_flag[0] = True

    def _has_offering(code: str) -> bool:
        if code in batch_offerings:
            return True
        return bool(reference_provider and institution_id and reference_provider.offering_exists(institution_id, code))

    def _get_component_info(off: str, comp: str) -> tuple[bool, float | None, dt.date | None]:
        if (off, comp) in batch_components:
            cd = batch_components[(off, comp)]
            return True, cd.max_score, cd.scheduled_date
        if reference_provider and institution_id:
            exists, max_s = reference_provider.get_component_max_score(institution_id, off, comp)
            return exists, max_s, None
        return False, None, None

    def _has_enrollment(stu: str, off: str) -> bool:
        if (stu, off) in batch_enrollments:
            return True
        return bool(reference_provider and institution_id and reference_provider.enrollment_exists(institution_id, stu, off))

    def _has_sem_enrollment(stu: str, sem: str) -> bool:
        if (stu, sem) in batch_sem_enrollments:
            return True
        return bool(reference_provider and institution_id and reference_provider.semester_enrollment_exists(institution_id, stu, sem))

    comp_group_counts: dict[tuple[str, str], int] = defaultdict(int)
    for (off_c, _), c_dto in batch_components.items():
        if c_dto.best_of_group:
            comp_group_counts[(off_c, c_dto.best_of_group)] += 1

    missing_graded_policy = (
        metadata.missing_graded_at_policy
        if metadata and metadata.missing_graded_at_policy
        else MissingGradedAtPolicy.EXCLUDE_FROM_CUTOFF_SNAPSHOT
    )

    for env in envelopes:
        dto = env.parsed_dto
        row_has_err = [False]
        sref = getattr(dto, "anonymous_student_id", None)
        dup_key: tuple[Any, ...] | None = None
        is_identical_skip = False

        # --- CourseOfferingDTO ---
        if isinstance(dto, CourseOfferingDTO):
            dup_key = ("Subjects_Offerings", dto.offering_code)
            w_sum = dto.internal_weight_pct + dto.external_weight_pct
            if dto.subject_type == SubjectType.AUDIT:
                if abs(w_sum) > WEIGHT_TOL:
                    _emit(row_has_err, ec.ACAD_WEIGHT_SUM_INVALID, IssueSeverity.ERROR, IssueCategory.ACADEMIC, f"Audit subject weights must sum to 0 (got {w_sum}).", "Set internal_weight_pct and external_weight_pct to 0 for audit subjects.", env=env, field_path="internal_weight_pct")
            elif abs(w_sum - 100.0) > WEIGHT_TOL:
                _emit(row_has_err, ec.ACAD_WEIGHT_SUM_INVALID, IssueSeverity.ERROR, IssueCategory.ACADEMIC, f"Non-audit weights must sum to 100 (got {w_sum}).", "Adjust internal_weight_pct and external_weight_pct to sum to 100.", env=env, field_path="internal_weight_pct")

        # --- AssessmentComponentDTO ---
        elif isinstance(dto, AssessmentComponentDTO):
            dup_key = ("Assessment_Components", dto.offering_code, dto.component_code)
            if not _has_offering(dto.offering_code):
                _emit(row_has_err, ec.REF_COMPOSITE_FK_NOT_FOUND, IssueSeverity.ERROR, IssueCategory.REFERENCE, f"Offering '{dto.offering_code}' not found in batch or database.", "Add the offering to Subjects_Offerings or verify offering_code.", env=env, field_path="offering_code")
            if dto.is_external_final and dto.weight_within_internal_pct not in (None, 0.0):
                _emit(row_has_err, ec.ACAD_WEIGHT_SUM_INVALID, IssueSeverity.ERROR, IssueCategory.ACADEMIC, "External final component must have weight_within_internal_pct = 0.", "Set weight_within_internal_pct to 0 when is_external_final=TRUE.", env=env, field_path="weight_within_internal_pct")
            if dto.aggregation_rule == AggregationRule.BEST_K_OF_N:
                if not dto.best_of_group or dto.best_k is None:
                    _emit(row_has_err, ec.SCHEMA_CONDITIONAL_REQUIRED, IssueSeverity.ERROR, IssueCategory.SCHEMA, "best_k_of_n requires both best_of_group and best_k.", "Supply both fields for best_k_of_n.", env=env, field_path="best_k")
                else:
                    grp_n = comp_group_counts[(dto.offering_code, dto.best_of_group)]
                    if dto.best_k > grp_n:
                        _emit(row_has_err, ec.ACAD_WEIGHT_SUM_INVALID, IssueSeverity.ERROR, IssueCategory.ACADEMIC, f"best_k ({dto.best_k}) exceeds components in group '{dto.best_of_group}' ({grp_n}).", "Ensure 1 <= best_k <= group size.", env=env, field_path="best_k")
            elif dto.aggregation_rule == AggregationRule.DROP_LOWEST and not dto.best_of_group:
                _emit(row_has_err, ec.SCHEMA_CONDITIONAL_REQUIRED, IssueSeverity.ERROR, IssueCategory.SCHEMA, "drop_lowest requires best_of_group.", "Specify the group name for drop_lowest.", env=env, field_path="best_of_group")
            if dto.publish_date and dto.scheduled_date > dto.publish_date:
                _emit(row_has_err, ec.TEMP_REVERSED_DATE_RANGE, IssueSeverity.ERROR, IssueCategory.TEMPORAL, "scheduled_date is after publish_date.", "Ensure scheduled_date <= publish_date.", env=env, field_path="publish_date")

        # --- StudentEnrollmentDTO ---
        elif isinstance(dto, StudentEnrollmentDTO):
            dup_key = ("Student_Enrollments", dto.anonymous_student_id, dto.offering_code)
            if not _has_offering(dto.offering_code):
                _emit(row_has_err, ec.REF_COMPOSITE_FK_NOT_FOUND, IssueSeverity.ERROR, IssueCategory.REFERENCE, f"Offering '{dto.offering_code}' not found.", "Verify offering_code exists in Subjects_Offerings or database.", env=env, field_path="offering_code", student_ref=sref)
            if dto.previous_offering_code and not _has_offering(dto.previous_offering_code):
                _emit(row_has_err, ec.REF_PREVIOUS_OFFERING_NOT_FOUND, IssueSeverity.WARNING, IssueCategory.REFERENCE, f"previous_offering_code '{dto.previous_offering_code}' not found in current batch or DB.", "Import prior historical batch or confirm offering code.", env=env, field_path="previous_offering_code", student_ref=sref, blocks=False)
            # M-2: Warn if prior_missing_reason='none' while any prior_* field is blank.
            if dto.prior_missing_reason == PriorMissingReason.NONE and (
                dto.prior_cgpa is None or dto.prior_last_sgpa is None or dto.prior_active_backlogs is None
            ):
                _emit(row_has_err, ec.SCHEMA_CONDITIONAL_REQUIRED, IssueSeverity.WARNING, IssueCategory.SCHEMA, "prior_missing_reason is 'none' but one or more prior_* fields are blank.", "Set prior_missing_reason explicitly (e.g., first_semester_entrant, late_result_not_published, or missing_unrecorded).", env=env, field_path="prior_missing_reason", student_ref=sref, blocks=False)
            if scale_max is not None:
                for fname in ("prior_cgpa", "prior_last_sgpa"):
                    val = getattr(dto, fname)
                    if val is not None and val > scale_max:
                        _emit(row_has_err, ec.SCHEMA_VALUE_OUT_OF_RANGE, IssueSeverity.ERROR, IssueCategory.SCHEMA, f"{fname} ({val}) exceeds configured scale_max ({scale_max}).", f"Ensure {fname} <= {scale_max}.", env=env, field_path=fname, student_ref=sref)
            if cutoff_date and dto.prior_outcomes_as_of_date and dto.prior_outcomes_as_of_date > cutoff_date:
                _emit(row_has_err, ec.TEMP_POST_CUTOFF_LEAKAGE, IssueSeverity.ERROR, IssueCategory.TEMPORAL, f"prior_outcomes_as_of_date ({dto.prior_outcomes_as_of_date}) is after cutoff_date ({cutoff_date}).", "Include only prior outcomes published on or before cutoff_date.", env=env, field_path="prior_outcomes_as_of_date", student_ref=sref)

        # --- AttendanceSnapshotDTO ---
        elif isinstance(dto, AttendanceSnapshotDTO):
            dup_key = ("Attendance_Snapshots", dto.anonymous_student_id, dto.offering_code, dto.attendance_scope.value, dto.as_of_date, dto.condonation_status.value)
            if not _has_enrollment(dto.anonymous_student_id, dto.offering_code):
                _emit(row_has_err, ec.REF_COMPOSITE_FK_NOT_FOUND, IssueSeverity.ERROR, IssueCategory.REFERENCE, f"Enrollment ({dto.anonymous_student_id}, {dto.offering_code}) not found.", "Add the student enrollment to Student_Enrollments before recording attendance.", env=env, field_path="offering_code", student_ref=sref)
            if dto.checkpoint_code and checkpoint_codes and dto.checkpoint_code not in checkpoint_codes:
                _emit(row_has_err, ec.CFG_UNKNOWN_CHECKPOINT, IssueSeverity.ERROR, IssueCategory.CONFIG, f"checkpoint_code '{dto.checkpoint_code}' not defined in regulation config.", f"Choose one of: {', '.join(sorted(checkpoint_codes))}.", env=env, field_path="checkpoint_code", student_ref=sref)
            if dto.period_start_date > dto.as_of_date:
                _emit(row_has_err, ec.TEMP_REVERSED_DATE_RANGE, IssueSeverity.ERROR, IssueCategory.TEMPORAL, "period_start_date is after as_of_date.", "Ensure period_start_date <= as_of_date.", env=env, field_path="as_of_date", student_ref=sref)
            if cutoff_date and dto.as_of_date > cutoff_date:
                _emit(row_has_err, ec.TEMP_POST_CUTOFF_LEAKAGE, IssueSeverity.ERROR, IssueCategory.TEMPORAL, f"Attendance as_of_date ({dto.as_of_date}) is after cutoff_date ({cutoff_date}).", "Export a snapshot closed on or before cutoff_date.", env=env, field_path="as_of_date", student_ref=sref)
            if dto.classes_conducted is not None and dto.classes_attended is not None:
                if dto.classes_attended > dto.classes_conducted:
                    _emit(row_has_err, ec.ACAD_ATTENDANCE_INCONSISTENT, IssueSeverity.ERROR, IssueCategory.ACADEMIC, f"classes_attended ({dto.classes_attended}) exceeds classes_conducted ({dto.classes_conducted}).", "Correct attendance counts so attended <= conducted.", env=env, field_path="classes_attended", student_ref=sref)
                elif dto.classes_approved_leave is not None and dto.classes_approved_leave > (dto.classes_conducted - dto.classes_attended):
                    _emit(row_has_err, ec.ACAD_ATTENDANCE_INCONSISTENT, IssueSeverity.ERROR, IssueCategory.ACADEMIC, "classes_approved_leave exceeds (classes_conducted - classes_attended).", "Verify approved leave count.", env=env, field_path="classes_approved_leave", student_ref=sref)
                elif dto.attendance_pct_raw is not None and dto.classes_conducted > 0:
                    # M-2: Compare attendance_pct_raw against raw attended% (and attended+leave% to avoid false alarms).
                    raw_pct = (dto.classes_attended / dto.classes_conducted) * 100.0
                    leave_pct = ((dto.classes_attended + (dto.classes_approved_leave or 0)) / dto.classes_conducted) * 100.0
                    if abs(dto.attendance_pct_raw - raw_pct) > ATTENDANCE_PCT_TOL and abs(dto.attendance_pct_raw - leave_pct) > ATTENDANCE_PCT_TOL:
                        _emit(row_has_err, ec.ACAD_ATTENDANCE_INCONSISTENT, IssueSeverity.WARNING, IssueCategory.ACADEMIC, f"attendance_pct_raw ({dto.attendance_pct_raw}%) is inconsistent with counts ({dto.classes_attended}/{dto.classes_conducted} = {raw_pct:.2f}%).", "Verify exported attendance percentage matches raw class counts.", env=env, field_path="attendance_pct_raw", student_ref=sref, blocks=False)
            if dto.condonation_status == CondonationStatus.UNKNOWN:
                _emit(row_has_err, ec.TEMP_UNKNOWN_CONDONATION_EXCLUDED, IssueSeverity.WARNING, IssueCategory.TEMPORAL, "condonation_status is 'unknown'; row will be excluded from active feature snapshots.", "Provide raw_pre_condonation attendance when available.", env=env, field_path="condonation_status", student_ref=sref, blocks=False)

        # --- AssessmentMarkDTO ---
        elif isinstance(dto, AssessmentMarkDTO):
            dup_key = ("Assessment_Marks", dto.anonymous_student_id, dto.offering_code, dto.component_code, dto.attempt_seq)
            if not _has_enrollment(dto.anonymous_student_id, dto.offering_code):
                _emit(row_has_err, ec.REF_COMPOSITE_FK_NOT_FOUND, IssueSeverity.ERROR, IssueCategory.REFERENCE, f"Enrollment ({dto.anonymous_student_id}, {dto.offering_code}) not found.", "Register the student in Student_Enrollments first.", env=env, field_path="offering_code", student_ref=sref)
            comp_exists, comp_max, comp_scheduled = _get_component_info(dto.offering_code, dto.component_code)
            if not comp_exists:
                _emit(row_has_err, ec.REF_COMPONENT_OFFERING_MISMATCH, IssueSeverity.ERROR, IssueCategory.REFERENCE, f"Component '{dto.component_code}' does not exist for offering '{dto.offering_code}'.", "Verify (offering_code, component_code) against Assessment_Components.", env=env, field_path="component_code", student_ref=sref)
            elif comp_max is not None and dto.max_score_at_entry is not None and abs(dto.max_score_at_entry - comp_max) > 1e-6:
                _emit(row_has_err, ec.ACAD_MAX_SCORE_MISMATCH, IssueSeverity.ERROR, IssueCategory.ACADEMIC, f"max_score_at_entry ({dto.max_score_at_entry}) does not match configured component max_score ({comp_max}).", "Align max_score_at_entry with the configured component maximum or update the component via authorized workflow.", env=env, field_path="max_score_at_entry", student_ref=sref)
            if dto.is_initial_attempt and (dto.attempt_seq != 1 or dto.is_retake):
                _emit(row_has_err, ec.ACAD_INVALID_ATTEMPT_FLAGS, IssueSeverity.ERROR, IssueCategory.ACADEMIC, "is_initial_attempt=TRUE requires attempt_seq=1 and is_retake=FALSE.", "Fix attempt flags or record retakes with attempt_seq >= 2 and is_initial_attempt=FALSE.", env=env, field_path="is_initial_attempt", student_ref=sref)
            if dto.is_retake and dto.retake_date is None:
                _emit(row_has_err, ec.SCHEMA_CONDITIONAL_REQUIRED, IssueSeverity.ERROR, IssueCategory.SCHEMA, "retake_date is required when is_retake=TRUE.", "Provide the retake/makeup date.", env=env, field_path="retake_date", student_ref=sref)
            if dto.attempt_status == AttemptStatus.SCORED:
                if dto.raw_score is None:
                    _emit(row_has_err, ec.SCHEMA_CONDITIONAL_REQUIRED, IssueSeverity.ERROR, IssueCategory.SCHEMA, "raw_score is required when attempt_status='scored'.", "Enter the earned score or update attempt_status.", env=env, field_path="raw_score", student_ref=sref)
                elif dto.max_score_at_entry is not None and dto.raw_score > dto.max_score_at_entry:
                    _emit(row_has_err, ec.ACAD_SCORE_EXCEEDS_MAX, IssueSeverity.ERROR, IssueCategory.ACADEMIC, f"raw_score ({dto.raw_score}) exceeds max_score_at_entry ({dto.max_score_at_entry}).", f"Enter a score between 0 and {dto.max_score_at_entry}.", env=env, field_path="raw_score", student_ref=sref)
            elif dto.raw_score is not None:
                _emit(row_has_err, ec.ACAD_SCORE_ON_NON_SCORED_STATUS, IssueSeverity.ERROR, IssueCategory.ACADEMIC, f"raw_score must be blank when attempt_status='{dto.attempt_status.value}'.", "Leave raw_score blank instead of entering 0 for non-scored attempts.", env=env, field_path="raw_score", student_ref=sref)
            # M-2: Complete temporal ordering checks
            if dto.submitted_date and dto.graded_date and dto.submitted_date > dto.graded_date:
                _emit(row_has_err, ec.TEMP_REVERSED_DATE_RANGE, IssueSeverity.ERROR, IssueCategory.TEMPORAL, "submitted_date is after graded_date.", "Ensure submitted_date <= graded_date.", env=env, field_path="graded_date", student_ref=sref)
            if dto.retake_date and dto.submitted_date and dto.retake_date > dto.submitted_date:
                _emit(row_has_err, ec.TEMP_REVERSED_DATE_RANGE, IssueSeverity.ERROR, IssueCategory.TEMPORAL, "retake_date is after submitted_date.", "Ensure retake_date <= submitted_date.", env=env, field_path="submitted_date", student_ref=sref)
            if dto.retake_date and dto.graded_date and dto.retake_date > dto.graded_date:
                _emit(row_has_err, ec.TEMP_REVERSED_DATE_RANGE, IssueSeverity.ERROR, IssueCategory.TEMPORAL, "retake_date is after graded_date.", "Ensure retake_date <= graded_date.", env=env, field_path="graded_date", student_ref=sref)
            if comp_scheduled and dto.graded_date and dto.graded_date < comp_scheduled:
                _emit(row_has_err, ec.TEMP_REVERSED_DATE_RANGE, IssueSeverity.ERROR, IssueCategory.TEMPORAL, f"graded_date ({dto.graded_date}) is earlier than component scheduled_date ({comp_scheduled}).", "Verify graded_date and component scheduled_date.", env=env, field_path="graded_date", student_ref=sref)
            if cutoff_date:
                if dto.graded_date and dto.graded_date > cutoff_date:
                    _emit(row_has_err, ec.TEMP_POST_CUTOFF_LEAKAGE, IssueSeverity.ERROR, IssueCategory.TEMPORAL, f"graded_date ({dto.graded_date}) is after cutoff_date ({cutoff_date}).", "Exclude post-cutoff grades from this cutoff batch.", env=env, field_path="graded_date", student_ref=sref)
                if dto.submitted_date and dto.submitted_date > cutoff_date:
                    _emit(row_has_err, ec.TEMP_POST_CUTOFF_LEAKAGE, IssueSeverity.ERROR, IssueCategory.TEMPORAL, f"submitted_date ({dto.submitted_date}) is after cutoff_date ({cutoff_date}).", "Exclude post-cutoff submissions from this cutoff batch.", env=env, field_path="submitted_date", student_ref=sref)
                if dto.retake_date and dto.retake_date > cutoff_date:
                    _emit(row_has_err, ec.TEMP_POST_CUTOFF_LEAKAGE, IssueSeverity.ERROR, IssueCategory.TEMPORAL, f"retake_date ({dto.retake_date}) is after cutoff_date ({cutoff_date}).", "Exclude post-cutoff retakes from this cutoff batch.", env=env, field_path="retake_date", student_ref=sref)
            if dto.attempt_status == AttemptStatus.SCORED and dto.graded_date is None:
                if require_active_config or missing_graded_policy == MissingGradedAtPolicy.EXCLUDE_FROM_CUTOFF_SNAPSHOT:
                    _emit(row_has_err, ec.TEMP_MISSING_GRADED_AT_EXCLUDED, IssueSeverity.WARNING, IssueCategory.TEMPORAL, "graded_date is blank; mark will be excluded from active cutoff snapshots.", "Supply verified graded_date if available.", env=env, field_path="graded_date", student_ref=sref, blocks=False)

            if dto.is_initial_attempt:
                ik = (dto.anonymous_student_id, dto.offering_code, dto.component_code)
                if ik in seen_initial_attempt:
                    _emit(row_has_err, ec.DUP_SINGLE_PRIMARY_VIOLATION, IssueSeverity.ERROR, IssueCategory.DUPLICATE, "Multiple is_initial_attempt=TRUE rows found for the same enrollment and component.", "Mark only attempt_seq=1 as is_initial_attempt=TRUE.", env=env, field_path="is_initial_attempt", student_ref=sref)
                seen_initial_attempt.add(ik)

            if reference_provider and institution_id:
                existing = reference_provider.get_existing_attempts(institution_id, dto.anonymous_student_id, dto.offering_code, dto.component_code)
                for ex in existing:
                    if ex.attempt_seq == dto.attempt_seq:
                        # M-2: Compare dates too when detecting immutable conflicts.
                        same_core = (
                            ex.attempt_status == dto.attempt_status.value
                            and ex.raw_score == dto.raw_score
                            and ex.max_score_at_entry == dto.max_score_at_entry
                        )
                        same_dates = (
                            (ex.retake_date is None or ex.retake_date == _iso_or_none(dto.retake_date))
                            and (ex.submitted_date is None or ex.submitted_date == _iso_or_none(dto.submitted_date))
                            and (ex.graded_date is None or ex.graded_date == _iso_or_none(dto.graded_date))
                        )
                        if same_core and same_dates:
                            is_identical_skip = True
                            _emit(row_has_err, ec.DUP_SKIPPED_IDENTICAL, IssueSeverity.WARNING, IssueCategory.DUPLICATE, f"Attempt {dto.attempt_seq} already exists with identical values (no-op skip).", "No action needed; identical record will not be duplicated.", env=env, field_path="attempt_seq", student_ref=sref, blocks=False)
                        else:
                            _emit(row_has_err, ec.DUP_IMMUTABLE_CONFLICT, IssueSeverity.ERROR, IssueCategory.DUPLICATE, f"Attempt {dto.attempt_seq} already exists with different values; existing attempts are immutable.", "Append a new retake with a higher attempt_seq and retake_date instead of overwriting.", env=env, field_path="attempt_seq", student_ref=sref)
                    elif dto.is_initial_attempt and ex.is_initial_attempt:
                        _emit(row_has_err, ec.DUP_SINGLE_PRIMARY_VIOLATION, IssueSeverity.ERROR, IssueCategory.DUPLICATE, "An initial attempt already exists in the database for this enrollment and component.", "Set is_initial_attempt=FALSE and use a higher attempt_seq for retakes.", env=env, field_path="is_initial_attempt", student_ref=sref)

        # --- FinalSubjectOutcomeDTO ---
        elif isinstance(dto, FinalSubjectOutcomeDTO):
            dup_key = ("Final_Outcomes_TargetOnly", dto.anonymous_student_id, dto.offering_code, dto.outcome_type.value, dto.outcome_attempt_seq)
            if not _has_enrollment(dto.anonymous_student_id, dto.offering_code):
                _emit(row_has_err, ec.REF_COMPOSITE_FK_NOT_FOUND, IssueSeverity.ERROR, IssueCategory.REFERENCE, f"Enrollment ({dto.anonymous_student_id}, {dto.offering_code}) not found.", "Register student enrollment before recording final outcomes.", env=env, field_path="offering_code", student_ref=sref)
            if dto.is_primary_first_sit and dto.outcome_type != OutcomeType.INITIAL_REGULAR:
                _emit(row_has_err, ec.ACAD_INVALID_ATTEMPT_FLAGS, IssueSeverity.ERROR, IssueCategory.ACADEMIC, "is_primary_first_sit=TRUE is allowed only when outcome_type='initial_regular'.", "Set is_primary_first_sit=FALSE for revaluation/supplementary/improvement outcomes.", env=env, field_path="is_primary_first_sit", student_ref=sref)
            # M-2: Validate subject final scores and earned credits against intra-batch offering bounds.
            if dto.offering_code in batch_offerings:
                off_dto = batch_offerings[dto.offering_code]
                if dto.internal_final_score is not None and dto.internal_final_score > off_dto.internal_max_marks:
                    _emit(row_has_err, ec.ACAD_SCORE_EXCEEDS_MAX, IssueSeverity.ERROR, IssueCategory.ACADEMIC, f"internal_final_score ({dto.internal_final_score}) exceeds offering internal_max_marks ({off_dto.internal_max_marks}).", "Verify final internal score against offering maximum.", env=env, field_path="internal_final_score", student_ref=sref)
                if dto.external_final_score is not None and dto.external_final_score > off_dto.external_max_marks:
                    _emit(row_has_err, ec.ACAD_SCORE_EXCEEDS_MAX, IssueSeverity.ERROR, IssueCategory.ACADEMIC, f"external_final_score ({dto.external_final_score}) exceeds offering external_max_marks ({off_dto.external_max_marks}).", "Verify final external score against offering maximum.", env=env, field_path="external_final_score", student_ref=sref)
                if dto.credits_earned > off_dto.credits:
                    _emit(row_has_err, ec.ACAD_CREDITS_EXCEED_REGISTERED, IssueSeverity.ERROR, IssueCategory.ACADEMIC, f"credits_earned ({dto.credits_earned}) exceeds subject credits ({off_dto.credits}).", "Ensure credits_earned <= subject credits.", env=env, field_path="credits_earned", student_ref=sref)
            if scale_max is not None and dto.grade_point is not None and dto.grade_point > scale_max:
                _emit(row_has_err, ec.SCHEMA_VALUE_OUT_OF_RANGE, IssueSeverity.ERROR, IssueCategory.SCHEMA, f"grade_point ({dto.grade_point}) exceeds scale_max ({scale_max}).", f"Ensure grade_point <= {scale_max}.", env=env, field_path="grade_point", student_ref=sref)
            if dto.is_primary_first_sit:
                pk = (dto.anonymous_student_id, dto.offering_code)
                if pk in seen_primary_subject_outcome:
                    _emit(row_has_err, ec.DUP_SINGLE_PRIMARY_VIOLATION, IssueSeverity.ERROR, IssueCategory.DUPLICATE, "Multiple is_primary_first_sit=TRUE outcomes found for the same enrollment.", "Mark only one initial_regular outcome as primary.", env=env, field_path="is_primary_first_sit", student_ref=sref)
                seen_primary_subject_outcome.add(pk)
            if reference_provider and institution_id:
                existing_out = reference_provider.get_existing_subject_outcomes(institution_id, dto.anonymous_student_id, dto.offering_code)
                for ex in existing_out:
                    if ex.outcome_type == dto.outcome_type.value and ex.outcome_attempt_seq == dto.outcome_attempt_seq:
                        # M-2: Full immutable equality check across grades, credits, grace, and moderation.
                        identical = (
                            ex.result_status == dto.result_status.value
                            and ex.total_score_raw == dto.total_score_raw
                            and (ex.letter_grade is None or ex.letter_grade == dto.letter_grade)
                            and (ex.grade_point is None or ex.grade_point == dto.grade_point)
                            and (ex.credits_earned is None or ex.credits_earned == dto.credits_earned)
                            and (ex.grace_marks_added is None or ex.grace_marks_added == dto.grace_marks_added)
                            and (ex.moderation_adjustment is None or ex.moderation_adjustment == dto.moderation_adjustment)
                        )
                        if identical:
                            is_identical_skip = True
                            _emit(row_has_err, ec.DUP_SKIPPED_IDENTICAL, IssueSeverity.WARNING, IssueCategory.DUPLICATE, "Identical subject outcome already exists (no-op skip).", "No action needed.", env=env, field_path="outcome_attempt_seq", student_ref=sref, blocks=False)
                        else:
                            _emit(row_has_err, ec.DUP_IMMUTABLE_CONFLICT, IssueSeverity.ERROR, IssueCategory.DUPLICATE, "Outcome already exists with different values; outcomes are immutable.", "Append a new outcome_type/outcome_attempt_seq revision.", env=env, field_path="outcome_attempt_seq", student_ref=sref)

        # --- SemesterSnapshotInputDTO ---
        elif isinstance(dto, SemesterSnapshotInputDTO):
            dup_key = ("Semester_Snapshot_Inputs", dto.anonymous_student_id, dto.semester_label, dto.cutoff_checkpoint_code)
            if checkpoint_codes and dto.cutoff_checkpoint_code not in checkpoint_codes:
                _emit(row_has_err, ec.CFG_UNKNOWN_CHECKPOINT, IssueSeverity.ERROR, IssueCategory.CONFIG, f"cutoff_checkpoint_code '{dto.cutoff_checkpoint_code}' not defined in config.", f"Choose one of: {', '.join(sorted(checkpoint_codes))}.", env=env, field_path="cutoff_checkpoint_code", student_ref=sref)
            if scale_max is not None:
                for fname in ("prior_sgpa_last_term", "prior_cgpa"):
                    val = getattr(dto, fname)
                    if val is not None and val > scale_max:
                        _emit(row_has_err, ec.SCHEMA_VALUE_OUT_OF_RANGE, IssueSeverity.ERROR, IssueCategory.SCHEMA, f"{fname} ({val}) exceeds scale_max ({scale_max}).", f"Ensure {fname} <= {scale_max}.", env=env, field_path=fname, student_ref=sref)
            if dto.prior_outcomes_as_of_date and dto.prior_outcomes_as_of_date > dto.cutoff_date:
                _emit(row_has_err, ec.TEMP_POST_CUTOFF_LEAKAGE, IssueSeverity.ERROR, IssueCategory.TEMPORAL, f"prior_outcomes_as_of_date ({dto.prior_outcomes_as_of_date}) is after cutoff_date ({dto.cutoff_date}).", "Include only prior outcomes published <= cutoff_date.", env=env, field_path="prior_outcomes_as_of_date", student_ref=sref)
            if all(x is not None for x in (dto.total_components_due_to_cutoff, dto.total_components_scored_to_cutoff, dto.total_components_absent_to_cutoff, dto.total_components_pending_to_cutoff)):
                subtotal = (dto.total_components_scored_to_cutoff or 0) + (dto.total_components_absent_to_cutoff or 0) + (dto.total_components_pending_to_cutoff or 0)
                if subtotal > (dto.total_components_due_to_cutoff or 0):
                    _emit(row_has_err, ec.ACAD_COMPONENT_COUNTS_MISMATCH, IssueSeverity.ERROR, IssueCategory.ACADEMIC, f"scored + absent + pending ({subtotal}) exceeds total_components_due_to_cutoff ({dto.total_components_due_to_cutoff}).", "Verify component counts and keep exempt components separate.", env=env, field_path="total_components_due_to_cutoff", student_ref=sref)

        # --- FinalSemesterOutcomeDTO ---
        elif isinstance(dto, FinalSemesterOutcomeDTO):
            dup_key = ("Final_Semester_Outcomes", dto.anonymous_student_id, dto.semester_label, dto.outcome_revision_seq)
            if not _has_sem_enrollment(dto.anonymous_student_id, dto.semester_label):
                _emit(row_has_err, ec.REF_COMPOSITE_FK_NOT_FOUND, IssueSeverity.ERROR, IssueCategory.REFERENCE, f"Semester enrollment ({dto.anonymous_student_id}, {dto.semester_label}) not found.", "Include the student in Semester_Snapshot_Inputs or import enrollment first.", env=env, field_path="semester_label", student_ref=sref)
            if dto.credits_earned > dto.credits_registered:
                _emit(row_has_err, ec.ACAD_CREDITS_EXCEED_REGISTERED, IssueSeverity.ERROR, IssueCategory.ACADEMIC, f"credits_earned ({dto.credits_earned}) exceeds credits_registered ({dto.credits_registered}).", "Correct credits_earned <= credits_registered.", env=env, field_path="credits_earned", student_ref=sref)
            if scale_max is not None:
                for fname in ("sgpa", "cgpa_after_term"):
                    val = getattr(dto, fname)
                    if val is not None and val > scale_max:
                        _emit(row_has_err, ec.SCHEMA_VALUE_OUT_OF_RANGE, IssueSeverity.ERROR, IssueCategory.SCHEMA, f"{fname} ({val}) exceeds scale_max ({scale_max}).", f"Ensure {fname} <= {scale_max}.", env=env, field_path=fname, student_ref=sref)
            # M-2: Enforce rev=1 <=> initial_declaration in BOTH directions.
            if dto.is_initial_declaration and (dto.outcome_revision_seq != 1 or dto.outcome_event_type != OutcomeEventType.INITIAL_DECLARATION):
                _emit(row_has_err, ec.ACAD_INVALID_ATTEMPT_FLAGS, IssueSeverity.ERROR, IssueCategory.ACADEMIC, "is_initial_declaration=TRUE requires outcome_revision_seq=1 and outcome_event_type='initial_declaration'.", "Use outcome_revision_seq >= 2 and is_initial_declaration=FALSE for revisions.", env=env, field_path="is_initial_declaration", student_ref=sref)
            elif dto.outcome_revision_seq == 1 and (dto.outcome_event_type != OutcomeEventType.INITIAL_DECLARATION or not dto.is_initial_declaration):
                _emit(row_has_err, ec.ACAD_INVALID_ATTEMPT_FLAGS, IssueSeverity.ERROR, IssueCategory.ACADEMIC, "outcome_revision_seq=1 must have outcome_event_type='initial_declaration' and is_initial_declaration=TRUE.", "Record revaluation/supplementary/correction updates with outcome_revision_seq >= 2.", env=env, field_path="outcome_event_type", student_ref=sref)
            if dto.is_initial_declaration:
                sk = (dto.anonymous_student_id, dto.semester_label)
                if sk in seen_initial_sem_outcome:
                    _emit(row_has_err, ec.DUP_SINGLE_PRIMARY_VIOLATION, IssueSeverity.ERROR, IssueCategory.DUPLICATE, "Multiple is_initial_declaration=TRUE outcomes found for the same student and semester.", "Keep only revision 1 as is_initial_declaration=TRUE.", env=env, field_path="is_initial_declaration", student_ref=sref)
                seen_initial_sem_outcome.add(sk)
            if reference_provider and institution_id:
                existing_sem = reference_provider.get_existing_semester_outcomes(institution_id, dto.anonymous_student_id, dto.semester_label)
                for ex in existing_sem:
                    if ex.outcome_revision_seq == dto.outcome_revision_seq:
                        # M-2: Full immutable comparison across GPA, credits, and subject counts.
                        identical = (
                            ex.semester_result_status == dto.semester_result_status.value
                            and ex.sgpa == dto.sgpa
                            and (ex.cgpa_after_term is None or ex.cgpa_after_term == dto.cgpa_after_term)
                            and (ex.credits_earned is None or ex.credits_earned == dto.credits_earned)
                            and (ex.subjects_passed is None or ex.subjects_passed == dto.subjects_passed)
                            and (ex.subjects_failed is None or ex.subjects_failed == dto.subjects_failed)
                        )
                        if identical:
                            is_identical_skip = True
                            _emit(row_has_err, ec.DUP_SKIPPED_IDENTICAL, IssueSeverity.WARNING, IssueCategory.DUPLICATE, f"Semester outcome revision {dto.outcome_revision_seq} already exists with identical values (no-op skip).", "No action needed.", env=env, field_path="outcome_revision_seq", student_ref=sref, blocks=False)
                        else:
                            _emit(row_has_err, ec.DUP_IMMUTABLE_CONFLICT, IssueSeverity.ERROR, IssueCategory.DUPLICATE, f"Semester outcome revision {dto.outcome_revision_seq} already exists with different values; revisions are immutable.", "Append a new outcome_revision_seq for revaluation/supplementary/correction.", env=env, field_path="outcome_revision_seq", student_ref=sref)
                    elif dto.is_initial_declaration and ex.is_initial_declaration:
                        _emit(row_has_err, ec.DUP_SINGLE_PRIMARY_VIOLATION, IssueSeverity.ERROR, IssueCategory.DUPLICATE, "Initial semester declaration already exists in DB.", "Append a revision with outcome_revision_seq >= 2 and is_initial_declaration=FALSE.", env=env, field_path="is_initial_declaration", student_ref=sref)

        # --- EnrollmentStatusEventDTO / SemesterStatusEventDTO ---
        elif isinstance(dto, EnrollmentStatusEventDTO):
            if not _has_enrollment(dto.anonymous_student_id, dto.offering_code):
                _emit(row_has_err, ec.REF_COMPOSITE_FK_NOT_FOUND, IssueSeverity.ERROR, IssueCategory.REFERENCE, f"Enrollment ({dto.anonymous_student_id}, {dto.offering_code}) not found.", "Register student enrollment first.", env=env, field_path="offering_code", student_ref=sref)
        elif isinstance(dto, SemesterStatusEventDTO):
            if not _has_sem_enrollment(dto.anonymous_student_id, dto.semester_label):
                _emit(row_has_err, ec.REF_COMPOSITE_FK_NOT_FOUND, IssueSeverity.WARNING, IssueCategory.REFERENCE, f"Semester enrollment ({dto.anonymous_student_id}, {dto.semester_label}) not found in batch or DB.", "Verify semester_label or load Semester_Snapshot_Inputs first.", env=env, field_path="semester_label", student_ref=sref, blocks=False)

        if dup_key is not None:
            if dup_key in seen_keys:
                prev = seen_keys[dup_key]
                _emit(
                    row_has_err,
                    ec.DUP_INTRA_BATCH_KEY,
                    IssueSeverity.ERROR,
                    IssueCategory.DUPLICATE,
                    f"Duplicate record key in batch (conflicts with row {prev.location.row_number}).",
                    "Remove the duplicate row or increment attempt_seq / outcome_revision_seq for a legitimate new event.",
                    env=env,
                    student_ref=sref,
                )
            else:
                seen_keys[dup_key] = env

        if is_identical_skip:
            skipped_identical += 1
        elif not row_has_err[0]:
            valid_count_envelopes.append(env)

    return valid_count_envelopes, skipped_identical
