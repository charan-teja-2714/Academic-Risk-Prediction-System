"""Transformation-aware SHAP TreeExplainer wrapper for saved OULAD sklearn pipelines."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
import shap
from sklearn.ensemble import RandomForestClassifier
from sklearn.pipeline import Pipeline
from xgboost import XGBClassifier

from src.modeling.oulad.config import BINARY_LABELS, MULTICLASS_LABELS, PROHIBITED_COLUMNS

logger = logging.getLogger(__name__)


@dataclass
class ShapExplanationResult:
    model_name: str
    task: str
    cutoff_day: int
    class_labels: tuple[str, ...]
    class_indices: tuple[int, ...]
    encoded_feature_names: list[str]
    output_space: str  # "probability" or "raw_margin"
    output_unit: str  # "probability" or "log-odds margin"
    shap_values: np.ndarray  # binary: (n, p) | multiclass: (n, p, C)
    base_values: np.ndarray  # binary: (1,) | multiclass: (C,)
    model_outputs: np.ndarray  # binary: (n,) | multiclass: (n, C)
    predicted_probabilities: np.ndarray  # always (n, C) from pipe.predict_proba
    X_transformed: np.ndarray
    background_size: int
    eval_size: int
    explainer_type: str


def verify_input_features_clean(
    feature_columns: list[str],
) -> None:
    """Assert zero identifiers, targets, split cols, or unregistration fields enter SHAP."""
    bad = sorted(set(feature_columns) & PROHIBITED_COLUMNS)
    if bad:
        raise ValueError(f"Prohibited column(s) passed to SHAP explainer: {bad}")
    suspect = [
        c for c in feature_columns if ("unreg" in c.lower() or "attend" in c.lower() or "final_result" in c.lower())
    ]
    if suspect:
        raise ValueError(f"Suspicious leaky column(s) passed to SHAP explainer: {suspect}")


class OuladPipelineShapExplainer:
    """Applies pipeline preprocessing before running TreeExplainer on the underlying estimator."""

    def __init__(
        self,
        pipeline: Pipeline,
        feature_columns: list[str],
        background_df: pd.DataFrame,
        task: str,
        model_name: str,
        cutoff_day: int,
    ) -> None:
        if not isinstance(pipeline, Pipeline) or "preprocessor" not in pipeline.named_steps or "model" not in pipeline.named_steps:
            raise TypeError("Expected sklearn Pipeline with 'preprocessor' and 'model' steps.")
        verify_input_features_clean(feature_columns)

        self.pipeline = pipeline
        self.preprocessor = pipeline.named_steps["preprocessor"]
        self.estimator = pipeline.named_steps["model"]
        self.feature_columns = list(feature_columns)
        self.task = task
        self.model_name = model_name
        self.cutoff_day = cutoff_day

        if not isinstance(self.estimator, (RandomForestClassifier, XGBClassifier)):
            raise TypeError(
                f"Unsupported estimator for TreeExplainer: {type(self.estimator).__name__}. "
                "Do not silently substitute models."
            )

        self.encoded_feature_names = [str(n) for n in self.preprocessor.get_feature_names_out()]
        self.X_bg_transformed = np.asarray(
            self.preprocessor.transform(background_df[self.feature_columns]), dtype=float
        )
        if self.X_bg_transformed.shape[1] != len(self.encoded_feature_names):
            raise ValueError("Transformed background column count disagrees with get_feature_names_out().")

        # Verify estimator class ordering matches contract
        classes = tuple(int(c) for c in self.estimator.classes_)
        if task == "binary":
            if classes != BINARY_LABELS:
                raise ValueError(f"Unexpected binary classes ordering: {classes}; expected {BINARY_LABELS}")
            self.class_labels: tuple[str, ...] = ("Not At Risk (0)", "At Risk (1)")
            self.class_indices: tuple[int, ...] = BINARY_LABELS
        elif task == "multiclass":
            if classes != (0, 1, 2, 3):
                raise ValueError(f"Unexpected multiclass classes ordering: {classes}; expected (0, 1, 2, 3)")
            self.class_labels = MULTICLASS_LABELS
            self.class_indices = (0, 1, 2, 3)
        else:
            raise ValueError(f"Unknown task: {task}")

        # Configure TreeExplainer output space and perturbation transparently:
        # - RandomForestClassifier (binary & multiclass): tree_path_dependent gives
        #   machine-precision probability additivity (~1e-15) strictly from training-tree node
        #   weights and avoids the known SHAP interventional float32/64 split-tie bug on RF.
        # - Binary XGBoost: interventional TreeExplainer on training-only background in
        #   exact probability space (~1e-8 additivity).
        # - Multiclass XGBoost (multi:softprob): interventional TreeExplainer in raw
        #   log-odds margin space (SHAP does not support probability output for multi:softprob).
        if isinstance(self.estimator, RandomForestClassifier):
            self.output_space = "probability"
            self.output_unit = "probability"
            self.explainer_type = "TreeExplainer (tree_path_dependent)"
            self.explainer = shap.TreeExplainer(
                self.estimator,
                feature_perturbation="tree_path_dependent",
            )
            self._use_float32_eval = True
        elif task == "multiclass" and isinstance(self.estimator, XGBClassifier):
            self.output_space = "raw_margin"
            self.output_unit = "log-odds margin"
            self.explainer_type = "TreeExplainer (interventional)"
            self.explainer = shap.TreeExplainer(
                self.estimator,
                data=self.X_bg_transformed,
                model_output="raw",
                feature_perturbation="interventional",
            )
            self._use_float32_eval = False
        else:
            self.output_space = "probability"
            self.output_unit = "probability"
            self.explainer_type = "TreeExplainer (interventional)"
            self.explainer = shap.TreeExplainer(
                self.estimator,
                data=self.X_bg_transformed,
                model_output="probability",
                feature_perturbation="interventional",
            )
            self._use_float32_eval = False

    def explain(self, eval_df: pd.DataFrame) -> ShapExplanationResult:
        """Compute exact SHAP values aligned with transformed feature names and model outputs."""
        X_eval_raw = eval_df[self.feature_columns]
        X_eval_t = np.asarray(self.preprocessor.transform(X_eval_raw), dtype=np.float32 if self._use_float32_eval else float)
        n_samples, n_features = X_eval_t.shape
        if n_features != len(self.encoded_feature_names):
            raise ValueError("Evaluation transformed feature count mismatch.")

        probas = np.asarray(self.estimator.predict_proba(X_eval_t), dtype=float)
        raw_sv = self.explainer.shap_values(X_eval_t)
        raw_ev = np.asarray(self.explainer.expected_value, dtype=float).reshape(-1)

        if self.task == "binary":
            if isinstance(raw_sv, list):
                sv = np.asarray(raw_sv[1], dtype=float)
                ev = np.array([float(raw_ev[1])], dtype=float)
            else:
                arr = np.asarray(raw_sv, dtype=float)
                if arr.ndim == 3:
                    # (n, p, 2) -> take class 1 (At Risk)
                    sv = arr[:, :, 1]
                    ev = np.array([float(raw_ev[1])], dtype=float)
                elif arr.ndim == 2:
                    sv = arr
                    ev = np.array([float(raw_ev[0])], dtype=float)
                else:
                    raise ValueError(f"Unexpected binary SHAP shape: {arr.shape}")

            if self.output_space == "probability":
                model_out = probas[:, 1]
            else:
                model_out = np.asarray(
                    self.estimator.predict(X_eval_t, output_margin=True), dtype=float
                ).reshape(-1)
        else:
            if isinstance(raw_sv, list):
                sv = np.stack([np.asarray(v, dtype=float) for v in raw_sv], axis=-1)
            else:
                sv = np.asarray(raw_sv, dtype=float)
            if sv.shape != (n_samples, n_features, 4):
                raise ValueError(
                    f"Unexpected multiclass SHAP shape {sv.shape}; expected {(n_samples, n_features, 4)}"
                )
            if raw_ev.size != 4:
                raise ValueError(f"Unexpected multiclass expected_value size {raw_ev.size}; expected 4")
            ev = raw_ev
            if self.output_space == "probability":
                model_out = probas
            else:
                model_out = np.asarray(
                    self.estimator.predict(X_eval_t, output_margin=True), dtype=float
                )

        return ShapExplanationResult(
            model_name=self.model_name,
            task=self.task,
            cutoff_day=self.cutoff_day,
            class_labels=self.class_labels,
            class_indices=self.class_indices,
            encoded_feature_names=self.encoded_feature_names,
            output_space=self.output_space,
            output_unit=self.output_unit,
            shap_values=sv,
            base_values=ev,
            model_outputs=model_out,
            predicted_probabilities=probas,
            X_transformed=X_eval_t,
            background_size=int(self.X_bg_transformed.shape[0]),
            eval_size=n_samples,
            explainer_type=self.explainer_type,
        )

