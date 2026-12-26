"""Model hyperparameter specifications and leakage-safe scikit-learn pipelines."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from xgboost import XGBClassifier

from config import RANDOM_SEED

# Verified baseline hyperparameters matching saved_models/model_config.json
DEFAULT_BINARY_XGBOOST_PARAMS: dict[str, Any] = {
    "n_estimators": 180,
    "max_depth": 4,
    "learning_rate": 0.08,
    "subsample": 0.85,
    "colsample_bytree": 0.85,
    "reg_lambda": 1.5,
    "tree_method": "hist",
    "random_state": RANDOM_SEED,
    "n_jobs": 8,
    "objective": "binary:logistic",
    "eval_metric": "logloss",
}

DEFAULT_MULTICLASS_RF_PARAMS: dict[str, Any] = {
    "n_estimators": 200,
    "max_depth": 14,
    "min_samples_leaf": 3,
    "class_weight": "balanced_subsample",
    "random_state": RANDOM_SEED,
    "n_jobs": -1,
}


@dataclass(frozen=True)
class ModelConfig:
    """Configurable hyperparameter container for binary XGBoost and multiclass Balanced RF."""

    random_seed: int = RANDOM_SEED
    binary_params: dict[str, Any] = field(
        default_factory=lambda: dict(DEFAULT_BINARY_XGBOOST_PARAMS)
    )
    multiclass_params: dict[str, Any] = field(
        default_factory=lambda: dict(DEFAULT_MULTICLASS_RF_PARAMS)
    )


def build_preprocessor(
    numeric_cols: list[str],
    categorical_cols: list[str],
) -> ColumnTransformer:
    """Build the verified leakage-safe ColumnTransformer fitted strictly on training data.

    - Numeric: SimpleImputer(strategy='median')
    - Categorical: SimpleImputer(strategy='most_frequent') + OneHotEncoder(handle_unknown='ignore')
    """
    num_pipeline = Pipeline(steps=[("imputer", SimpleImputer(strategy="median"))])
    cat_pipeline = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )
    return ColumnTransformer(
        transformers=[
            ("num", num_pipeline, numeric_cols),
            ("cat", cat_pipeline, categorical_cols),
        ],
        remainder="drop",
    )


def build_binary_pipeline(
    numeric_cols: list[str],
    categorical_cols: list[str],
    params: dict[str, Any] | None = None,
) -> Pipeline:
    """Build the binary XGBoost classification pipeline."""
    est_params = dict(DEFAULT_BINARY_XGBOOST_PARAMS)
    if params:
        est_params.update(params)
    preprocessor = build_preprocessor(numeric_cols, categorical_cols)
    return Pipeline(steps=[("preprocessor", preprocessor), ("model", XGBClassifier(**est_params))])


def build_multiclass_pipeline(
    numeric_cols: list[str],
    categorical_cols: list[str],
    params: dict[str, Any] | None = None,
) -> Pipeline:
    """Build the 4-class Balanced Random Forest classification pipeline."""
    est_params = dict(DEFAULT_MULTICLASS_RF_PARAMS)
    if params:
        est_params.update(params)
    preprocessor = build_preprocessor(numeric_cols, categorical_cols)
    return Pipeline(
        steps=[("preprocessor", preprocessor), ("model", RandomForestClassifier(**est_params))]
    )

