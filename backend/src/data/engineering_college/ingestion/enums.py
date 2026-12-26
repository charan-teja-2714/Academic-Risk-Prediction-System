"""Controlled enumerations aligned with Engineering College schema v0.3.0-draft and Task 8."""

from __future__ import annotations

from enum import Enum


class SourceChannel(str, Enum):
    EXCEL_UPLOAD = "EXCEL_UPLOAD"
    MANUAL_ENTRY = "MANUAL_ENTRY"
    AI_ASSISTED = "AI_ASSISTED"  # Reserved for future Channel C; not implemented.


class IssueSeverity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class IssueCategory(str, Enum):
    FILE = "FILE"
    SHEET = "SHEET"
    SCHEMA = "SCHEMA"
    CONFIG = "CONFIG"
    REFERENCE = "REFERENCE"
    ACADEMIC = "ACADEMIC"
    DUPLICATE = "DUPLICATE"
    PRIVACY = "PRIVACY"
    TEMPORAL = "TEMPORAL"
    SYSTEM = "SYSTEM"


class BatchStatus(str, Enum):
    RECEIVED = "RECEIVED"
    PARSING = "PARSING"
    PARSE_FAILED = "PARSE_FAILED"
    VALIDATING = "VALIDATING"
    VALIDATION_FAILED = "VALIDATION_FAILED"
    STAGED_READY = "STAGED_READY"
    APPROVED = "APPROVED"
    COMMITTING = "COMMITTING"
    COMMITTED = "COMMITTED"
    COMMIT_FAILED = "COMMIT_FAILED"
    SUPERSEDED = "SUPERSEDED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


class RecordState(str, Enum):
    PARSED = "PARSED"
    STRUCTURALLY_VALID = "STRUCTURALLY_VALID"
    ACADEMICALLY_VALID = "ACADEMICALLY_VALID"
    INVALID = "INVALID"
    SKIPPED_IDENTICAL = "SKIPPED_IDENTICAL"


class TemplateScope(str, Enum):
    SUBJECT_LEVEL = "subject_level"
    SEMESTER_LEVEL = "semester_level"


# Domain enums matching config/engineering_institution_config.schema.json & v0.3.1 templates
class ExportMode(str, Enum):
    SINGLE_CHECKPOINT = "single_checkpoint"
    MULTI_CHECKPOINT = "multi_checkpoint"


class EntryType(str, Enum):
    REGULAR = "regular"
    LATERAL = "lateral"
    TRANSFER = "transfer"


class EnrollmentType(str, Enum):
    REGULAR = "regular"
    BACKLOG = "backlog"
    REPEAT = "repeat"
    IMPROVEMENT = "improvement"
    AUDIT = "audit"


class CurriculumBucket(str, Enum):
    CORE = "core"
    PROFESSIONAL_ELECTIVE = "professional_elective"
    OPEN_ELECTIVE = "open_elective"
    MINOR = "minor"
    HONORS = "honors"
    MANDATORY_NON_CREDIT = "mandatory_non_credit"


class SubjectType(str, Enum):
    THEORY = "theory"
    LABORATORY = "laboratory"
    HYBRID = "hybrid"
    PROJECT = "project"
    SEMINAR = "seminar"
    AUDIT = "audit"
    ELECTIVE = "elective"


class ComponentCategory(str, Enum):
    INTERNAL_EXAM = "internal_exam"
    ASSIGNMENT = "assignment"
    QUIZ = "quiz"
    LAB = "lab"
    PRACTICAL = "practical"
    PROJECT = "project"
    VIVA = "viva"
    SEMINAR = "seminar"
    EXTERNAL_EXAM = "external_exam"
    OTHER = "other"


class AggregationRule(str, Enum):
    SUM = "sum"
    WEIGHTED_MEAN = "weighted_mean"
    BEST_K_OF_N = "best_k_of_n"
    DROP_LOWEST = "drop_lowest"
    NONE = "none"


class AttendanceScope(str, Enum):
    CLASSROOM_THEORY = "classroom_theory"
    LABORATORY = "laboratory"
    TUTORIAL = "tutorial"
    COMBINED = "combined"


class AttendanceDataStatus(str, Enum):
    RECORDED = "recorded"
    NOT_YET_STARTED = "not_yet_started"
    PENDING_SYNC = "pending_sync"
    MISSING_UNRECORDED = "missing_unrecorded"
    EXEMPT = "exempt"


class CondonationStatus(str, Enum):
    RAW_PRE_CONDONATION = "raw_pre_condonation"
    CONDONED_ADJUSTED = "condoned_adjusted"
    UNKNOWN = "unknown"


class AttemptStatus(str, Enum):
    SCORED = "scored"
    ABSENT = "absent"
    EXEMPT = "exempt"
    PENDING_GRADING = "pending_grading"
    NOT_YET_CONDUCTED = "not_yet_conducted"
    MISSING_UNRECORDED = "missing_unrecorded"


class PriorMissingReason(str, Enum):
    NONE = "none"
    FIRST_SEMESTER_ENTRANT = "first_semester_entrant"
    LATERAL_ENTRY_NO_PRIOR_GPA = "lateral_entry_no_prior_gpa"
    LATE_RESULT_NOT_PUBLISHED = "late_result_not_published"
    MISSING_UNRECORDED = "missing_unrecorded"


class SubjectStatus(str, Enum):
    ENROLLED = "enrolled"
    ACTIVE = "active"
    APPROVED_DROP = "approved_drop"
    ACADEMIC_WITHDRAWAL = "academic_withdrawal"
    DETAINED = "detained"
    COMPLETED = "completed"


class SemesterStatus(str, Enum):
    ENROLLED = "enrolled"
    ACTIVE = "active"
    LEAVE_OF_ABSENCE = "leave_of_absence"
    MEDICAL_BREAK = "medical_break"
    WITHDRAWN = "withdrawn"
    DETAINED = "detained"
    COMPLETED = "completed"


class OutcomeType(str, Enum):
    INITIAL_REGULAR = "initial_regular"
    REVALUATION = "revaluation"
    SUPPLEMENTARY = "supplementary"
    IMPROVEMENT = "improvement"


class ResultStatus(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    ABSENT = "absent"
    WITHDRAWN = "withdrawn"
    DETAINED = "detained"
    INCOMPLETE = "incomplete"


class OutcomeEventType(str, Enum):
    INITIAL_DECLARATION = "initial_declaration"
    REVALUATION = "revaluation"
    POST_SUPPLEMENTARY = "post_supplementary"
    CORRECTION = "correction"


class SemesterResultStatus(str, Enum):
    PROMOTED = "promoted"
    PASS_ALL = "pass_all"
    PASS_WITH_BACKLOGS = "pass_with_backlogs"
    DETAINED = "detained"
    WITHDRAWN = "withdrawn"
    INCOMPLETE = "incomplete"


class DetentionReason(str, Enum):
    ATTENDANCE_SHORTAGE = "attendance_shortage"
    CREDIT_DEFICIT = "credit_deficit"
    DISCIPLINARY = "disciplinary"


class ScaleType(str, Enum):
    GPA_10 = "gpa_10"
    GPA_4 = "gpa_4"
    PERCENTAGE_100 = "percentage_100"
    CUSTOM = "custom"


class DerivationMode(str, Enum):
    COMPUTED_FROM_SUBJECT_SHEET = "computed_from_subject_sheet"
    INSTITUTION_SUPPLIED = "institution_supplied"


class DataCompletenessTier(str, Enum):
    COMPLETE = "complete"
    PARTIAL_MISSING_OPTIONAL = "partial_missing_optional"
    LIMITED_MISSING_CORE = "limited_missing_core"


class MissingGradedAtPolicy(str, Enum):
    EXCLUDE_FROM_CUTOFF_SNAPSHOT = "exclude_from_cutoff_snapshot"
    INCLUDE_WITH_WARNING = "include_with_warning"
    UNDECIDED = "undecided"

