"""Exact mapping and additive grouping from one-hot encoded columns to original features."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def map_encoded_to_original_feature(
    encoded_name: str,
    numeric_features: list[str],
    categorical_features: list[str],
) -> str:
    """Map a sklearn ColumnTransformer output column name to its original feature name.

    Uses exact longest-prefix matching against known categorical_features to avoid
    bugs when feature names themselves contain underscores (e.g., highest_education,
    imd_band, age_band).
    """
    # Strip transformer prefix (e.g., 'num__', 'cat__')
    if "__" in encoded_name:
        prefix, body = encoded_name.split("__", 1)
    else:
        prefix, body = "", encoded_name

    if prefix.startswith("num") or body in numeric_features:
        if body in numeric_features:
            return body

    # Longest-first match against categorical_features for 'cat__<feat>_<category>'
    for cat in sorted(categorical_features, key=len, reverse=True):
        if body == cat or body.startswith(f"{cat}_"):
            return cat

    if body in categorical_features:
        return body

    raise ValueError(f"Cannot map encoded feature name '{encoded_name}' to any known original feature.")


def build_feature_group_map(
    encoded_feature_names: list[str],
    numeric_features: list[str],
    categorical_features: list[str],
) -> tuple[dict[str, str], dict[str, list[int]]]:
    """Build (encoded_name -> original_name, original_name -> list of encoded column indices)."""
    enc_to_orig: dict[str, str] = {}
    orig_to_indices: dict[str, list[int]] = {}
    for idx, name in enumerate(encoded_feature_names):
        orig = map_encoded_to_original_feature(name, numeric_features, categorical_features)
        enc_to_orig[name] = orig
        orig_to_indices.setdefault(orig, []).append(idx)
    return enc_to_orig, orig_to_indices


def aggregate_shap_by_feature_group(
    shap_matrix: np.ndarray,
    encoded_feature_names: list[str],
    numeric_features: list[str],
    categorical_features: list[str],
) -> tuple[np.ndarray, list[str]]:
    """Sum SHAP contributions across one-hot columns belonging to the same original feature.

    Summing disjoint Shapley attributions preserves exact additivity:
        base_value + sum(grouped_shap[i]) == base_value + sum(encoded_shap[i]) == model_output.
    """
    if shap_matrix.ndim != 2:
        raise ValueError(f"Expected 2D SHAP matrix (n_samples, n_encoded); got shape {shap_matrix.shape}")
    if shap_matrix.shape[1] != len(encoded_feature_names):
        raise ValueError(
            f"SHAP columns ({shap_matrix.shape[1]}) != encoded feature names ({len(encoded_feature_names)})"
        )

    _, orig_to_indices = build_feature_group_map(
        encoded_feature_names, numeric_features, categorical_features
    )
    # Preserve deterministic order: numeric features first, then categorical features
    ordered_groups = [f for f in [*numeric_features, *categorical_features] if f in orig_to_indices]
    grouped = np.zeros((shap_matrix.shape[0], len(ordered_groups)), dtype=float)
    for g_idx, feat in enumerate(ordered_groups):
        cols = orig_to_indices[feat]
        grouped[:, g_idx] = np.sum(shap_matrix[:, cols], axis=1)
    return grouped, ordered_groups


def compute_importance_tables(
    shap_matrix: np.ndarray,
    encoded_feature_names: list[str],
    numeric_features: list[str],
    categorical_features: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute both encoded-level and original-feature-group mean |SHAP| tables."""
    enc_to_orig, _ = build_feature_group_map(
        encoded_feature_names, numeric_features, categorical_features
    )
    enc_mean_abs = np.mean(np.abs(shap_matrix), axis=0)
    enc_mean_signed = np.mean(shap_matrix, axis=0)

    encoded_df = pd.DataFrame(
        {
            "encoded_feature": encoded_feature_names,
            "original_feature": [enc_to_orig[n] for n in encoded_feature_names],
            "mean_abs_shap": enc_mean_abs,
            "mean_signed_shap": enc_mean_signed,
        }
    ).sort_values("mean_abs_shap", ascending=False).reset_index(drop=True)
    encoded_df["rank"] = np.arange(1, len(encoded_df) + 1)

    grouped_matrix, group_names = aggregate_shap_by_feature_group(
        shap_matrix, encoded_feature_names, numeric_features, categorical_features
    )
    grp_mean_abs_of_sum = np.mean(np.abs(grouped_matrix), axis=0)
    grp_mean_signed = np.mean(grouped_matrix, axis=0)

    # Also compute sum of encoded mean |SHAP| strictly as a secondary diagnostic reference
    sum_enc_map = encoded_df.groupby("original_feature")["mean_abs_shap"].sum().to_dict()

    grouped_df = pd.DataFrame(
        {
            "feature": group_names,
            "is_categorical": [f in set(categorical_features) for f in group_names],
            "n_encoded_columns": [
                sum(1 for n in encoded_feature_names if enc_to_orig[n] == f) for f in group_names
            ],
            "mean_abs_shap_grouped": grp_mean_abs_of_sum,
            "mean_signed_shap": grp_mean_signed,
            "sum_encoded_mean_abs_ref": [float(sum_enc_map.get(f, 0.0)) for f in group_names],
        }
    ).sort_values("mean_abs_shap_grouped", ascending=False).reset_index(drop=True)
    grouped_df["rank"] = np.arange(1, len(grouped_df) + 1)

    return encoded_df, grouped_df


def summarize_feature_category(feature_name: str) -> str:
    """High-level domain grouping for cutoff comparison discussion."""
    if feature_name.startswith("assess_") or feature_name == "has_assessment_submission":
        return "Assessment Performance"
    if feature_name.startswith("vle_") or feature_name == "has_vle_activity":
        return "VLE Online Engagement"
    if feature_name in {"module_presentation_length", "date_registration"}:
        return "Enrollment Context"
    return "Student Background"


def to_serializable_feature_list(df: pd.DataFrame, top_n: int = 15) -> list[dict[str, Any]]:
    records = df.head(top_n).to_dict(orient="records")
    return [
        {k: (round(float(v), 6) if isinstance(v, (float, np.floating)) else v) for k, v in r.items()}
        for r in records
    ]

