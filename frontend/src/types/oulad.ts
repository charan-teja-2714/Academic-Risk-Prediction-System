export type CheckpointDay = 28 | 60 | 90 | 120;
export type RiskStatus = "At Risk" | "Not At Risk";
export type OutcomeLabel = "Distinction" | "Pass" | "Fail" | "Withdrawn";

export interface OuladHealthResponse {
  domain?: string;
  enabled?: boolean;
  status: string;
  models_loaded: boolean;
  checkpoints: number[];
  binary_models_count: number;
  multiclass_models_count: number;
  feature_count: number;
  dataset: string;
  is_research_prototype: boolean;
  probabilities_calibrated: boolean;
  load_error: string | null;
}

export interface CoreInputFieldSpec {
  model_feature: string;
  excel_header: string;
  section: "background" | "assessment" | "vle";
  kind: "categorical" | "integer" | "number";
  required: boolean;
  is_primary?: boolean;
  description: string;
  min_value: number | null;
  max_value: number | null;
  allowed_values: string[] | null;
  cutoff_bounded: boolean;
}

export interface EvaluationSummaryRow {
  task: string;
  cutoff_day: number;
  cohort: string;
  selected_model: string;
  selection_metric: string;
  cv_score: number;
  holdout_score: number;
  temporal_score: number;
  artifact_file: string;
}

export interface OuladModelInfoResponse {
  schema_version: string;
  dataset: {
    name: string;
    official_url: string;
    is_demo: boolean;
    is_research_prototype: boolean;
    probabilities_calibrated: boolean;
  };
  checkpoints: number[];
  binary_model: {
    algorithm: string;
    task: string;
    positive_class: number;
    class_labels: Record<string, string>;
    artifacts: Record<string, string>;
    verified_class_ordering: Record<string, number[]>;
  };
  multiclass_model: {
    algorithm: string;
    task: string;
    class_labels: Record<string, string>;
    artifacts: Record<string, string>;
    verified_class_ordering: Record<string, number[]>;
  };
  feature_schema: {
    total_model_features: number;
    numeric_count: number;
    categorical_count: number;
    all_features: string[];
    core_input_fields: CoreInputFieldSpec[];
    derived_features: string[];
    granular_optional_lms_features: string[];
    missing_value_strategy: {
      numeric: string;
      categorical: string;
    };
  };
  evaluation_summary: EvaluationSummaryRow[];
  package_versions: Record<string, string>;
  warnings: string[];
}

export interface OuladPredictionRow {
  student_reference: string;
  excel_row?: number | null;
  checkpoint_day: CheckpointDay;
  risk_status: RiskStatus;
  risk_class: number;
  risk_score: number;
  predicted_outcome: OutcomeLabel;
  outcome_class: number;
  class_scores: Record<OutcomeLabel, number>;
  probabilities_calibrated: boolean;
  calibration_warning: string;
  data_completeness: "complete_oulad" | "partial_core_oulad" | "limited_missing_vle";
  imputed_features_count: number;
  imputed_features: string[];
  derived_features: string[];
  warnings: string[];
  models: { binary: string; multiclass: string };
}

export interface IndividualPredictionResponse extends OuladPredictionRow {
  batch_id: string;
  created_at: string;
}

export interface RowValidationError {
  excel_row: number;
  student_reference: string;
  column: string;
  error: string;
}

export interface BulkValidationResponse {
  validation_id: string;
  filename: string;
  file_size_bytes: number;
  sheet_name: string;
  checkpoint_day: CheckpointDay;
  total_rows: number;
  valid_rows_count: number;
  invalid_rows_count: number;
  missing_required_columns: string[];
  unexpected_columns: string[];
  mapped_columns: Record<string, string>;
  warnings: string[];
  errors: RowValidationError[];
}

export interface BulkPredictionResponse {
  batch_id: string;
  batch_type: "bulk";
  filename: string;
  checkpoint_day: CheckpointDay;
  total_rows: number;
  valid_rows_count: number;
  invalid_rows_count: number;
  at_risk_count: number;
  not_at_risk_count: number;
  outcome_distribution: Record<OutcomeLabel, number>;
  warnings: string[];
  errors: RowValidationError[];
  probabilities_calibrated: boolean;
  calibration_warning: string;
  upload_timestamp: string;
  created_at: string;
  results: OuladPredictionRow[];
}

export interface HistoryBatchItem {
  batch_id: string;
  batch_type: "individual" | "bulk";
  filename: string | null;
  checkpoint_day: number;
  total_rows: number;
  valid_rows_count: number;
  invalid_rows_count: number;
  at_risk_count: number;
  not_at_risk_count: number;
  outcome_distribution: Record<OutcomeLabel, number>;
  created_at: string;
}

export interface HistoryActivityItem {
  student_reference: string;
  batch_id: string;
  checkpoint_day: number;
  risk_status: RiskStatus;
  risk_score: number;
  predicted_outcome: OutcomeLabel;
  created_at: string;
}

export interface HistoryResponse {
  summary: {
    total_students_evaluated: number;
    at_risk_predictions: number;
    not_at_risk_predictions: number;
    total_bulk_uploads: number;
    outcome_distribution?: Record<OutcomeLabel, number>;
  };
  batches: HistoryBatchItem[];
  recent_activity: HistoryActivityItem[];
}

export interface HistoryBatchDetail extends HistoryBatchItem {
  warnings: string[];
  errors: RowValidationError[];
  upload_timestamp: string;
  probabilities_calibrated: boolean;
  calibration_warning: string;
  results: Array<{
    excel_row: number | null;
    student_reference: string;
    checkpoint_day: number;
    risk_status: RiskStatus;
    risk_score: number;
    predicted_outcome: OutcomeLabel;
    class_scores: Record<OutcomeLabel, number>;
    data_completeness: string;
    imputed_features_count: number;
    warnings: string[];
  }>;
}

