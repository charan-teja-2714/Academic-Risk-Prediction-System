"""Unified source-independent validation pipeline (Stages 1-9, zero DB writes)."""

from __future__ import annotations

from typing import Any

from . import error_codes as ec
from .dto import CanonicalIngestionBatch
from .enums import BatchStatus, IssueCategory, IssueSeverity
from .normalization import compute_canonical_payload_hash
from .reference_provider import ReferenceDataProvider
from .validation_result import BatchValidationResult, IngestionCounts, IngestionIssue
from .validators import (
    normalize_and_parse_metadata,
    normalize_and_parse_records,
    validate_domain_stages,
    validate_institution_config_stage,
)

MAX_INLINE_ISSUES = 500


def validate_ingestion_batch(
    batch: CanonicalIngestionBatch,
    *,
    institution_config: dict[str, Any] | None = None,
    reference_provider: ReferenceDataProvider | None = None,
    authorized_institution_code: str | None = None,
    require_active_config: bool = False,
) -> BatchValidationResult:
    """Validate an Excel or Manual CanonicalIngestionBatch without persisting canonical data."""
    issues: list[IngestionIssue] = [
        i for i in batch.adapter_issues if isinstance(i, IngestionIssue)
    ]

    # H-2: Reject empty batches explicitly (never mark 0-record batches STAGED_READY)
    if len(batch.records) == 0:
        issues.append(
            IngestionIssue(
                error_code=ec.SCHEMA_REQUIRED_FIELD_MISSING,
                severity=IssueSeverity.ERROR,
                category=IssueCategory.SCHEMA,
                field_path="records",
                message="Submitted batch contains zero data records.",
                suggested_correction="Provide at least one academic record before submitting for validation.",
                blocks_submission=True,
            )
        )

    # Stage 1: Duplicate committed file checksum check (Excel uploads with file_sha256)
    institution_id = batch.provenance.institution_id
    if (
        batch.provenance.file_sha256
        and institution_id
        and reference_provider is not None
        and reference_provider.file_sha256_committed(institution_id, batch.provenance.file_sha256)
    ):
        issues.append(
            IngestionIssue(
                error_code=ec.DUP_BATCH_ALREADY_COMMITTED,
                severity=IssueSeverity.ERROR,
                category=IssueCategory.DUPLICATE,
                field_path="file_sha256",
                message="An identical workbook (matching SHA-256) has already been committed for this institution.",
                suggested_correction="Do not re-upload an already committed workbook; submit only new or revised records.",
                blocks_submission=True,
            )
        )

    # Stages 2-3: Normalization & strict canonical DTO validation
    metadata = normalize_and_parse_metadata(batch.raw_metadata, issues)
    batch.metadata = metadata
    structurally_valid = normalize_and_parse_records(batch, issues)

    # Stage 4: Institution configuration validation (reuses Task 6 validator + checksum & tenant checks)
    scale_max, checkpoint_codes, verified_config_checksum = validate_institution_config_stage(
        batch,
        metadata,
        institution_config,
        institution_id=institution_id,
        reference_provider=reference_provider,
        require_active_config=require_active_config,
        authorized_institution_code=authorized_institution_code,
        issues=issues,
    )

    # Stages 5-8: Reference/FK, academic rules, duplicates/revisions, PII & temporal leakage
    academically_valid, skipped_identical = validate_domain_stages(
        envelopes=structurally_valid,
        metadata=metadata,
        institution_id=institution_id,
        reference_provider=reference_provider,
        scale_max=scale_max,
        checkpoint_codes=checkpoint_codes,
        require_active_config=require_active_config,
        issues=issues,
    )

    # M-6: Compute deterministic canonical payload digest (distinct from raw Excel file_sha256!)
    canonical_payload = {
        "source_channel": batch.provenance.source_channel.value,
        "template_scope": batch.provenance.template_scope.value,
        "metadata": metadata.model_dump(mode="json") if metadata else None,
        "records": [
            {
                "entity_type": env.entity_type,
                "data": env.parsed_dto.model_dump(mode="json") if env.parsed_dto else env.raw_data,
            }
            for env in batch.records
        ],
    }
    canonical_payload_sha256 = compute_canonical_payload_hash(canonical_payload)

    # Stage 9: Structured result assembly (zero persistence)
    blocking_count = sum(1 for i in issues if i.blocks_submission)
    warning_count = sum(1 for i in issues if i.severity == IssueSeverity.WARNING)
    can_submit = blocking_count == 0
    status = BatchStatus.STAGED_READY if can_submit else BatchStatus.VALIDATION_FAILED
    truncated = len(issues) > MAX_INLINE_ISSUES

    return BatchValidationResult(
        ingestion_batch_id=batch.ingestion_batch_id,
        source_type=batch.provenance.source_channel,
        status=status,
        can_submit=can_submit,
        batch_policy="all_or_nothing",
        schema_version=batch.provenance.schema_version,
        config_checksum_sha256=verified_config_checksum,  # L-1: verified computed checksum from Task 6
        canonical_payload_sha256=canonical_payload_sha256,
        counts=IngestionCounts(
            parsed=len(batch.records),
            structurally_valid=len(structurally_valid),
            academically_valid=len(academically_valid),
            faculty_approved=0,
            persisted=0,
            blocking_errors=blocking_count,
            warnings=warning_count,
            skipped_identical=skipped_identical,
        ),
        issues=issues[:MAX_INLINE_ISSUES],
        issues_truncated=truncated,
        total_issue_count=len(issues),
    )
