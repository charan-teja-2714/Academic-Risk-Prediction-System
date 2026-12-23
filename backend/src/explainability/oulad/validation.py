"""Mathematical verification of SHAP shapes, alignment, additivity, direction, and leakage safety."""

from __future__ import annotations

import logging
from typing import Any

import numpy as np

from src.modeling.oulad.config import PROHIBITED_COLUMNS

from .explainer import ShapExplanationResult
from .feature_grouping import aggregate_shap_by_feature_group

logger = logging.getLogger(__name__)


def verify_shap_result(
    res: ShapExplanationResult,
    raw_feature_columns: list[str],
    numeric_features: list[str],
    categorical_features: list[str],
    tolerance: float | None = None,
) -> dict[str, Any]:
    """Run exhaustive correctness and additivity checks on a ShapExplanationResult."""
    tol = tolerance if tolerance is not None else (1e-4 if res.output_space == "probability" else 1e-3)
    checks: list[dict[str, Any]] = []

    def add(name: str, passed: bool, detail: str) -> None:
        checks.append({"check": name, "passed": bool(passed), "detail": detail})
        if not passed:
            logger.error("SHAP VERIFICATION FAILED [%s]: %s", name, detail)

    n_samples, n_enc = res.X_transformed.shape
    add(
        "feature_name_alignment",
        len(res.encoded_feature_names) == n_enc,
        f"encoded_feature_names={len(res.encoded_feature_names)}, X_transformed_cols={n_enc}",
    )

    bad_cols = sorted(set(raw_feature_columns) & PROHIBITED_COLUMNS)
    add(
        "no_identifiers_or_targets_in_inputs",
        len(bad_cols) == 0,
        "No prohibited columns in explanation input." if not bad_cols else f"Found: {bad_cols}",
    )

    add(
        "probabilities_sum_to_one",
        bool(np.allclose(res.predicted_probabilities.sum(axis=1), 1.0, atol=1e-5)),
        f"max_prob_sum_err={float(np.max(np.abs(res.predicted_probabilities.sum(axis=1) - 1.0))):.2e}",
    )

    if res.task == "binary":
        add(
            "binary_shape_and_classes",
            res.shap_values.shape == (n_samples, n_enc) and res.class_indices == (0, 1),
            f"shape={res.shap_values.shape}, classes={res.class_indices}",
        )
        recons_enc = float(res.base_values[0]) + res.shap_values.sum(axis=1)
        err_enc = float(np.max(np.abs(recons_enc - res.model_outputs)))
        add(
            "encoded_additivity",
            err_enc <= tol,
            f"space={res.output_space}, max_abs_err={err_enc:.3e}, tol={tol:.1e}",
        )
        grp_sv, _ = aggregate_shap_by_feature_group(
            res.shap_values, res.encoded_feature_names, numeric_features, categorical_features
        )
        recons_grp = float(res.base_values[0]) + grp_sv.sum(axis=1)
        err_grp = float(np.max(np.abs(recons_grp - res.model_outputs)))
        add(
            "grouped_additivity",
            err_grp <= tol,
            f"space={res.output_space}, max_abs_err={err_grp:.3e}, tol={tol:.1e}",
        )
    else:
        n_cls = len(res.class_labels)
        add(
            "multiclass_shape_and_classes",
            res.shap_values.shape == (n_samples, n_enc, n_cls) and res.class_indices == (0, 1, 2, 3),
            f"shape={res.shap_values.shape}, classes={res.class_indices} ({res.class_labels})",
        )
        recons_enc = res.base_values[None, :] + res.shap_values.sum(axis=1)
        err_enc = float(np.max(np.abs(recons_enc - res.model_outputs)))
        add(
            "encoded_additivity",
            err_enc <= tol,
            f"space={res.output_space}, max_abs_err={err_enc:.3e}, tol={tol:.1e}",
        )
        max_grp_err = 0.0
        for c_idx in range(n_cls):
            grp_sv, _ = aggregate_shap_by_feature_group(
                res.shap_values[:, :, c_idx],
                res.encoded_feature_names,
                numeric_features,
                categorical_features,
            )
            recons_grp = float(res.base_values[c_idx]) + grp_sv.sum(axis=1)
            max_grp_err = max(max_grp_err, float(np.max(np.abs(recons_grp - res.model_outputs[:, c_idx]))))
        add(
            "grouped_additivity",
            max_grp_err <= tol,
            f"space={res.output_space}, max_abs_err={max_grp_err:.3e}, tol={tol:.1e}",
        )

    all_passed = all(c["passed"] for c in checks)
    return {
        "model_name": res.model_name,
        "task": res.task,
        "cutoff_day": res.cutoff_day,
        "output_space": res.output_space,
        "output_unit": res.output_unit,
        "explainer_type": res.explainer_type,
        "background_size": res.background_size,
        "eval_size": res.eval_size,
        "all_passed": all_passed,
        "checks": checks,
    }

