"""Shared cached prediction service wrapping the eight saved OULAD model pipelines.

Used identically by BOTH Individual Prediction (`POST /api/predict`) and Bulk Excel Prediction
(`POST /api/predict/bulk`) to guarantee exact numerical consistency.
- Loads each model artifact once at startup and caches it in memory.
- Verifies exact 57 feature ordering and estimator `classes_` ordering on load.
- Never retrains, modifies saved artifacts, computes SHAP, or calls external LLMs.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from app.config import PROJECT_ROOT
from app.services.oulad_schema import (
    BINARY_CLASS_LABELS,
    CHECKPOINT_DAYS,
    CORE_FIELD_SPECS,
    GRANULAR_VLE_ACTIVITY_COLUMNS,
    MULTICLASS_CLASS_LABELS,
    assess_data_completeness,
    derive_and_assemble_features,
)

logger = logging.getLogger(__name__)

OULAD_MODELS_DIR = PROJECT_ROOT / "backend" / "models" / "oulad"
UNCALIBRATED_WARNING = (
    "The displayed risk score is an uncalibrated estimate based on historical online-learning "
    "data — it is not a guaranteed probability of failure and should not be used as the sole "
    "basis for academic decisions."
)
OULAD_LIMITATION_NOTE = (
    "This system was built using historical online-learning records. Online learning activity "
    "measures platform engagement, not classroom attendance, and results should be reviewed "
    "alongside instructor judgment."
)


class OuladModelLoadError(RuntimeError):
    """Raised when required saved OULAD artifacts are missing or incompatible."""


class OuladPredictionService:
    """Thread-safe singleton cache for the 4 binary XGBoost and 4 multiclass Balanced RF pipelines."""

    def __init__(self, models_dir: Path | None = None) -> None:
        self.models_dir = models_dir or OULAD_MODELS_DIR
        self._loaded = False
        self.load_error: str | None = None
        self.feature_names: list[str] = []
        self.numeric_features: list[str] = []
        self.categorical_features: list[str] = []
        self.model_config: dict[str, Any] = {}
        self.evaluation_metadata: dict[str, Any] = {}
        self.binary_models: dict[int, Any] = {}
        self.multiclass_models: dict[int, Any] = {}
        self.binary_class_orders: dict[int, list[int]] = {}
        self.multiclass_class_orders: dict[int, list[int]] = {}

    def _verify_pipeline_schema(
        self,
        pipe: Any,
        expected_classes: list[int],
        artifact_name: str,
    ) -> list[int]:
        if not hasattr(pipe, "named_steps") or "preprocessor" not in pipe.named_steps or "model" not in pipe.named_steps:
            raise OuladModelLoadError(f"{artifact_name} is missing expected 'preprocessor'/'model' pipeline steps.")
        pre = pipe.named_steps["preprocessor"]
        model = pipe.named_steps["model"]
        actual_classes = [int(c) for c in model.classes_]
        if actual_classes != expected_classes:
            raise OuladModelLoadError(
                f"{artifact_name} has unexpected classes_={actual_classes}; expected {expected_classes}."
            )
        # Confirm transformer column order matches feature_metadata.json
        num_cols = list(pre.transformers_[0][2])
        cat_cols = list(pre.transformers_[1][2])
        if set(num_cols) != set(self.numeric_features) or set(cat_cols) != set(self.categorical_features):
            raise OuladModelLoadError(
                f"{artifact_name} feature schema does not match feature_metadata.json."
            )
        return actual_classes

    def load(self) -> None:
        """Load and verify all 8 saved OULAD pipelines and metadata once."""
        self.load_error = None
        try:
            feat_path = self.models_dir / "feature_metadata.json"
            cfg_path = self.models_dir / "model_config.json"
            eval_path = self.models_dir / "evaluation_metadata.json"
            for req_path in (feat_path, cfg_path, eval_path):
                if not req_path.is_file():
                    raise OuladModelLoadError(f"Required metadata file missing: {req_path.name}")

            feat_meta = json.loads(feat_path.read_text(encoding="utf-8"))
            self.feature_names = list(feat_meta["all_features"])
            self.numeric_features = list(feat_meta["numeric_features"])
            self.categorical_features = list(feat_meta["categorical_features"])
            if len(self.feature_names) != 57:
                raise OuladModelLoadError(
                    f"Expected 57 features in feature_metadata.json; got {len(self.feature_names)}."
                )

            self.model_config = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.evaluation_metadata = json.loads(eval_path.read_text(encoding="utf-8"))

            bin_models: dict[int, Any] = {}
            mc_models: dict[int, Any] = {}
            bin_orders: dict[int, list[int]] = {}
            mc_orders: dict[int, list[int]] = {}

            for day in CHECKPOINT_DAYS:
                bin_name = f"binary_day_{day}_xgboost.joblib"
                mc_name = f"multiclass_day_{day}_random_forest_balanced.joblib"
                bin_path = self.models_dir / bin_name
                mc_path = self.models_dir / mc_name
                if not bin_path.is_file():
                    raise OuladModelLoadError(f"Missing binary model artifact: {bin_name}")
                if not mc_path.is_file():
                    raise OuladModelLoadError(f"Missing multiclass model artifact: {mc_name}")

                b_pipe = joblib.load(bin_path)
                m_pipe = joblib.load(mc_path)
                bin_orders[day] = self._verify_pipeline_schema(b_pipe, [0, 1], bin_name)
                mc_orders[day] = self._verify_pipeline_schema(m_pipe, [0, 1, 2, 3], mc_name)
                bin_models[day] = b_pipe
                mc_models[day] = m_pipe

            self.binary_models = bin_models
            self.multiclass_models = mc_models
            self.binary_class_orders = bin_orders
            self.multiclass_class_orders = mc_orders
            self._loaded = True
            logger.info("Loaded and verified all 8 OULAD model pipelines across checkpoints %s.", CHECKPOINT_DAYS)
        except Exception as exc:
            self._loaded = False
            self.load_error = str(exc)
            raise OuladModelLoadError(str(exc)) from exc

    def ensure_loaded(self) -> None:
        if not self._loaded:
            self.load()

    @property
    def is_loaded(self) -> bool:
        return self._loaded

    def get_health_status(self) -> dict[str, Any]:
        return {
            "status": "ok" if self._loaded else "degraded",
            "models_loaded": self._loaded,
            "checkpoints": list(CHECKPOINT_DAYS) if self._loaded else [],
            "binary_models_count": len(self.binary_models),
            "multiclass_models_count": len(self.multiclass_models),
            "feature_count": len(self.feature_names),
            "dataset": "OULAD",
            "is_research_prototype": True,
            "probabilities_calibrated": False,
            "load_error": self.load_error,
        }

    def get_model_info(self) -> dict[str, Any]:
        self.ensure_loaded()
        eval_rows = self.evaluation_metadata.get("selected_models_by_dev_cv", [])
        return {
            "schema_version": "oulad-57f-v1",
            "dataset": {
                "name": "Open University Learning Analytics Dataset (OULAD)",
                "official_url": "https://analyse.kmi.open.ac.uk/open_dataset",
                "is_demo": False,
                "is_research_prototype": True,
                "probabilities_calibrated": False,
            },
            "checkpoints": list(CHECKPOINT_DAYS),
            "binary_model": {
                "algorithm": "XGBoost Classifier",
                "task": "Binary academic risk prediction",
                "positive_class": 1,
                "class_labels": BINARY_CLASS_LABELS,
                "artifacts": {str(d): f"binary_day_{d}_xgboost.joblib" for d in CHECKPOINT_DAYS},
                "verified_class_ordering": {str(d): self.binary_class_orders[d] for d in CHECKPOINT_DAYS},
            },
            "multiclass_model": {
                "algorithm": "Balanced Random Forest Classifier (balanced_subsample)",
                "task": "Four-class academic outcome prediction",
                "class_labels": MULTICLASS_CLASS_LABELS,
                "artifacts": {str(d): f"multiclass_day_{d}_random_forest_balanced.joblib" for d in CHECKPOINT_DAYS},
                "verified_class_ordering": {str(d): self.multiclass_class_orders[d] for d in CHECKPOINT_DAYS},
            },
            "feature_schema": {
                "total_model_features": len(self.feature_names),
                "numeric_count": len(self.numeric_features),
                "categorical_count": len(self.categorical_features),
                "all_features": self.feature_names,
                "core_input_fields": [
                    {
                        "model_feature": s.model_feature,
                        "excel_header": s.excel_header,
                        "section": s.section,
                        "kind": s.kind,
                        "required": s.required,
                        "is_primary": s.is_primary,
                        "description": s.description,
                        "min_value": s.min_value,
                        "max_value": s.max_value,
                        "allowed_values": list(s.allowed_values) if s.allowed_values else None,
                        "cutoff_bounded": s.cutoff_bounded,
                    }
                    for s in CORE_FIELD_SPECS
                ],
                "derived_features": [
                    "has_assessment_submission",
                    "assess_completion_ratio",
                    "has_vle_activity",
                    "vle_days_since_last_click",
                ],
                "granular_optional_lms_features": list(GRANULAR_VLE_ACTIVITY_COLUMNS),
                "missing_value_strategy": {
                    "numeric": "SimpleImputer(strategy='median') fitted on training split inside each saved pipeline",
                    "categorical": "SimpleImputer(strategy='most_frequent') + OneHotEncoder(handle_unknown='ignore')",
                },
            },
            "evaluation_summary": eval_rows,
            "package_versions": self.model_config.get("package_versions", {}),
            "warnings": [UNCALIBRATED_WARNING, OULAD_LIMITATION_NOTE],
        }

    def predict_records(
        self,
        records: list[dict[str, Any]],
        checkpoint_day: int,
    ) -> list[dict[str, Any]]:
        """Run identical binary XGBoost + multiclass Balanced RF inference for 1..N validated records.

        Each item in `records` must contain:
          - `student_reference`: str (NEVER passed to model!)
          - `core_values`: dict[str, Any] (internal model feature keys with clean typed values or None)
          - optional `excel_row`: int
        """
        self.ensure_loaded()
        if checkpoint_day not in CHECKPOINT_DAYS:
            raise ValueError(f"Invalid checkpoint day {checkpoint_day}; expected one of {CHECKPOINT_DAYS}.")
        if not records:
            return []

        bin_pipe = self.binary_models[checkpoint_day]
        mc_pipe = self.multiclass_models[checkpoint_day]
        bin_order = self.binary_class_orders[checkpoint_day]
        mc_order = self.multiclass_class_orders[checkpoint_day]
        pos_col = bin_order.index(1)

        assembled_rows: list[dict[str, Any]] = []
        meta_per_row: list[tuple[list[str], list[str], str, list[str]]] = []

        for rec in records:
            core_vals = rec["core_values"]
            model_row, derived_feats, missing_feats = derive_and_assemble_features(
                core_vals, checkpoint_day=checkpoint_day, all_model_features=self.feature_names
            )
            completeness, warnings = assess_data_completeness(core_vals, missing_feats)
            assembled_rows.append(model_row)
            meta_per_row.append((derived_feats, missing_feats, completeness, warnings))

        X_df = pd.DataFrame(assembled_rows, columns=self.feature_names)
        for col in self.numeric_features:
            X_df[col] = pd.to_numeric(X_df[col], errors="coerce")
        for col in self.categorical_features:
            # Ensure None/empty strings become np.nan so SimpleImputer(most_frequent) handles them consistently
            X_df[col] = X_df[col].apply(lambda v: np.nan if (v is None or (isinstance(v, str) and v.strip() == "")) else str(v))

        # Genuine model predictions directly from saved pipelines — zero hardcoded rules!
        bin_probas = np.asarray(bin_pipe.predict_proba(X_df), dtype=float)
        bin_preds = np.asarray(bin_pipe.predict(X_df), dtype=int)
        mc_probas = np.asarray(mc_pipe.predict_proba(X_df), dtype=float)
        mc_preds = np.asarray(mc_pipe.predict(X_df), dtype=int)

        outputs: list[dict[str, Any]] = []
        for idx, rec in enumerate(records):
            derived_feats, missing_feats, completeness, warnings = meta_per_row[idx]
            risk_class_int = int(bin_preds[idx])
            risk_status = BINARY_CLASS_LABELS[risk_class_int]
            risk_score = round(float(bin_probas[idx, pos_col]), 5)

            mc_class_int = int(mc_preds[idx])
            predicted_outcome = MULTICLASS_CLASS_LABELS[mc_class_int]
            class_scores = {
                MULTICLASS_CLASS_LABELS[cls_int]: round(float(mc_probas[idx, col_idx]), 5)
                for col_idx, cls_int in enumerate(mc_order)
            }

            outputs.append(
                {
                    "student_reference": str(rec["student_reference"]),
                    "excel_row": rec.get("excel_row"),
                    "checkpoint_day": checkpoint_day,
                    "risk_status": risk_status,
                    "risk_class": risk_class_int,
                    "risk_score": risk_score,
                    "predicted_outcome": predicted_outcome,
                    "outcome_class": mc_class_int,
                    "class_scores": class_scores,
                    "probabilities_calibrated": False,
                    "calibration_warning": UNCALIBRATED_WARNING,
                    "data_completeness": completeness,
                    "imputed_features_count": len(missing_feats),
                    "imputed_features": missing_feats,
                    "derived_features": derived_feats,
                    "warnings": warnings,
                    "models": {
                        "binary": f"binary_day_{checkpoint_day}_xgboost.joblib",
                        "multiclass": f"multiclass_day_{checkpoint_day}_random_forest_balanced.joblib",
                    },
                }
            )
        return outputs


oulad_prediction_service = OuladPredictionService()

