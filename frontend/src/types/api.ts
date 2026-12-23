export type RiskCategory = "Low" | "Moderate" | "High";

export interface SchemaColumnConfig {
  name: string;
  display_name: string;
  role: "identifier" | "metadata" | "feature";
  data_type: "string" | "float" | "int";
  required: boolean;
  unique: boolean;
  is_attendance: boolean;
  integer_only: boolean;
  min_value: number | null;
  max_value: number | null;
  model_min: number | null;
  model_max: number | null;
  unit: string;
  aliases: string[];
  description: string;
}

export interface AcademicSchemaConfig {
  schema_version: string;
  schema_name: string;
  description: string;
  max_file_size_mb: number;
  allowed_extensions: string[];
  max_missing_required_pct_warning: number;
  allow_imputation_for_missing_features: boolean;
  target_column: string;
  risk_labels: string[];
  risk_thresholds_documentation: {
    high_risk_lt?: number;
    moderate_risk_lt?: number;
    note?: string;
  };
  columns: SchemaColumnConfig[];
}

export interface ValidationIssue {
  severity: "error" | "warning" | "info";
  rule: string;
  column: string | null;
  row: number | null;
  student_id: string | null;
  value: string | null;
  message: string;
}

export interface ValidationCheckSummary {
  check_name: string;
  rule_code: string;
  status: "passed" | "warning" | "failed";
  issue_count: number;
  summary: string;
}

export interface ColumnMappingEntry {
  canonical_name: string;
  display_name: string;
  role: string;
  required: boolean;
  matched_header: string | null;
  match_type: "exact" | "alias" | "override" | "missing";
  raw_range: string | null;
  scale_conversion: string | null;
}

export interface UploadValidationResponse {
  upload_id: string;
  filename: string;
  file_size_bytes: number;
  available_sheets: string[];
  selected_sheet: string | null;
  is_demo: boolean;
  total_rows: number;
  valid_row_count: number;
  rows_with_errors: number;
  rows_with_warnings: number;
  error_count: number;
  warning_count: number;
  can_process: boolean;
  status: "validated" | "invalid" | "processed";
  checks: ValidationCheckSummary[];
  column_mappings: ColumnMappingEntry[];
  available_headers: string[];
  extra_columns: string[];
  scale_conversions: string[];
  issues: ValidationIssue[];
  issues_truncated: boolean;
  preview_rows: Record<string, unknown>[];
  schema_version: string;
  created_at: string;
}

export interface BatchListItem {
  batch_id: string;
  upload_id: string | null;
  label: string;
  filename: string;
  model_version: string;
  classifier_algorithm: string;
  regressor_algorithm: string;
  is_demo: boolean;
  academic_level: string;
  dataset_source_label: string;
  disclaimer: string;
  student_count: number;
  risk_counts: Record<RiskCategory, number>;
  avg_predicted_score: number;
  avg_attendance_pct: number | null;
  imputed_cell_count: number;
  created_at: string;
}

export interface BatchSummaryResponse extends BatchListItem {
  schema_version: string;
  score_histogram: { range: string; count: number }[];
  program_breakdown: { program: string; Low: number; Moderate: number; High: number }[];
  scatter_points: {
    record_id: number | null;
    student_id: string;
    student_name: string;
    attendance_pct: number | null;
    predicted_final_score: number;
    prob_high: number;
    risk_category: RiskCategory;
  }[];
  mean_abs_shap_global: { feature: string; display_name: string; mean_abs_shap: number }[];
}

export interface StudentListItem {
  record_id: number;
  batch_id: string;
  student_id: string;
  student_name: string;
  program: string | null;
  semester: string | null;
  section: string | null;
  attendance_pct: number | null;
  internal_assessment_1: number | null;
  internal_assessment_2: number | null;
  assignment_avg: number | null;
  quiz_avg: number | null;
  lab_score: number | null;
  previous_gpa: number | null;
  prior_backlogs: number | null;
  predicted_final_score: number;
  predicted_risk_category: RiskCategory;
  prob_low: number;
  prob_moderate: number;
  prob_high: number;
  elevated_risk_prob: number;
  top_risk_driver: string | null;
  top_protective_driver: string | null;
  has_imputed_values: boolean;
}

export interface PaginatedStudentsResponse {
  batch_id: string;
  total: number;
  page: number;
  page_size: number;
  available_programs: string[];
  available_sections: string[];
  items: StudentListItem[];
}

export interface ShapFeatureContribution {
  feature: string;
  display_name: string;
  raw_value: number | null;
  model_value: number | null;
  unit: string;
  was_imputed: boolean;
  shap_value: number;
  direction: "increases_risk" | "reduces_risk" | "increases_score" | "reduces_score" | "neutral";
}

export interface StudentDetailResponse {
  record_id: number;
  batch_id: string;
  batch_label: string;
  filename: string;
  is_demo: boolean;
  disclaimer: string;
  model_version: string;
  classifier_algorithm: string;
  regressor_algorithm: string;
  student_id: string;
  student_name: string;
  program: string | null;
  semester: string | null;
  section: string | null;
  raw_features: Record<string, number | null>;
  normalized_features: Record<string, number | null>;
  feature_metadata: Record<string, { display_name: string; model_min: number | null; model_max: number | null; unit: string }>;
  imputed_fields: string[];
  predicted_final_score: number;
  predicted_risk_category: RiskCategory;
  probabilities: Record<RiskCategory, number>;
  elevated_risk_prob: number;
  classifier_explainer: string;
  classifier_output_unit: string;
  classifier_base_values: Record<string, number>;
  classifier_contributions_by_class: Record<RiskCategory, ShapFeatureContribution[]>;
  regressor_explainer: string;
  regressor_output_unit: string;
  regressor_base_value: number;
  regressor_contributions: ShapFeatureContribution[];
  risk_increasing_factors: ShapFeatureContribution[];
  risk_reducing_factors: ShapFeatureContribution[];
  created_at: string;
}

export interface ClassifierMetricsEntry {
  scaled_features: boolean;
  cv: {
    f1_macro_mean: number;
    f1_macro_std: number;
    recall_macro_mean: number;
    recall_macro_std: number;
    roc_auc_ovr_mean: number;
    roc_auc_ovr_std: number;
    accuracy_mean: number;
  };
  test: {
    accuracy: number;
    f1_macro: number;
    f1_weighted: number;
    recall_macro: number;
    high_risk_recall: number;
    roc_auc_ovr_macro: number;
    roc_auc_ovr_weighted: number;
    per_class: Record<RiskCategory, { precision: number; recall: number; f1: number; support: number }>;
    confusion_matrix: { labels: RiskCategory[]; matrix: number[][] };
  };
}

export interface RegressorMetricsEntry {
  scaled_features: boolean;
  cv: {
    mae_mean: number;
    mae_std: number;
    rmse_mean: number;
    rmse_std: number;
    r2_mean: number;
    r2_std: number;
  };
  test: {
    mae: number;
    rmse: number;
    r2: number;
  };
}

export interface ModelInfoResponse {
  active_version: string;
  available_versions: string[];
  metadata: {
    model_version: string;
    trained_at_utc: string;
    schema_version: string;
    feature_names: string[];
    feature_display_map: Record<string, string>;
    risk_labeling_thresholds: {
      high_risk_lt: number;
      moderate_risk_lt: number;
      note: string;
    };
    dataset: {
      dataset_id: string;
      dataset_label: string;
      source: string;
      academic_level: string;
      is_demo: boolean;
      disclaimer: string;
      n_samples: number;
      class_distribution: Record<string, number>;
      target_score_summary: { mean: number; std: number; min: number; max: number };
    };
    split: {
      strategy: string;
      test_size: number;
      random_state: number;
      n_train: number;
      n_test: number;
      train_class_distribution: Record<string, number>;
      test_class_distribution: Record<string, number>;
    };
    selection_criteria: { classifier: string; regressor: string };
    selected_models: {
      classifier: { algorithm: string; estimator_class: string; shap_explainer: string; shap_output_unit: string };
      regressor: { algorithm: string; estimator_class: string; shap_explainer: string; shap_output_unit: string };
    };
    training_medians: Record<string, number | null>;
    feature_importance: {
      classifier: { feature: string; display_name: string; importance: number }[];
      regressor: { feature: string; display_name: string; importance: number }[];
    };
    library_versions: Record<string, string>;
  };
  model_comparison: {
    model_version: string;
    dataset_id: string;
    is_demo: boolean;
    selected_classifier: string;
    selected_regressor: string;
    classifiers: Record<string, ClassifierMetricsEntry>;
    regressors: Record<string, RegressorMetricsEntry>;
  };
}

