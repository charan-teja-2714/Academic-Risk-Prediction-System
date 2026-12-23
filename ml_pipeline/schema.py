"""Academic data schema contract and feature scaling helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SCHEMA_PATH = PROJECT_ROOT / "config" / "academic_schema.json"

RISK_LABELS = ["Low", "Moderate", "High"]
RISK_LABEL_TO_INT = {"Low": 0, "Moderate": 1, "High": 2}
INT_TO_RISK_LABEL = {0: "Low", 1: "Moderate", 2: "High"}


def load_schema(schema_path: Path | str | None = None) -> dict[str, Any]:
    """Load the academic schema JSON definition."""
    path = Path(schema_path) if schema_path else DEFAULT_SCHEMA_PATH
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def get_feature_columns(schema: dict[str, Any]) -> list[dict[str, Any]]:
    """Return ordered list of ML feature column definitions from schema."""
    return [col for col in schema.get("columns", []) if col.get("role") == "feature"]


def get_feature_names(schema: dict[str, Any]) -> list[str]:
    """Return ordered list of ML feature column names."""
    return [col["name"] for col in get_feature_columns(schema)]


def get_feature_display_map(schema: dict[str, Any]) -> dict[str, str]:
    """Map canonical feature name to human-readable label."""
    return {col["name"]: col.get("display_name", col["name"]) for col in get_feature_columns(schema)}


def scale_value_to_model_range(
    value: float | None,
    raw_min: float | None,
    raw_max: float | None,
    model_min: float | None,
    model_max: float | None,
) -> float | None:
    """Linearly rescale a numeric value from the configured Excel range onto the model scale."""
    if value is None:
        return None
    if None in (raw_min, raw_max, model_min, model_max):
        return float(value)
    if raw_max == raw_min:
        return float(model_min)
    if raw_min == model_min and raw_max == model_max:
        return float(value)
    ratio = (float(value) - float(raw_min)) / (float(raw_max) - float(raw_min))
    return float(model_min) + ratio * (float(model_max) - float(model_min))


def derive_risk_category(
    final_exam_score: float,
    high_risk_lt: float = 50.0,
    moderate_risk_lt: float = 65.0,
) -> str:
    """Derive ground-truth training risk label from final_exam_score.

    NOTE: Used strictly during offline ML dataset labeling — NEVER for runtime
    inference predictions, which come from the trained classifier.
    """
    if final_exam_score < high_risk_lt:
        return "High"
    if final_exam_score < moderate_risk_lt:
        return "Moderate"
    return "Low"

