"""Real SHAP explainer factory and per-sample contribution extractor.

Supports linear models (LogisticRegression, Ridge) via LinearExplainer and tree
ensembles (RandomForest, XGBoost) via TreeExplainer. All values returned are
genuine mathematical SHAP values computed directly against the active trained
model pipeline — never fabricated or rule-based.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import shap
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import Pipeline

from ml_pipeline.preprocessing import preprocess_without_estimator
from ml_pipeline.schema import RISK_LABELS


def _extract_multiclass_shap(
    shap_values: Any,
    expected_value: Any,
    n_samples: int,
    n_features: int,
    n_classes: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Normalize SHAP output shapes across SHAP 0.4x/0.5x and model families.

    Returns:
        values: shape (n_samples, n_features, n_classes)
        base_values: shape (n_classes,)
    """
    if isinstance(shap_values, list):
        # Older SHAP convention: list of n_classes arrays each (n_samples, n_features)
        arr = np.stack([np.asarray(v, dtype=float) for v in shap_values], axis=-1)
    else:
        arr = np.asarray(shap_values, dtype=float)
        if arr.ndim == 2:
            # Binary fallback (unlikely here, handled defensively)
            arr = np.stack([-arr, arr], axis=-1)

    if arr.shape != (n_samples, n_features, n_classes):
        raise ValueError(
            f"Unexpected SHAP array shape {arr.shape}; expected {(n_samples, n_features, n_classes)}"
        )

    ev = np.asarray(expected_value, dtype=float).reshape(-1)
    if ev.size == 1 and n_classes == 2:
        ev = np.array([-ev[0], ev[0]], dtype=float)
    elif ev.size != n_classes:
        raise ValueError(f"Unexpected expected_value shape {ev.shape}; expected {n_classes} classes")

    return arr, ev


def _extract_regression_shap(
    shap_values: Any,
    expected_value: Any,
    n_samples: int,
    n_features: int,
) -> tuple[np.ndarray, float]:
    arr = np.asarray(shap_values, dtype=float)
    if arr.ndim == 1:
        arr = arr.reshape(n_samples, n_features)
    if arr.shape != (n_samples, n_features):
        raise ValueError(
            f"Unexpected regression SHAP shape {arr.shape}; expected {(n_samples, n_features)}"
        )
    ev = float(np.asarray(expected_value, dtype=float).reshape(-1)[0])
    return arr, ev


class AcademicShapExplainer:
    """Computes genuine SHAP attributions for both risk classification and score regression."""

    def __init__(
        self,
        classifier_pipeline: Pipeline,
        regressor_pipeline: Pipeline,
        background_df: pd.DataFrame,
        feature_names: list[str],
        class_labels: list[str] | None = None,
    ) -> None:
        self.classifier_pipeline = classifier_pipeline
        self.regressor_pipeline = regressor_pipeline
        self.feature_names = list(feature_names)
        self.class_labels = list(class_labels or RISK_LABELS)

        bg_clf = preprocess_without_estimator(classifier_pipeline, background_df[self.feature_names])
        bg_reg = preprocess_without_estimator(regressor_pipeline, background_df[self.feature_names])

        clf_estimator = classifier_pipeline.named_steps["model"]
        reg_estimator = regressor_pipeline.named_steps["model"]

        if isinstance(clf_estimator, LogisticRegression):
            self.clf_explainer = shap.LinearExplainer(clf_estimator, bg_clf)
            self.clf_explainer_type = "LinearExplainer"
            self.clf_output_unit = "log-odds"
        else:
            # TreeExplainer for RandomForestClassifier / XGBClassifier
            self.clf_explainer = shap.TreeExplainer(clf_estimator)
            self.clf_explainer_type = "TreeExplainer"
            # RandomForest TreeExplainer returns probability contributions; XGBoost returns log-odds margin
            self.clf_output_unit = (
                "probability" if type(clf_estimator).__name__ == "RandomForestClassifier" else "log-odds"
            )

        if isinstance(reg_estimator, Ridge):
            self.reg_explainer = shap.LinearExplainer(reg_estimator, bg_reg)
            self.reg_explainer_type = "LinearExplainer"
        else:
            self.reg_explainer = shap.TreeExplainer(reg_estimator)
            self.reg_explainer_type = "TreeExplainer"
        self.reg_output_unit = "score points"

    def explain_batch(self, X_df: pd.DataFrame) -> list[dict[str, Any]]:
        """Compute exact classification & regression SHAP values for each row in X_df."""
        X_ordered = X_df[self.feature_names]
        n_samples = len(X_ordered)
        n_features = len(self.feature_names)
        n_classes = len(self.class_labels)

        X_clf = preprocess_without_estimator(self.classifier_pipeline, X_ordered)
        X_reg = preprocess_without_estimator(self.regressor_pipeline, X_ordered)

        raw_clf_shap = self.clf_explainer.shap_values(X_clf)
        clf_vals, clf_base = _extract_multiclass_shap(
            raw_clf_shap,
            self.clf_explainer.expected_value,
            n_samples=n_samples,
            n_features=n_features,
            n_classes=n_classes,
        )

        raw_reg_shap = self.reg_explainer.shap_values(X_reg)
        reg_vals, reg_base = _extract_regression_shap(
            raw_reg_shap,
            self.reg_explainer.expected_value,
            n_samples=n_samples,
            n_features=n_features,
        )

        explanations: list[dict[str, Any]] = []
        for i in range(n_samples):
            per_class_shap: dict[str, dict[str, float]] = {}
            per_class_base: dict[str, float] = {}
            for c_idx, label in enumerate(self.class_labels):
                per_class_base[label] = float(clf_base[c_idx])
                per_class_shap[label] = {
                    fname: float(clf_vals[i, f_idx, c_idx])
                    for f_idx, fname in enumerate(self.feature_names)
                }

            score_shap = {
                fname: float(reg_vals[i, f_idx])
                for f_idx, fname in enumerate(self.feature_names)
            }

            explanations.append(
                {
                    "classifier_explainer": self.clf_explainer_type,
                    "classifier_output_unit": self.clf_output_unit,
                    "classifier_base_values": per_class_base,
                    "classifier_shap_values": per_class_shap,
                    "regressor_explainer": self.reg_explainer_type,
                    "regressor_output_unit": self.reg_output_unit,
                    "regressor_base_value": float(reg_base),
                    "regressor_shap_values": score_shap,
                }
            )
        return explanations

