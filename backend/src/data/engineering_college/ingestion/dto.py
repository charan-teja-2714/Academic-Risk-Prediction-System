"""Canonical Pydantic v2 DTOs for Engineering College academic data ingestion.

Aligned verbatim with schema v0.3.0-draft and templates v0.3.1:
- extra="forbid" rejects unapproved/unexpected fields.
- Preserves null vs 0 strictly (never coerces missing marks/attendance to 0).
- Preserves exact approved revision/attempt names: attempt_seq (>= 1, NO arbitrary max),
  outcome_attempt_seq (>= 1), outcome_revision_seq (>= 1).
- Preserves pseudonymous anonymous_student_id tokens only.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .enums import (
    AggregationRule,
    AttendanceDataStatus,
    AttendanceScope,
    AttemptStatus,
    ComponentCategory,
    CondonationStatus,
    CurriculumBucket,
    DataCompletenessTier,
    DerivationMode,
    DetentionReason,
    EnrollmentType,
    EntryType,
    ExportMode,
    MissingGradedAtPolicy,
    OutcomeEventType,
    OutcomeType,
    PriorMissingReason,
    ResultStatus,
    ScaleType,
    SemesterResultStatus,
    SemesterStatus,
    SourceChannel,
    SubjectStatus,
    SubjectType,
    TemplateScope,
)
from .normalization import ANON_ID_RE, CODE_RE, COMPONENT_CODE_RE


class _StrictDTO(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, use_enum_values=False)


class SourceProvenance(_StrictDTO):
    source_channel: SourceChannel
    institution_id: str | None = None
    institution_code: str | None = None
    regulation_code: str | None = None
    template_scope: TemplateScope
    template_version: str | None = None
    schema_version: str = "0.3.0-draft"
    original_filename: str | None = None
    file_sha256: str | None = None
    submitted_by_faculty_id: str | None = None
    idempotency_key: str | None = None


class SourceLocation(_StrictDTO):
    sheet_name: str | None = None
    row_number: int | None = Field(default=None, ge=1)
    item_id: str | None = None


class BatchMetadataDTO(_StrictDTO):
    institution_code: str
    regulation_code: str | None = None
    academic_year: str | None = None
    semester_label: str | None = None
    template_version: str | None = None
    schema_version: str = "0.3.0-draft"
    export_mode: ExportMode | None = None
    cutoff_checkpoint_code: str | None = None
    cutoff_date: dt.date | None = None
    missing_graded_at_policy: MissingGradedAtPolicy | None = None
    scale_type: ScaleType | None = None
    scale_max: float | None = Field(default=None, gt=0)
    attendance_min_pct_applied: float | None = Field(default=None, ge=0, le=100)
    source_subject_batch_ref: str | None = None
    derivation_mode: DerivationMode | None = None
    deidentification_version: str | None = None
    ethics_approval_ref: str | None = None
    exported_by_role: str | None = None
    notes: str | None = None


class CourseOfferingDTO(_StrictDTO):
    offering_code: str
    department_code: str
    programme_code: str
    batch_code: str | None = None
    section_code: str | None = None
    semester_label: str
    subject_code: str
    subject_name: str
    curriculum_bucket: CurriculumBucket
    subject_type: SubjectType
    credits: float = Field(ge=0)
    is_credit_bearing: bool
    blocks_promotion_if_failed: bool
    has_external_exam: bool
    internal_weight_pct: float = Field(ge=0, le=100)
    external_weight_pct: float = Field(ge=0, le=100)
    internal_max_marks: float = Field(ge=0)
    external_max_marks: float = Field(ge=0)

    @field_validator("offering_code", "department_code", "programme_code", "subject_code")
    @classmethod
    def _check_code(cls, v: str) -> str:
        if not CODE_RE.match(v):
            raise ValueError(f"Code must match {CODE_RE.pattern}")
        return v


class AssessmentComponentDTO(_StrictDTO):
    offering_code: str
    component_code: str
    component_label: str
    category: ComponentCategory
    max_score: float | None = Field(default=None, ge=0)
    weight_within_internal_pct: float | None = Field(default=None, ge=0, le=100)
    weight_within_total_pct: float | None = Field(default=None, ge=0, le=100)
    is_external_final: bool
    is_mandatory: bool
    min_pass_pct: float | None = Field(default=None, ge=0, le=100)
    aggregation_rule: AggregationRule
    best_of_group: str | None = None
    best_k: int | None = Field(default=None, ge=1)
    scaling_target: float | None = Field(default=None, gt=0)
    scheduled_date: dt.date
    publish_date: dt.date | None = None

    @field_validator("offering_code")
    @classmethod
    def _check_offering(cls, v: str) -> str:
        if not CODE_RE.match(v):
            raise ValueError(f"offering_code must match {CODE_RE.pattern}")
        return v

    @field_validator("component_code")
    @classmethod
    def _check_comp(cls, v: str) -> str:
        if not COMPONENT_CODE_RE.match(v):
            raise ValueError(f"component_code must match {COMPONENT_CODE_RE.pattern}")
        return v


class StudentEnrollmentDTO(_StrictDTO):
    anonymous_student_id: str
    offering_code: str
    programme_code: str
    department_code: str
    applicable_regulation_code: str
    entry_type: EntryType
    starting_semester_index: int = Field(ge=1)
    attempt_number: int = Field(ge=1)
    enrollment_type: EnrollmentType
    previous_offering_code: str | None = None
    enrollment_date: dt.date
    prior_cgpa: float | None = Field(default=None, ge=0)
    prior_last_sgpa: float | None = Field(default=None, ge=0)
    prior_active_backlogs: int | None = Field(default=None, ge=0)
    prior_outcomes_as_of_date: dt.date | None = None
    prior_missing_reason: PriorMissingReason

    @field_validator("anonymous_student_id")
    @classmethod
    def _check_anon_id(cls, v: str) -> str:
        if not ANON_ID_RE.match(v):
            raise ValueError(f"anonymous_student_id must match {ANON_ID_RE.pattern}")
        return v

    @field_validator("offering_code", "programme_code", "department_code", "applicable_regulation_code")
    @classmethod
    def _check_codes(cls, v: str) -> str:
        if not CODE_RE.match(v):
            raise ValueError(f"Code must match {CODE_RE.pattern}")
        return v


class AttendanceSnapshotDTO(_StrictDTO):
    anonymous_student_id: str
    offering_code: str
    checkpoint_code: str | None = None
    attendance_scope: AttendanceScope
    period_start_date: dt.date
    as_of_date: dt.date
    classes_conducted: int | None = Field(default=None, ge=0)
    classes_attended: int | None = Field(default=None, ge=0)
    classes_approved_leave: int | None = Field(default=None, ge=0)
    condonation_status: CondonationStatus
    attendance_pct_raw: float | None = Field(default=None, ge=0, le=100)
    attendance_data_status: AttendanceDataStatus

    @field_validator("anonymous_student_id")
    @classmethod
    def _check_anon_id(cls, v: str) -> str:
        if not ANON_ID_RE.match(v):
            raise ValueError(f"anonymous_student_id must match {ANON_ID_RE.pattern}")
        return v


class AssessmentMarkDTO(_StrictDTO):
    anonymous_student_id: str
    offering_code: str
    component_code: str
    attempt_seq: int = Field(ge=1)  # NO arbitrary upper bound per Task 8.2 / schema v0.3.0-draft
    is_initial_attempt: bool
    is_retake: bool
    retake_date: dt.date | None = None
    raw_score: float | None = Field(default=None, ge=0)
    max_score_at_entry: float | None = Field(default=None, gt=0)
    attempt_status: AttemptStatus
    submitted_date: dt.date | None = None
    graded_date: dt.date | None = None

    @field_validator("anonymous_student_id")
    @classmethod
    def _check_anon_id(cls, v: str) -> str:
        if not ANON_ID_RE.match(v):
            raise ValueError(f"anonymous_student_id must match {ANON_ID_RE.pattern}")
        return v


class EnrollmentStatusEventDTO(_StrictDTO):
    anonymous_student_id: str
    offering_code: str
    status: SubjectStatus
    effective_date: dt.date
    reason_code: str | None = None


class SemesterStatusEventDTO(_StrictDTO):
    anonymous_student_id: str
    semester_label: str
    status: SemesterStatus
    effective_date: dt.date
    reason_code: str | None = None


class FinalSubjectOutcomeDTO(_StrictDTO):
    anonymous_student_id: str
    offering_code: str
    outcome_type: OutcomeType
    outcome_attempt_seq: int = Field(ge=1)
    is_primary_first_sit: bool
    internal_final_score: float | None = Field(default=None, ge=0)
    external_final_score: float | None = Field(default=None, ge=0)
    grace_marks_added: float = Field(ge=0)
    moderation_adjustment: float
    total_score_raw: float | None = Field(default=None, ge=0)
    total_score_pct: float | None = Field(default=None, ge=0, le=100)
    letter_grade: str | None = None
    grade_point: float | None = Field(default=None, ge=0)
    credits_earned: float = Field(ge=0)
    result_status: ResultStatus
    outcome_recorded_date: dt.date


class SemesterSnapshotInputDTO(_StrictDTO):
    anonymous_student_id: str
    semester_label: str
    cutoff_checkpoint_code: str
    cutoff_date: dt.date
    programme_code: str
    department_code: str
    batch_code: str
    regulation_code: str
    program_semester_number: int = Field(ge=1)
    entry_type: EntryType
    gap_semesters_count: int = Field(ge=0)
    registered_subject_count: int = Field(ge=1)
    registered_credits: float = Field(ge=0)
    theory_subject_count: int | None = Field(default=None, ge=0)
    lab_subject_count: int | None = Field(default=None, ge=0)
    backlog_repeat_subject_count: int | None = Field(default=None, ge=0)
    backlog_repeat_credits: float | None = Field(default=None, ge=0)
    prior_completed_semesters: int = Field(ge=0)
    prior_sgpa_last_term: float | None = Field(default=None, ge=0)
    prior_cgpa: float | None = Field(default=None, ge=0)
    prior_active_backlogs: int | None = Field(default=None, ge=0)
    prior_total_failed_attempts: int | None = Field(default=None, ge=0)
    prior_outcomes_as_of_date: dt.date | None = None
    prior_missing_reason: PriorMissingReason
    mean_subject_attendance_pct: float | None = Field(default=None, ge=0, le=100)
    min_subject_attendance_pct: float | None = Field(default=None, ge=0, le=100)
    credit_weighted_attendance_pct: float | None = Field(default=None, ge=0, le=100)
    subjects_below_attendance_min_count: int | None = Field(default=None, ge=0)
    subjects_below_condonation_min_count: int | None = Field(default=None, ge=0)
    subjects_missing_attendance_count: int | None = Field(default=None, ge=0)
    mean_internal_pct_conducted: float | None = Field(default=None, ge=0, le=100)
    credit_weighted_internal_pct_conducted: float | None = Field(default=None, ge=0, le=100)
    min_subject_internal_pct: float | None = Field(default=None, ge=0, le=100)
    std_subject_internal_pct: float | None = Field(default=None, ge=0)
    total_components_due_to_cutoff: int | None = Field(default=None, ge=0)
    total_components_scored_to_cutoff: int | None = Field(default=None, ge=0)
    total_components_absent_to_cutoff: int | None = Field(default=None, ge=0)
    total_components_pending_to_cutoff: int | None = Field(default=None, ge=0)
    total_components_exempt_to_cutoff: int | None = Field(default=None, ge=0)
    mean_lab_pct_conducted: float | None = Field(default=None, ge=0, le=100)
    mean_theory_pct_conducted: float | None = Field(default=None, ge=0, le=100)
    data_completeness_tier: DataCompletenessTier
    missing_data_notes: str | None = None


class FinalSemesterOutcomeDTO(_StrictDTO):
    anonymous_student_id: str
    semester_label: str
    outcome_revision_seq: int = Field(ge=1)  # Approved schema v0.3.0-draft name
    outcome_event_type: OutcomeEventType
    is_initial_declaration: bool
    sgpa: float | None = Field(default=None, ge=0)
    cgpa_after_term: float | None = Field(default=None, ge=0)
    credits_registered: float = Field(ge=0)
    credits_earned: float = Field(ge=0)
    subjects_passed: int = Field(ge=0)
    subjects_failed: int = Field(ge=0)
    new_backlogs_count: int = Field(ge=0)
    cumulative_backlogs_after_term: int = Field(ge=0)
    semester_result_status: SemesterResultStatus
    detention_reason: DetentionReason | None = None
    outcome_recorded_date: dt.date


ENTITY_DTO_MAP: dict[str, type[BaseModel]] = {
    "Subjects_Offerings": CourseOfferingDTO,
    "Assessment_Components": AssessmentComponentDTO,
    "Student_Enrollments": StudentEnrollmentDTO,
    "Attendance_Snapshots": AttendanceSnapshotDTO,
    "Assessment_Marks": AssessmentMarkDTO,
    "Enrollment_Status_Audit": EnrollmentStatusEventDTO,
    "Semester_Status_Audit": SemesterStatusEventDTO,
    "Final_Outcomes_TargetOnly": FinalSubjectOutcomeDTO,
    "Semester_Snapshot_Inputs": SemesterSnapshotInputDTO,
    "Final_Semester_Outcomes": FinalSemesterOutcomeDTO,
}


class RawRecordEnvelope(BaseModel):
    """Normalized-ready wrapper emitted identically by Excel and Manual-entry adapters."""

    model_config = ConfigDict(extra="forbid")

    entity_type: str
    location: SourceLocation
    raw_data: dict[str, Any]
    parsed_dto: BaseModel | None = None


class CanonicalIngestionBatch(BaseModel):
    """Source-independent ingestion payload consumed by the shared validation pipeline."""

    model_config = ConfigDict(extra="forbid")

    ingestion_batch_id: str
    provenance: SourceProvenance
    metadata: BatchMetadataDTO | None = None
    raw_metadata: dict[str, Any] = Field(default_factory=dict)
    records: list[RawRecordEnvelope] = Field(default_factory=list)
    adapter_issues: list[Any] = Field(default_factory=list)
    blank_rows_skipped: int = 0

