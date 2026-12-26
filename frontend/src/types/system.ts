export interface OuladDomainHealth {
  domain: string;
  enabled: boolean;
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

export interface EngineeringDomainHealth {
  domain: string;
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

export interface LegacyDemoDomainHealth {
  domain: string;
  enabled: boolean;
  status: string;
  is_demo_model: boolean;
  note: string;
}

export interface SystemHealthResponse {
  status: string;
  domains: {
    oulad_research: OuladDomainHealth;
    engineering_college: EngineeringDomainHealth;
    legacy_synthetic_demo: LegacyDemoDomainHealth;
  };
}

