"""Canonical DTOs, source adapters, and shared validation pipeline (no persistence)."""

from .adapters import adapt_excel_sheets, adapt_manual_records, parse_xlsx_to_sheets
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
    SourceLocation,
    SourceProvenance,
    StudentEnrollmentDTO,
)
from .enums import IssueCategory, IssueSeverity, RecordState, SourceChannel, TemplateScope
from .normalization import compute_canonical_payload_hash
from .pipeline import validate_ingestion_batch
from .reference_provider import (
    ExistingAttempt,
    ExistingSemesterOutcome,
    ExistingSubjectOutcome,
    ExplicitMappingKeyResolver,
    InMemoryReferenceProvider,
    NaturalKeyResolver,
    ReferenceDataProvider,
    SQLiteReferenceProvider,
)
from .validation_result import BatchValidationResult, IngestionCounts, IngestionIssue

__all__ = [
    "ENTITY_DTO_MAP",
    "AssessmentComponentDTO",
    "AssessmentMarkDTO",
    "AttendanceSnapshotDTO",
    "BatchMetadataDTO",
    "BatchValidationResult",
    "CanonicalIngestionBatch",
    "CourseOfferingDTO",
    "EnrollmentStatusEventDTO",
    "ExistingAttempt",
    "ExistingSemesterOutcome",
    "ExistingSubjectOutcome",
    "ExplicitMappingKeyResolver",
    "FinalSemesterOutcomeDTO",
    "FinalSubjectOutcomeDTO",
    "InMemoryReferenceProvider",
    "IngestionCounts",
    "IngestionIssue",
    "IssueCategory",
    "IssueSeverity",
    "NaturalKeyResolver",
    "RawRecordEnvelope",
    "RecordState",
    "ReferenceDataProvider",
    "SQLiteReferenceProvider",
    "SemesterSnapshotInputDTO",
    "SemesterStatusEventDTO",
    "SourceChannel",
    "SourceLocation",
    "SourceProvenance",
    "StudentEnrollmentDTO",
    "TemplateScope",
    "adapt_excel_sheets",
    "adapt_manual_records",
    "compute_canonical_payload_hash",
    "parse_xlsx_to_sheets",
    "validate_ingestion_batch",
]

