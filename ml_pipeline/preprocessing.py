"""Leak-free scikit-learn preprocessing pipelines."""

from __future__ import annotations

from typing import Any

from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


def build_pipeline(model: Any, scale_features: bool) -> Pipeline:
    """Wrap an estimator in a leak-free imputation (+ optional scaling) pipeline.

    Because SimpleImputer and StandardScaler are inside the Pipeline, every
    cross-validation fold and train/test split fits preprocessing statistics
    strictly on the training split only — preventing data leakage.
    """
    steps: list[tuple[str, Any]] = [
        ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
    ]
    if scale_features:
        steps.append(("scaler", StandardScaler()))
    steps.append(("model", model))
    return Pipeline(steps=steps)


def preprocess_without_estimator(pipeline: Pipeline, X):
    """Apply fitted preprocessing steps (imputer, optional scaler) to raw features."""
    transformed = X
    for name, step in pipeline.steps[:-1]:
        transformed = step.transform(transformed)
    return transformed

