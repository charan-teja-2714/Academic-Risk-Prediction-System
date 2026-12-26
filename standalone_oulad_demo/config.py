"""Fixed internal configuration for the standalone OULAD desktop demonstration.

Horizon selection rationale (verified from `backend/models/oulad/evaluation_metadata.json`,
active_at_cutoff cohort, 5-fold GroupKFold CV grouped by id_student):
  - Day 120 achieved the highest CV, holdout, and temporal metrics across all four horizons:
      * Binary XGBoost:        PR-AUC 0.8765 CV / 0.8693 holdout / 0.8420 temporal
      * Multiclass Balanced RF: Macro-F1 0.5325 CV / 0.5294 holdout / 0.4882 temporal

This internal horizon is intentionally fixed and is NOT exposed as a selector in the GUI.
It represents an OULAD online-course cutoff, NOT an Indian engineering-college semester duration.
"""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
BACKEND_DIR: Path = PROJECT_ROOT / "backend"
MODELS_DIR: Path = BACKEND_DIR / "models" / "oulad"

# Fixed internal prediction horizon (NOT exposed in GUI input form)
INTERNAL_HORIZON_DAY: int = 120

BINARY_ARTIFACT_NAME: str = f"binary_day_{INTERNAL_HORIZON_DAY}_xgboost.joblib"
MULTICLASS_ARTIFACT_NAME: str = f"multiclass_day_{INTERNAL_HORIZON_DAY}_random_forest_balanced.joblib"

BINARY_MODEL_PATH: Path = MODELS_DIR / BINARY_ARTIFACT_NAME
MULTICLASS_MODEL_PATH: Path = MODELS_DIR / MULTICLASS_ARTIFACT_NAME
FEATURE_METADATA_PATH: Path = MODELS_DIR / "feature_metadata.json"
MODEL_CONFIG_PATH: Path = MODELS_DIR / "model_config.json"
EVALUATION_METADATA_PATH: Path = MODELS_DIR / "evaluation_metadata.json"

# Exact class mappings verified from `backend/models/oulad/model_config.json`
BINARY_CLASS_MAPPING: dict[int, str] = {
    0: "Pass or Distinction",
    1: "Fail or Withdrawn",
}

MULTICLASS_CLASS_MAPPING: dict[int, str] = {
    0: "Distinction",
    1: "Pass",
    2: "Fail",
    3: "Withdrawn",
}

RESEARCH_SCOPE_NOTICE: str = (
    "OULAD Research Demonstration Only — Trained on UK Open University online-learning data. "
    "Not validated for Indian engineering colleges. Online platform activity is NOT classroom attendance."
)

UNCALIBRATED_NOTICE: str = (
    "Model probability outputs are UNCALIBRATED estimates based on historical OULAD records. "
    "They are not guaranteed student outcomes and must not be used as the sole basis for decisions."
)

