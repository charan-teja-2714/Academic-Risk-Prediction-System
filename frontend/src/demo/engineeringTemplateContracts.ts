/**
 * Exact approved v0.3.1 template contracts and Task 8 shared validation envelope types.
 * Derived directly from:
 *   - templates/engineering_college/Subject_Level_Historical_Template_v0.3.1.xlsx
 *   - templates/engineering_college/Semester_Level_Historical_Template_v0.3.1.xlsx
 *   - docs/engineering_ingestion_error_contract.md
 */

export type ValidationSeverity = "error" | "warning" | "info";
export type ValidationCategory =
  | "FILE"
  | "SHEET"
  | "SCHEMA"
  | "CONFIG"
  | "REFERENCE"
  | "ACADEMIC"
  | "DUPLICATE"
  | "PRIVACY"
  | "TEMPORAL"
  | "SYSTEM";

export interface ValidationIssue {
  error_code: string;
  severity: ValidationSeverity;
  category: ValidationCategory;
  field_path: string | null;
  sheet_name: string | null;
  row_number: number | null;
  student_reference: string | null;
  message: string;
  suggested_correction: string;
  blocks_submission: boolean;
}

export type TemplateScope = "subject_level" | "semester_level" | "unknown";

export interface SheetContract {
  name: string;
  required: boolean;
  isDataSheet: boolean;
  headers: string[];
  requiredFields: string[];
  naturalKey?: string[];
  description: string;
}

export interface TemplateContract {
  scope: Exclude<TemplateScope, "unknown">;
  displayName: string;
  templateVersion: string;
  schemaVersion: string;
  downloadPath: string;
  downloadFilename: string;
  metadataKeys: string[];
  sheets: SheetContract[];
}

export const MAX_UPLOAD_BYTES = 15 * 1024 * 1024; // 15 MB approved limit
export const MAX_ZIP_EXPANSION_RATIO = 100; // 100x client-side guard (complements backend)
export const MAX_PREVIEW_ROWS_PER_SHEET = 15;
export const MAX_REPORTED_ISSUES = 500;

export const ALLOWED_ENUMS: Record<string, string[]> = {
  aggregation_rule: ["sum", "weighted_mean", "best_k_of_n", "drop_lowest", "none"],
  attempt_status: ["scored", "absent", "exempt", "pending_grading", "not_yet_conducted", "missing_unrecorded"],
  attendance_data_status: ["recorded", "not_yet_started", "pending_sync", "missing_unrecorded", "exempt"],
  attendance_scope: ["classroom_theory", "laboratory", "tutorial", "combined"],
  bool: ["TRUE", "FALSE"],
  category: ["internal_exam", "assignment", "quiz", "lab", "practical", "project", "viva", "seminar", "external_exam", "other"],
  checkpoint_code: ["CHECKPOINT_EARLY", "CHECKPOINT_MID", "CHECKPOINT_LATE"],
  condonation_status: ["raw_pre_condonation", "condoned_adjusted", "unknown"],
  curriculum_bucket: ["core", "professional_elective", "open_elective", "minor", "honors", "mandatory_non_credit"],
  data_completeness_tier: ["complete", "partial_missing_optional", "limited_missing_core"],
  derivation_mode: ["computed_from_subject_sheet", "institution_supplied"],
  detention_reason: ["attendance_shortage", "credit_deficit", "disciplinary"],
  enrollment_type: ["regular", "backlog", "repeat", "improvement", "audit"],
  entry_type: ["regular", "lateral", "transfer"],
  export_mode: ["single_checkpoint", "multi_checkpoint"],
  missing_graded_at_policy: [
    "exclude_from_cutoff_snapshot",
    "include_with_warning_if_scheduled_before_cutoff",
    "manual_review_required",
  ],
  outcome_event_type: ["initial_declaration", "revaluation", "post_supplementary", "correction"],
  outcome_type: ["initial_regular", "revaluation", "supplementary", "improvement"],
  prior_missing_reason: [
    "none",
    "first_semester_entrant",
    "lateral_entry_no_prior_gpa",
    "late_result_not_published",
    "missing_unrecorded",
  ],
  result_status: ["pass", "fail", "absent", "withdrawn", "detained", "incomplete"],
  scale_type: ["gpa_10", "gpa_4", "percentage_100", "custom"],
  semester_result_status: ["promoted", "pass_all", "pass_with_backlogs", "detained", "withdrawn", "incomplete"],
  semester_status: ["enrolled", "active", "leave_of_absence", "medical_break", "withdrawn", "detained", "completed"],
  subject_status: ["enrolled", "active", "approved_drop", "academic_withdrawal", "detained", "completed"],
  subject_type: ["theory", "laboratory", "hybrid", "project", "seminar", "audit", "elective"],
  term_structure: ["semester", "trimester", "quarter", "annual"],
  term_type: ["odd", "even", "summer", "trimester", "quarter", "annual"],
};

export const FORBIDDEN_PII_HEADER_PATTERN =
  /(student_?name|full_?name|first_?name|last_?name|email|phone|mobile|contact_?no|aadhaar|aadhar|pan_?no|pan_?number|roll_?no|roll_?number|date_?of_?birth|\bdob\b|address|father_?name|mother_?name)/i;

export const SUBJECT_LEVEL_TEMPLATE_CONTRACT: TemplateContract = {
  scope: "subject_level",
  displayName: "Subject-Level Historical Template v0.3.1",
  templateVersion: "0.3.1",
  schemaVersion: "0.3.0-draft",
  downloadPath: "/templates/Subject_Level_Historical_Template_v0.3.1.xlsx",
  downloadFilename: "Subject_Level_Historical_Template_v0.3.1.xlsx",
  metadataKeys: [
    "institution_code",
    "regulation_code",
    "academic_year",
    "semester_label",
    "template_version",
    "schema_version",
    "export_mode",
    "cutoff_checkpoint_code",
    "cutoff_date",
    "missing_graded_at_policy",
    "deidentification_version",
    "ethics_approval_ref",
    "exported_by_role",
    "notes",
  ],
  sheets: [
    {
      name: "Instructions",
      required: true,
      isDataSheet: false,
      headers: [],
      requiredFields: [],
      description: "Template usage guidelines",
    },
    {
      name: "Metadata",
      required: true,
      isDataSheet: false,
      headers: ["Field", "Value", "Required?", "Description"],
      requiredFields: ["Field", "Value"],
      description: "Workbook scope and regulation metadata",
    },
    {
      name: "Subjects_Offerings",
      required: true,
      isDataSheet: true,
      headers: [
        "offering_code",
        "department_code",
        "programme_code",
        "batch_code",
        "section_code",
        "semester_label",
        "subject_code",
        "subject_name",
        "curriculum_bucket",
        "subject_type",
        "credits",
        "is_credit_bearing",
        "blocks_promotion_if_failed",
        "has_external_exam",
        "internal_weight_pct",
        "external_weight_pct",
        "internal_max_marks",
        "external_max_marks",
      ],
      requiredFields: [
        "offering_code",
        "department_code",
        "programme_code",
        "semester_label",
        "subject_code",
        "subject_name",
        "subject_type",
        "credits",
      ],
      naturalKey: ["offering_code"],
      description: "Subject catalog and semester offering definitions",
    },
    {
      name: "Assessment_Components",
      required: true,
      isDataSheet: true,
      headers: [
        "offering_code",
        "component_code",
        "component_label",
        "category",
        "max_score",
        "weight_within_internal_pct",
        "weight_within_total_pct",
        "is_external_final",
        "is_mandatory",
        "min_pass_pct",
        "aggregation_rule",
        "best_of_group",
        "best_k",
        "scaling_target",
        "scheduled_date",
        "publish_date",
      ],
      requiredFields: ["offering_code", "component_code", "component_label", "category", "max_score"],
      naturalKey: ["offering_code", "component_code"],
      description: "Assessment components configured per offering",
    },
    {
      name: "Student_Enrollments",
      required: true,
      isDataSheet: true,
      headers: [
        "anonymous_student_id",
        "offering_code",
        "programme_code",
        "department_code",
        "applicable_regulation_code",
        "entry_type",
        "starting_semester_index",
        "attempt_number",
        "enrollment_type",
        "previous_offering_code",
        "enrollment_date",
        "prior_cgpa",
        "prior_last_sgpa",
        "prior_active_backlogs",
        "prior_outcomes_as_of_date",
        "prior_missing_reason",
      ],
      requiredFields: [
        "anonymous_student_id",
        "offering_code",
        "programme_code",
        "department_code",
        "entry_type",
        "enrollment_type",
      ],
      naturalKey: ["anonymous_student_id", "offering_code"],
      description: "Pseudonymous student-to-offering enrollments",
    },
    {
      name: "Attendance_Snapshots",
      required: true,
      isDataSheet: true,
      headers: [
        "anonymous_student_id",
        "offering_code",
        "checkpoint_code",
        "attendance_scope",
        "period_start_date",
        "as_of_date",
        "classes_conducted",
        "classes_attended",
        "classes_approved_leave",
        "condonation_status",
        "attendance_pct_raw",
        "attendance_data_status",
      ],
      requiredFields: [
        "anonymous_student_id",
        "offering_code",
        "checkpoint_code",
        "attendance_scope",
        "as_of_date",
        "condonation_status",
        "attendance_data_status",
      ],
      naturalKey: [
        "anonymous_student_id",
        "offering_code",
        "checkpoint_code",
        "attendance_scope",
        "as_of_date",
        "condonation_status",
      ],
      description: "Immutable dated attendance snapshots",
    },
    {
      name: "Assessment_Marks",
      required: true,
      isDataSheet: true,
      headers: [
        "anonymous_student_id",
        "offering_code",
        "component_code",
        "attempt_seq",
        "is_initial_attempt",
        "is_retake",
        "retake_date",
        "raw_score",
        "max_score_at_entry",
        "attempt_status",
        "submitted_date",
        "graded_date",
      ],
      requiredFields: [
        "anonymous_student_id",
        "offering_code",
        "component_code",
        "attempt_seq",
        "max_score_at_entry",
        "attempt_status",
      ],
      naturalKey: ["anonymous_student_id", "offering_code", "component_code", "attempt_seq"],
      description: "Assessment attempt marks (initial & retake history)",
    },
    {
      name: "Enrollment_Status_Audit",
      required: false,
      isDataSheet: true,
      headers: ["anonymous_student_id", "offering_code", "status", "effective_date", "reason_code"],
      requiredFields: ["anonymous_student_id", "offering_code", "status", "effective_date"],
      naturalKey: ["anonymous_student_id", "offering_code", "status", "effective_date"],
      description: "Historical subject enrollment status events (optional)",
    },
    {
      name: "Semester_Status_Audit",
      required: false,
      isDataSheet: true,
      headers: ["anonymous_student_id", "semester_label", "status", "effective_date", "reason_code"],
      requiredFields: ["anonymous_student_id", "semester_label", "status", "effective_date"],
      naturalKey: ["anonymous_student_id", "semester_label", "status", "effective_date"],
      description: "Historical semester status events (optional)",
    },
    {
      name: "Final_Outcomes_TargetOnly",
      required: false,
      isDataSheet: true,
      headers: [
        "anonymous_student_id",
        "offering_code",
        "outcome_type",
        "outcome_attempt_seq",
        "is_primary_first_sit",
        "internal_final_score",
        "external_final_score",
        "grace_marks_added",
        "moderation_adjustment",
        "total_score_raw",
        "total_score_pct",
        "letter_grade",
        "grade_point",
        "credits_earned",
        "result_status",
        "outcome_recorded_date",
      ],
      requiredFields: [
        "anonymous_student_id",
        "offering_code",
        "outcome_type",
        "outcome_attempt_seq",
        "result_status",
        "outcome_recorded_date",
      ],
      naturalKey: ["anonymous_student_id", "offering_code", "outcome_type", "outcome_attempt_seq"],
      description: "Post-exam target-only subject outcomes (optional)",
    },
    {
      name: "_AllowedValues",
      required: true,
      isDataSheet: false,
      headers: [],
      requiredFields: [],
      description: "Hidden dropdown lookup sheet",
    },
  ],
};

export const SEMESTER_LEVEL_TEMPLATE_CONTRACT: TemplateContract = {
  scope: "semester_level",
  displayName: "Semester-Level Historical Template v0.3.1",
  templateVersion: "0.3.1",
  schemaVersion: "0.3.0-draft",
  downloadPath: "/templates/Semester_Level_Historical_Template_v0.3.1.xlsx",
  downloadFilename: "Semester_Level_Historical_Template_v0.3.1.xlsx",
  metadataKeys: [
    "institution_code",
    "template_version",
    "schema_version",
    "scale_type",
    "scale_max",
    "attendance_min_pct_applied",
    "source_subject_batch_ref",
    "derivation_mode",
    "deidentification_version",
    "ethics_approval_ref",
    "notes",
  ],
  sheets: [
    {
      name: "Instructions",
      required: true,
      isDataSheet: false,
      headers: [],
      requiredFields: [],
      description: "Template usage guidelines",
    },
    {
      name: "Metadata",
      required: true,
      isDataSheet: false,
      headers: ["Field", "Value", "Required?", "Description"],
      requiredFields: ["Field", "Value"],
      description: "Workbook scope and scale metadata",
    },
    {
      name: "Semester_Snapshot_Inputs",
      required: true,
      isDataSheet: true,
      headers: [
        "anonymous_student_id",
        "semester_label",
        "cutoff_checkpoint_code",
        "cutoff_date",
        "programme_code",
        "department_code",
        "batch_code",
        "regulation_code",
        "program_semester_number",
        "entry_type",
        "gap_semesters_count",
        "registered_subject_count",
        "registered_credits",
        "theory_subject_count",
        "lab_subject_count",
        "backlog_repeat_subject_count",
        "backlog_repeat_credits",
        "prior_completed_semesters",
        "prior_sgpa_last_term",
        "prior_cgpa",
        "prior_active_backlogs",
        "prior_total_failed_attempts",
        "prior_outcomes_as_of_date",
        "prior_missing_reason",
        "mean_subject_attendance_pct",
        "min_subject_attendance_pct",
        "credit_weighted_attendance_pct",
        "subjects_below_attendance_min_count",
        "subjects_below_condonation_min_count",
        "subjects_missing_attendance_count",
        "mean_internal_pct_conducted",
        "credit_weighted_internal_pct_conducted",
        "min_subject_internal_pct",
        "std_subject_internal_pct",
        "total_components_due_to_cutoff",
        "total_components_scored_to_cutoff",
        "total_components_absent_to_cutoff",
        "total_components_pending_to_cutoff",
        "total_components_exempt_to_cutoff",
        "mean_lab_pct_conducted",
        "mean_theory_pct_conducted",
        "data_completeness_tier",
        "missing_data_notes",
      ],
      requiredFields: [
        "anonymous_student_id",
        "semester_label",
        "cutoff_checkpoint_code",
        "cutoff_date",
        "programme_code",
        "department_code",
        "entry_type",
      ],
      naturalKey: ["anonymous_student_id", "semester_label", "cutoff_checkpoint_code", "cutoff_date"],
      description: "Aggregated semester-level checkpoint input rows",
    },
    {
      name: "Semester_Status_Audit",
      required: false,
      isDataSheet: true,
      headers: ["anonymous_student_id", "semester_label", "status", "effective_date", "reason_code"],
      requiredFields: ["anonymous_student_id", "semester_label", "status", "effective_date"],
      naturalKey: ["anonymous_student_id", "semester_label", "status", "effective_date"],
      description: "Historical semester status events (optional)",
    },
    {
      name: "Final_Semester_Outcomes",
      required: false,
      isDataSheet: true,
      headers: [
        "anonymous_student_id",
        "semester_label",
        "outcome_revision_seq",
        "outcome_event_type",
        "is_initial_declaration",
        "sgpa",
        "cgpa_after_term",
        "credits_registered",
        "credits_earned",
        "subjects_passed",
        "subjects_failed",
        "new_backlogs_count",
        "cumulative_backlogs_after_term",
        "semester_result_status",
        "detention_reason",
        "outcome_recorded_date",
      ],
      requiredFields: [
        "anonymous_student_id",
        "semester_label",
        "outcome_revision_seq",
        "outcome_event_type",
        "semester_result_status",
        "outcome_recorded_date",
      ],
      naturalKey: ["anonymous_student_id", "semester_label", "outcome_revision_seq"],
      description: "Post-term semester outcome revisions (optional)",
    },
    {
      name: "_AllowedValues",
      required: true,
      isDataSheet: false,
      headers: [],
      requiredFields: [],
      description: "Hidden dropdown lookup sheet",
    },
  ],
};

export interface ParsedSheetSummary {
  sheet_name: string;
  present: boolean;
  required: boolean;
  is_data_sheet: boolean;
  expected_headers: string[];
  actual_headers: string[];
  missing_headers: string[];
  unexpected_headers: string[];
  data_row_count: number;
  valid_row_count: number;
  invalid_row_count: number;
  preview_rows: Array<{ excel_row: number; values: Record<string, string | number | boolean | null> }>;
}

export interface WorkbookValidationReport {
  source_type: "EXCEL_UPLOAD";
  filename: string;
  file_size_bytes: number;
  status: "PREVIEW_READY" | "VALIDATION_FAILED";
  can_submit: false; // Frontend demonstration never commits to SQLite
  detected_scope: TemplateScope;
  detected_template_name: string;
  schema_version: string;
  template_version_cell: string | null;
  sheet_names: string[];
  sheet_summaries: ParsedSheetSummary[];
  counts: {
    total_data_rows: number;
    valid_rows: number;
    invalid_rows: number;
    blocking_errors: number;
    warnings: number;
    info: number;
  };
  issues: ValidationIssue[];
  issues_truncated: boolean;
  total_issue_count: number;
  checked_at: string;
  parsing_mode: "browser_ooxml_preview";
}

