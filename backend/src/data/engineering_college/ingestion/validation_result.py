"""Shared Task 8 validation result envelope and issue models."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .enums import BatchStatus, IssueCategory, IssueSeverity, SourceChannel


class IngestionIssue(BaseModel):
    """Unified validation issue matching docs/engineering_ingestion_error_contract.md."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    error_code: str
    severity: IssueSeverity
    category: IssueCategory
    field_path: str | None = None
    entity_type: str | None = None
    sheet_name: str | None = None
    row_number: int | None = None
    item_id: str | None = None
    student_reference: str | None = None
    message: str
    suggested_correction: str
    blocks_submission: bool

    def to_contract_dict(self) -> dict[str, Any]:
        return {
            "error_code": self.error_code,
            "severity": self.severity.value,
            "category": self.category.value,
            "entity_type": self.entity_type,
            "field_path": self.field_path,
            "sheet_name": self.sheet_name,
            "row_number": self.row_number,
            "item_id": self.item_id,
            "student_reference": self.student_reference,
            "message": self.message,
            "suggested_correction": self.suggested_correction,
            "blocks_submission": self.blocks_submission,
        }


class IngestionCounts(BaseModel):
    model_config = ConfigDict(extra="forbid")

    parsed: int = 0
    structurally_valid: int = 0
    academically_valid: int = 0
    faculty_approved: int = 0
    persisted: int = 0
    blocking_errors: int = 0
    warnings: int = 0
    skipped_identical: int = 0


class BatchValidationResult(BaseModel):
    """Structured output returned by the shared ingestion validation pipeline."""

    model_config = ConfigDict(extra="forbid")

    ingestion_batch_id: str
    source_type: SourceChannel
    status: BatchStatus
    can_submit: bool
    batch_policy: str = "all_or_nothing"
    schema_version: str = "0.3.0-draft"
    config_checksum_sha256: str | None = None
    canonical_payload_sha256: str | None = None
    counts: IngestionCounts = Field(default_factory=IngestionCounts)
    issues: list[IngestionIssue] = Field(default_factory=list)
    issues_truncated: bool = False
    total_issue_count: int = 0

    @property
    def blocking_errors(self) -> list[IngestionIssue]:
        return [i for i in self.issues if i.blocks_submission]

    @property
    def warnings(self) -> list[IngestionIssue]:
        return [i for i in self.issues if i.severity == IssueSeverity.WARNING]

    def to_contract_dict(self) -> dict[str, Any]:
        return {
            "ingestion_batch_id": self.ingestion_batch_id,
            "source_type": self.source_type.value,
            "status": self.status.value,
            "can_submit": self.can_submit,
            "batch_policy": self.batch_policy,
            "schema_version": self.schema_version,
            "config_checksum_sha256": self.config_checksum_sha256,
            "canonical_payload_sha256": self.canonical_payload_sha256,
            "counts": self.counts.model_dump(),
            "issues": [i.to_contract_dict() for i in self.issues],
            "issues_truncated": self.issues_truncated,
            "total_issue_count": self.total_issue_count,
        }

