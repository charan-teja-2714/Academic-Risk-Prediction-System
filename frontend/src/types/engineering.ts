export interface EngineeringHealthResponse {
  domain: "engineering_college";
  enabled: boolean;
  status: string;
  error_code: string;
  models_validated: boolean;
  models_loaded: boolean;
  subject_level_ready: boolean;
  semester_level_ready: boolean;
  combined_analysis_ready: boolean;
  bulk_prediction_ready: boolean;
  message: string;
}

export interface EngineeringStatusResponse {
  domain: "engineering_college";
  status: string;
  error_code: string;
  models_validated: boolean;
  real_institutional_data_available: boolean;
  capabilities: {
    subject_level_prediction: boolean;
    semester_level_prediction: boolean;
    combined_analysis: boolean;
    bulk_prediction: boolean;
    shap_explanations: boolean;
    rule_based_recommendations: boolean;
  };
  message: string;
}

export interface EngineeringSchemaResponse {
  domain: "engineering_college";
  schema_status: string;
  schema_version: string | null;
  models_validated: boolean;
  intended_scopes: string[];
  candidate_input_concepts: string[];
  fields: unknown[];
  notice: string;
}

