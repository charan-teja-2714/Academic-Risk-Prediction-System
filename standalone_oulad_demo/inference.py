"""Standalone inference wrapper reusing the exact repository OULAD schema & pipelines.

- Zero FastAPI, SQLite, React, or LLM dependencies.
- Reuses `backend/app/services/oulad_schema.py` directly (pure stdlib) for feature definitions,
  allowed categories, derived identities, and completeness assessment.
- Loads existing saved scikit-learn pipelines read-only; never retrains or mutates artifacts.
- Preserves blank optional inputs as None/NaN (handled transparently by each pipeline's fitted
  SimpleImputer) instead of fabricating zeros or defaults.
"""

from __future__ import annotations

import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from .config import (
    BACKEND_DIR,
    BINARY_ARTIFACT_NAME,
    BINARY_CLASS_MAPPING,
    BINARY_MODEL_PATH,
    FEATURE_METADATA_PATH,
    INTERNAL_HORIZON_DAY,
    MODEL_CONFIG_PATH,
    MULTICLASS_ARTIFACT_NAME,
    MULTICLASS_CLASS_MAPPING,
    MULTICLASS_MODEL_PATH,
    RESEARCH_SCOPE_NOTICE,
    UNCALIBRATED_NOTICE,
)

# Reuse pure-Python OULAD schema module directly without importing FastAPI/app routers.
_SERVICES_DIR = BACKEND_DIR / "app" / "services"
if str(_SERVICES_DIR) not in sys.path:
    sys.path.insert(0, str(_SERVICES_DIR))

from oulad_schema import (  # noqa: E402
    CATEGORICAL_ALLOWED_VALUES,
    CORE_FIELD_SPECS,
    CORE_SPEC_BY_FEATURE,
    GRANULAR_VLE_ACTIVITY_COLUMNS,
    FieldSpec,
    assess_data_completeness,
    derive_and_assemble_features,
)

# Partition the 33 human-enterable fields into the 4 clean GUI sections requested.
COURSE_FEATURES: tuple[str, ...] = (
    "num_of_prev_attempts",
    "studied_credits",
    "module_presentation_length",
    "date_registration",
)
STUDENT_FEATURES: tuple[str, ...] = (
    "age_band",
    "gender",
    "highest_education",
    "imd_band",
    "region",
    "disability",
)
ASSESSMENT_FEATURES: tuple[str, ...] = tuple(
    s.model_feature for s in CORE_FIELD_SPECS if s.section == "assessment"
)
VLE_FEATURES: tuple[str, ...] = tuple(
    s.model_feature for s in CORE_FIELD_SPECS if s.section == "vle"
)

PRIMARY_FEATURES_BY_SECTION: dict[str, tuple[str, ...]] = {
    "student": ("age_band",),
    "course": ("num_of_prev_attempts", "studied_credits"),
    "assessment": (
        "assess_due_count_by_cutoff",
        "assess_submitted_count",
        "assess_mean_score",
        "assess_latest_score",
    ),
    "vle": (
        "vle_total_clicks",
        "vle_active_days",
        "vle_recent_clicks_14d",
    ),
}

OPTIONAL_FEATURES_BY_SECTION: dict[str, tuple[str, ...]] = {
    "student": ("gender", "highest_education", "imd_band", "region", "disability"),
    "course": ("module_presentation_length", "date_registration"),
    "assessment": (
        "assess_scored_count",
        "assess_banked_count",
        "assess_due_submitted_count",
        "assess_late_submitted_count",
        "assess_min_score",
        "assess_max_score",
        "assess_score_std",
        "assess_weighted_score_pct",
        "assess_latest_submit_day",
        "assess_avg_days_early_or_late",
    ),
    "vle": (
        "vle_distinct_resources",
        "vle_distinct_activity_types",
        "vle_pre_course_clicks",
        "vle_recent_active_days_14d",
        "vle_first_click_day",
        "vle_last_click_day",
    ),
}


class InputValidationError(ValueError):
    """Raised when manual form inputs fail type, range, category, or consistency checks."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("\n".join(errors))


class ArtifactLoadError(RuntimeError):
    """Raised when required saved OULAD model files or metadata are missing or invalid."""


@dataclass(frozen=True)
class PredictionResult:
    # Binary risk (XGBoost)
    risk_class_id: int
    risk_label: str
    risk_probability_positive: float | None
    risk_class_probabilities: dict[str, float] | None
    # Multiclass final result (Balanced Random Forest)
    final_result_class_id: int
    final_result_label: str
    final_result_probabilities: dict[str, float] | None
    # Metadata & transparency
    probabilities_calibrated: bool
    calibration_notice: str
    scope_notice: str
    data_completeness: str
    derived_features: list[str]
    imputed_features: list[str]
    warnings: list[str]
    internal_horizon_day: int
    binary_artifact: str
    multiclass_artifact: str


def get_field_spec(feature_name: str) -> FieldSpec:
    return CORE_SPEC_BY_FEATURE[feature_name]


def _sanitize_description_for_gui(desc: str) -> str:
    """Keep field descriptions clear and free of checkpoint-day references."""
    text = desc
    text = text.replace("on or before the selected checkpoint day", "so far")
    text = text.replace("by the selected checkpoint day", "so far")
    text = text.replace("up to the checkpoint", "so far")
    text = text.replace("leading up to the checkpoint", "over the most recent 14 days")
    text = text.replace("by this checkpoint", "so far")
    text = text.replace("(must not exceed the selected checkpoint)", "")
    text = text.replace("(must not exceed checkpoint)", "")
    return " ".join(text.split())


def get_gui_field_description(feature_name: str) -> str:
    return _sanitize_description_for_gui(CORE_SPEC_BY_FEATURE[feature_name].description)


def validate_manual_inputs(
    raw_inputs: dict[str, Any],
    horizon_day: int = INTERNAL_HORIZON_DAY,
) -> tuple[dict[str, Any], list[str]]:
    """Validate raw manual form inputs strictly without inventing missing values.

    Returns (clean_core_values, errors). Blank optional fields remain None.
    """
    clean: dict[str, Any] = {}
    errors: list[str] = []

    for spec in CORE_FIELD_SPECS:
        raw = raw_inputs.get(spec.model_feature)
        text = "" if raw is None else str(raw).strip()

        if text == "":
            if spec.required:
                errors.append(f"{spec.excel_header}: This field is required.")
            else:
                clean[spec.model_feature] = None
            continue

        if spec.kind == "categorical":
            allowed = spec.allowed_values or CATEGORICAL_ALLOWED_VALUES.get(spec.model_feature, ())
            if text not in allowed:
                errors.append(f"{spec.excel_header}: '{text}' is not a valid option.")
            else:
                clean[spec.model_feature] = text
        elif spec.kind == "integer":
            try:
                fval = float(text)
            except ValueError:
                errors.append(f"{spec.excel_header}: Enter a whole number (got '{text}').")
                continue
            if not math.isfinite(fval) or not fval.is_integer():
                errors.append(f"{spec.excel_header}: Enter a whole number (got '{text}').")
                continue
            ival = int(fval)
            if spec.min_value is not None and ival < spec.min_value:
                errors.append(f"{spec.excel_header}: Must be at least {int(spec.min_value)}.")
                continue
            upper = min(spec.max_value, horizon_day) if (spec.cutoff_bounded and spec.max_value is not None) else spec.max_value
            if upper is not None and ival > upper:
                errors.append(f"{spec.excel_header}: Must be at most {int(upper)}.")
                continue
            clean[spec.model_feature] = ival
        else:  # number
            try:
                fval = float(text)
            except ValueError:
                errors.append(f"{spec.excel_header}: Enter a valid number (got '{text}').")
                continue
            if not math.isfinite(fval):
                errors.append(f"{spec.excel_header}: Enter a finite number.")
                continue
            if spec.min_value is not None and fval < spec.min_value:
                errors.append(f"{spec.excel_header}: Must be at least {spec.min_value:g}.")
                continue
            upper = min(spec.max_value, horizon_day) if (spec.cutoff_bounded and spec.max_value is not None) else spec.max_value
            if upper is not None and fval > upper:
                errors.append(f"{spec.excel_header}: Must be at most {upper:g}.")
                continue
            clean[spec.model_feature] = fval

    # Cross-field logical consistency checks
    sub = clean.get("assess_submitted_count")
    scored = clean.get("assess_scored_count")
    due = clean.get("assess_due_count_by_cutoff")
    due_sub = clean.get("assess_due_submitted_count")
    late_sub = clean.get("assess_late_submitted_count")
    if scored is not None and sub is not None and scored > sub:
        errors.append("Assessments Graded cannot exceed Assessments Submitted.")
    if due_sub is not None and due is not None and due_sub > due:
        errors.append("Due Assessments Completed cannot exceed Assessments Due.")
    if late_sub is not None and sub is not None and late_sub > sub:
        errors.append("Late Submissions cannot exceed Assessments Submitted.")

    min_s = clean.get("assess_min_score")
    mean_s = clean.get("assess_mean_score")
    max_s = clean.get("assess_max_score")
    if min_s is not None and max_s is not None and min_s > max_s:
        errors.append("Lowest Assessment Score cannot exceed Highest Assessment Score.")
    if mean_s is not None and min_s is not None and mean_s < min_s:
        errors.append("Average Assessment Score cannot be lower than Lowest Assessment Score.")
    if mean_s is not None and max_s is not None and mean_s > max_s:
        errors.append("Average Assessment Score cannot exceed Highest Assessment Score.")

    tc = clean.get("vle_total_clicks")
    pre_c = clean.get("vle_pre_course_clicks")
    rec_c = clean.get("vle_recent_clicks_14d")
    ad = clean.get("vle_active_days")
    rec_ad = clean.get("vle_recent_active_days_14d")
    first_d = clean.get("vle_first_click_day")
    last_d = clean.get("vle_last_click_day")
    if pre_c is not None and tc is not None and pre_c > tc:
        errors.append("Pre-Course Activities cannot exceed Total Learning Activities.")
    if rec_c is not None and tc is not None and rec_c > tc:
        errors.append("Recent Learning Activities cannot exceed Total Learning Activities.")
    if rec_ad is not None and ad is not None and rec_ad > ad:
        errors.append("Recent Active Days cannot exceed Active Learning Days.")
    if first_d is not None and last_d is not None and first_d > last_d:
        errors.append("First Activity Day cannot be later than Last Activity Day.")

    return clean, errors


class StandaloneOuladPredictor:
    """Loads the two fixed-horizon saved OULAD pipelines read-only and executes inference."""

    def __init__(self, models_dir: Path | None = None) -> None:
        self.models_dir = models_dir or BACKEND_DIR / "models" / "oulad"
        self.feature_names: list[str] = []
        self.numeric_features: list[str] = []
        self.categorical_features: list[str] = []
        self.binary_pipeline: Any = None
        self.multiclass_pipeline: Any = None
        self.binary_classes: list[int] = []
        self.multiclass_classes: list[int] = []
        self.loaded: bool = False

    def _verify_pipeline(self, pipe: Any, expected_classes: list[int], name: str) -> list[int]:
        if not hasattr(pipe, "named_steps") or "preprocessor" not in pipe.named_steps or "model" not in pipe.named_steps:
            raise ArtifactLoadError(f"{name} is missing expected 'preprocessor'/'model' steps.")
        pre = pipe.named_steps["preprocessor"]
        model = pipe.named_steps["model"]
        actual_classes = [int(c) for c in model.classes_]
        if actual_classes != expected_classes:
            raise ArtifactLoadError(
                f"{name} has unexpected classes_={actual_classes}; expected {expected_classes}."
            )
        num_cols = list(pre.transformers_[0][2])
        cat_cols = list(pre.transformers_[1][2])
        if set(num_cols) != set(self.numeric_features) or set(cat_cols) != set(self.categorical_features):
            raise ArtifactLoadError(f"{name} transformer columns do not match feature_metadata.json.")
        return actual_classes

    def load(self) -> None:
        feat_path = self.models_dir / FEATURE_METADATA_PATH.name
        cfg_path = self.models_dir / MODEL_CONFIG_PATH.name
        bin_path = self.models_dir / BINARY_MODEL_PATH.name
        mc_path = self.models_dir / MULTICLASS_MODEL_PATH.name

        for req in (feat_path, cfg_path, bin_path, mc_path):
            if not req.is_file():
                raise ArtifactLoadError(f"Required artifact file not found: {req}")

        feat_meta = json.loads(feat_path.read_text(encoding="utf-8"))
        self.feature_names = list(feat_meta["all_features"])
        self.numeric_features = list(feat_meta["numeric_features"])
        self.categorical_features = list(feat_meta["categorical_features"])
        if len(self.feature_names) != 57:
            raise ArtifactLoadError(f"Expected 57 features; found {len(self.feature_names)}.")

        # Verify saved config class mapping matches our constants
        cfg_meta = json.loads(cfg_path.read_text(encoding="utf-8"))
        expected_mc = cfg_meta.get("multiclass_label_encoding", {})
        for label, idx in expected_mc.items():
            if MULTICLASS_CLASS_MAPPING.get(int(idx)) != label:
                raise ArtifactLoadError(
                    f"Multiclass label mismatch in model_config.json: {idx} -> {label}"
                )

        self.binary_pipeline = joblib.load(bin_path)
        self.multiclass_pipeline = joblib.load(mc_path)
        self.binary_classes = self._verify_pipeline(self.binary_pipeline, [0, 1], BINARY_ARTIFACT_NAME)
        self.multiclass_classes = self._verify_pipeline(
            self.multiclass_pipeline, [0, 1, 2, 3], MULTICLASS_ARTIFACT_NAME
        )
        self.loaded = True

    def ensure_loaded(self) -> None:
        if not self.loaded:
            self.load()

    def predict(self, raw_inputs: dict[str, Any]) -> PredictionResult:
        """Validate inputs, reuse repository feature assembly, and invoke saved pipelines."""
        self.ensure_loaded()
        clean_core, errors = validate_manual_inputs(raw_inputs, horizon_day=INTERNAL_HORIZON_DAY)
        if errors:
            raise InputValidationError(errors)

        model_row, derived_feats, missing_feats = derive_and_assemble_features(
            clean_core,
            checkpoint_day=INTERNAL_HORIZON_DAY,
            all_model_features=self.feature_names,
        )
        completeness, warnings = assess_data_completeness(clean_core, missing_feats)

        # Build DataFrame in exact training column order and dtypes
        X_df = pd.DataFrame([model_row], columns=self.feature_names)
        for col in self.numeric_features:
            X_df[col] = pd.to_numeric(X_df[col], errors="coerce")
        for col in self.categorical_features:
            X_df[col] = X_df[col].apply(
                lambda v: np.nan if (v is None or (isinstance(v, str) and v.strip() == "")) else str(v)
            )

        bin_pred = int(self.binary_pipeline.predict(X_df)[0])
        bin_proba_arr = (
            np.asarray(self.binary_pipeline.predict_proba(X_df)[0], dtype=float)
            if hasattr(self.binary_pipeline, "predict_proba")
            else None
        )
        mc_pred = int(self.multiclass_pipeline.predict(X_df)[0])
        mc_proba_arr = (
            np.asarray(self.multiclass_pipeline.predict_proba(X_df)[0], dtype=float)
            if hasattr(self.multiclass_pipeline, "predict_proba")
            else None
        )

        bin_probs: dict[str, float] | None = None
        pos_prob: float | None = None
        if bin_proba_arr is not None:
            bin_probs = {
                BINARY_CLASS_MAPPING[cls_int]: round(float(bin_proba_arr[col_i]), 5)
                for col_i, cls_int in enumerate(self.binary_classes)
            }
            pos_prob = round(float(bin_proba_arr[self.binary_classes.index(1)]), 5)

        mc_probs: dict[str, float] | None = None
        if mc_proba_arr is not None:
            mc_probs = {
                MULTICLASS_CLASS_MAPPING[cls_int]: round(float(mc_proba_arr[col_i]), 5)
                for col_i, cls_int in enumerate(self.multiclass_classes)
            }

        # Explicit transparency notice about granular VLE activity breakdown fields
        granular_missing = [g for g in GRANULAR_VLE_ACTIVITY_COLUMNS if g in missing_feats]
        if granular_missing and len(granular_missing) == len(GRANULAR_VLE_ACTIVITY_COLUMNS):
            extra_note = (
                f"All {len(granular_missing)} granular online activity-type click fields cannot "
                "ordinarily be entered manually and were left missing (NaN) for pipeline median "
                "imputation rather than filled with arbitrary zeros."
            )
            if extra_note not in warnings:
                warnings.append(extra_note)

        return PredictionResult(
            risk_class_id=bin_pred,
            risk_label=BINARY_CLASS_MAPPING[bin_pred],
            risk_probability_positive=pos_prob,
            risk_class_probabilities=bin_probs,
            final_result_class_id=mc_pred,
            final_result_label=MULTICLASS_CLASS_MAPPING[mc_pred],
            final_result_probabilities=mc_probs,
            probabilities_calibrated=False,
            calibration_notice=UNCALIBRATED_NOTICE,
            scope_notice=RESEARCH_SCOPE_NOTICE,
            data_completeness=completeness,
            derived_features=derived_feats,
            imputed_features=missing_feats,
            warnings=warnings,
            internal_horizon_day=INTERNAL_HORIZON_DAY,
            binary_artifact=BINARY_ARTIFACT_NAME,
            multiclass_artifact=MULTICLASS_ARTIFACT_NAME,
        )

