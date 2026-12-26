"""Channel B — Structured Manual Entry Adapter (zero DB writes, zero separate validator).

Maps structured form/grid submissions directly into the exact same CanonicalIngestionBatch
consumed by the shared validation pipeline.
"""

from __future__ import annotations

import uuid
from typing import Any

from .. import error_codes as ec
from ..dto import (
    ENTITY_DTO_MAP,
    CanonicalIngestionBatch,
    RawRecordEnvelope,
    SourceLocation,
    SourceProvenance,
)
from ..enums import IssueCategory, IssueSeverity, SourceChannel, TemplateScope
from ..validation_result import IngestionIssue
from .excel_adapter import SEMESTER_SHEET_HEADERS, SUBJECT_SHEET_HEADERS


def adapt_manual_records(
    *,
    entity_type: str,
    records: list[dict[str, Any]],
    metadata: dict[str, Any],
    template_scope: TemplateScope,
    institution_id: str | None = None,
    submitted_by_faculty_id: str | None = None,
    idempotency_key: str | None = None,
    ingestion_batch_id: str | None = None,
    item_ids: list[str] | None = None,
) -> CanonicalIngestionBatch:
    """Convert structured manual/grid payloads into a CanonicalIngestionBatch."""
    batch_id = ingestion_batch_id or str(uuid.uuid4())
    issues: list[IngestionIssue] = []

    if entity_type not in ENTITY_DTO_MAP:
        issues.append(
            IngestionIssue(
                error_code=ec.FILE_TEMPLATE_UNRECOGNIZED,
                severity=IssueSeverity.ERROR,
                category=IssueCategory.SCHEMA,
                entity_type=entity_type,
                message=f"Unsupported manual-entry entity type '{entity_type}'.",
                suggested_correction=f"Choose one of: {', '.join(sorted(ENTITY_DTO_MAP))}.",
                blocks_submission=True,
            )
        )
    else:
        allowed_entities = (
            set(SUBJECT_SHEET_HEADERS) if template_scope == TemplateScope.SUBJECT_LEVEL else set(SEMESTER_SHEET_HEADERS)
        )
        if entity_type not in allowed_entities:
            issues.append(
                IngestionIssue(
                    error_code=ec.FILE_MIXED_SCOPE,
                    severity=IssueSeverity.ERROR,
                    category=IssueCategory.SCHEMA,
                    entity_type=entity_type,
                    message=f"Entity '{entity_type}' is incompatible with template_scope='{template_scope.value}'.",
                    suggested_correction=f"Use a {template_scope.value} entity ({', '.join(sorted(allowed_entities))}) or switch template_scope.",
                    blocks_submission=True,
                )
            )

    envelopes: list[RawRecordEnvelope] = []
    for idx, payload in enumerate(records, start=1):
        item_id = item_ids[idx - 1] if item_ids and idx - 1 < len(item_ids) else f"item-{idx}"
        envelopes.append(
            RawRecordEnvelope(
                entity_type=entity_type,
                location=SourceLocation(sheet_name=None, row_number=idx, item_id=item_id),
                raw_data=dict(payload),
            )
        )

    provenance = SourceProvenance(
        source_channel=SourceChannel.MANUAL_ENTRY,
        institution_id=institution_id,
        institution_code=str(metadata["institution_code"]).strip() if metadata.get("institution_code") else None,
        regulation_code=str(metadata["regulation_code"]).strip() if metadata.get("regulation_code") else None,
        template_scope=template_scope,
        template_version=None,
        original_filename=None,
        file_sha256=None,  # No uploaded file; Task 9 file_sha256 decision remains documented for commit phase.
        submitted_by_faculty_id=submitted_by_faculty_id,
        idempotency_key=idempotency_key,
    )

    return CanonicalIngestionBatch(
        ingestion_batch_id=batch_id,
        provenance=provenance,
        raw_metadata=dict(metadata),
        records=envelopes,
        adapter_issues=issues,
    )

