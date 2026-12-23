"""ML inference and real SHAP explanation service backed by versioned artifacts."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from app.config import ARTIFACTS_DIR, PROJECT_ROOT

# Ensure standalone ml_pipeline package is importable regardless of cwd
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml_pipeline.explain import AcademicShapExplainer  # noqa: E402
from ml_pipeline.registry import list_versions, load_versioned_artifacts  # noqa: E402
from ml_pipeline.schema import INT_TO_RISK_LABEL, RISK_LABELS  # noqa: E402


class ModelService:
    """Singleton-style loader and batch inference wrapper for versioned ML artifacts."""

    def __init__(self, artifacts_dir: Path | None = None) -> None:
        self.artifacts_dir = artifacts_dir or ARTIFACTS_DIR
        self._loaded = False
        self.version: str = ""
        self.classifier_pipeline: Any = None
        self.regressor_pipeline: Any = None
        self.metadata: dict[str, Any] = {}
        self.model_comparison: dict[str, Any] = {}
        self.feature_names: list[str] = []
        self.display_map: dict[str, str] = {}
        self.explainer: AcademicShapExplainer | None = None

    def load(self, version: str | None = None) -> None:
        bundle = load_versioned_artifacts(artifacts_dir=self.artifacts_dir, version=version)
        self.version = bundle["version"]
        self.classifier_pipeline = bundle["classifier_pipeline"]
        self.regressor_pipeline = bundle["regressor_pipeline"]
        self.metadata = bundle["metadata"]
        self.model_comparison = bundle["model_comparison"]
        self.feature_names = list(self.metadata["feature_names"])
        self.display_map = dict(self.metadata.get("feature_display_map", {}))

        bg_bundle = bundle["shap_background"]
        self.explainer = AcademicShapExplainer(
            classifier_pipeline=self.classifier_pipeline,
            regressor_pipeline=self.regressor_pipeline,
            background_df=bg_bundle["background_df"],
            feature_names=self.feature_names,
            class_labels=RISK_LABELS,
        )
        self._loaded = True

    def ensure_loaded(self) -> None:
        if not self._loaded:
            self.load()

    def get_model_info(self) -> dict[str, Any]:
        self.ensure_loaded()
        return {
            "active_version": self.version,
            "available_versions": list_versions(self.artifacts_dir),
            "metadata": self.metadata,
            "model_comparison": self.model_comparison,
        }

    def predict_and_explain(self, parsed_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Run genuine ML predictions + real SHAP explanations for validated records."""
        self.ensure_loaded()
        if not parsed_records:
            return []

        rows_for_model = []
        for rec in parsed_records:
            norm = rec["normalized_features"]
            rows_for_model.append({fname: norm.get(fname, np.nan) for fname in self.feature_names})

        X_df = pd.DataFrame(rows_for_model, columns=self.feature_names).apply(pd.to_numeric, errors="coerce")

        # Direct ML predictions — NO hardcoded risk rules!
        pred_scores = np.clip(self.regressor_pipeline.predict(X_df), 0.0, 100.0)
        pred_class_ints = self.classifier_pipeline.predict(X_df)
        pred_probas = self.classifier_pipeline.predict_proba(X_df)

        # Genuine SHAP explanations computed directly from the active models
        shap_batch = self.explainer.explain_batch(X_df)

        results: list[dict[str, Any]] = []
        for idx, rec in enumerate(parsed_records):
            class_int = int(pred_class_ints[idx])
            risk_label = INT_TO_RISK_LABEL[class_int]
            probs = {
                "Low": round(float(pred_probas[idx, 0]), 4),
                "Moderate": round(float(pred_probas[idx, 1]), 4),
                "High": round(float(pred_probas[idx, 2]), 4),
            }
            elevated_risk = round(float(pred_probas[idx, 1] + pred_probas[idx, 2]), 4)

            shap_info = shap_batch[idx]
            # Rank primary risk-increasing / protective drivers strictly using High-Risk SHAP values
            high_shap = shap_info["classifier_shap_values"]["High"]
            sorted_high = sorted(high_shap.items(), key=lambda kv: kv[1], reverse=True)

            top_risk_driver = None
            for fname, val in sorted_high:
                if val > 1e-6:
                    top_risk_driver = self.display_map.get(fname, fname)
                    break

            top_protective_driver = None
            for fname, val in reversed(sorted_high):
                if val < -1e-6:
                    top_protective_driver = self.display_map.get(fname, fname)
                    break

            results.append(
                {
                    **rec,
                    "predicted_final_score": round(float(pred_scores[idx]), 2),
                    "predicted_risk_category": risk_label,
                    "prob_low": probs["Low"],
                    "prob_moderate": probs["Moderate"],
                    "prob_high": probs["High"],
                    "elevated_risk_prob": elevated_risk,
                    "top_risk_driver": top_risk_driver,
                    "top_protective_driver": top_protective_driver,
                    "shap_explanation": shap_info,
                }
            )

        return results


model_service = ModelService()

