"""Individual anonymized enrollment explanations, waterfall plots, and consistency records."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap

from .explainer import ShapExplanationResult
from .faculty_explanations import generate_faculty_narrative
from .feature_grouping import aggregate_shap_by_feature_group


def select_representative_indices(
    eval_raw_df: pd.DataFrame,
    at_risk_probs: np.ndarray,
) -> list[tuple[str, int]]:
    """Select representative holdout examples WITHOUT touching test labels (purely predicted probs & missingness)."""
    used: set[int] = set()
    chosen: list[tuple[str, int]] = []

    def pick(label: str, idx: int) -> None:
        if idx not in used:
            used.add(idx)
            chosen.append((label, idx))

    order_desc = np.argsort(-at_risk_probs)
    pick("highest_predicted_risk", int(order_desc[0]))

    border_order = np.argsort(np.abs(at_risk_probs - 0.5))
    for i in border_order:
        if int(i) not in used:
            pick("borderline_risk", int(i))
            break

    order_asc = np.argsort(at_risk_probs)
    for i in order_asc:
        if int(i) not in used:
            pick("low_predicted_risk", int(i))
            break

    # Missing-assessment case (explicitly demonstrates missing-value faculty wording)
    if "assess_mean_score" in eval_raw_df.columns:
        miss_mask = eval_raw_df["assess_mean_score"].isna().to_numpy()
        for i in order_desc:
            if miss_mask[int(i)] and int(i) not in used:
                pick("missing_assessment_case", int(i))
                break

    return chosen


def _save_grouped_waterfall_plot(
    grouped_vals: np.ndarray,
    base_value: float,
    group_names: list[str],
    raw_row: pd.Series,
    title: str,
    out_path: Path,
    max_display: int = 12,
) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    display_data = []
    for fname in group_names:
        val = raw_row.get(fname)
        if val is None or (isinstance(val, float) and math.isnan(val)):
            display_data.append("MISSING")
        elif isinstance(val, (float, np.floating)):
            display_data.append(f"{float(val):.2f}")
        else:
            display_data.append(str(val))

    exp = shap.Explanation(
        values=grouped_vals,
        base_values=float(base_value),
        data=np.array(display_data, dtype=object),
        feature_names=group_names,
    )
    fig = plt.figure(figsize=(9.2, 5.8))
    shap.plots.waterfall(exp, max_display=max_display, show=False)
    plt.title(title, fontsize=10, fontweight="bold", pad=14)
    plt.tight_layout()
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def generate_individual_examples(
    res: ShapExplanationResult,
    eval_raw_df: pd.DataFrame,
    numeric_features: list[str],
    categorical_features: list[str],
    selected_indices: list[tuple[str, int]],
    out_dir: Path,
    class_filter: tuple[str, ...] | None = None,
) -> list[dict[str, Any]]:
    """Generate anonymized per-enrollment SHAP breakdowns, waterfall plots, and faculty narratives."""
    wf_dir = out_dir / "waterfalls"
    wf_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []

    if res.task == "binary":
        grp_mat, grp_names = aggregate_shap_by_feature_group(
            res.shap_values, res.encoded_feature_names, numeric_features, categorical_features
        )
        base_val = float(res.base_values[0])
        for rank_i, (case_tag, row_idx) in enumerate(selected_indices, start=1):
            ref = f"ENROLL-D{res.cutoff_day}-{rank_i:03d}"
            raw_row = eval_raw_df.iloc[row_idx]
            pred_prob = float(res.predicted_probabilities[row_idx, 1])
            pred_label = "At Risk (1)" if pred_prob >= 0.5 else "Not At Risk (0)"
            actual_model_out = float(res.model_outputs[row_idx])
            g_vals = grp_mat[row_idx]
            reconstructed = float(base_val + np.sum(g_vals))
            err = abs(reconstructed - actual_model_out)

            # Build ranked factor lists (strictly excluding id_student or target!)
            factors = []
            missing_feats = []
            for g_idx, fname in enumerate(grp_names):
                rv = raw_row.get(fname)
                is_miss = rv is None or (isinstance(rv, (float, np.floating)) and math.isnan(float(rv)))
                if is_miss:
                    missing_feats.append(fname)
                factors.append(
                    {
                        "feature": fname,
                        "raw_value": None if is_miss else (round(float(rv), 4) if isinstance(rv, (int, float, np.number)) else str(rv)),
                        "shap_value": round(float(g_vals[g_idx]), 6),
                        "was_missing": bool(is_miss),
                    }
                )
            inc = sorted([f for f in factors if f["shap_value"] > 1e-5], key=lambda x: -x["shap_value"])
            dec = sorted([f for f in factors if f["shap_value"] < -1e-5], key=lambda x: x["shap_value"])

            wf_path = wf_dir / f"{res.task}_day{res.cutoff_day}_{res.model_name}_{ref}.png"
            _save_grouped_waterfall_plot(
                g_vals,
                base_val,
                grp_names,
                raw_row,
                title=f"{ref} ({case_tag}) — Binary At-Risk ({res.model_name}, Day {res.cutoff_day}, {res.output_unit})",
                out_path=wf_path,
            )

            narrative = generate_faculty_narrative(
                enrollment_ref=ref,
                cutoff_day=res.cutoff_day,
                predicted_label=pred_label,
                predicted_prob=pred_prob,
                baseline_prob=base_val if res.output_space == "probability" else float("nan"),
                top_risk_factors=inc[:4],
                top_protective_factors=dec[:4],
                output_unit=res.output_unit,
                target_label="at-risk",
                missing_features_note=missing_feats[:6] if missing_feats else None,
            )

            records.append(
                {
                    "enrollment_ref": ref,
                    "case_selection_tag": case_tag,
                    "cutoff_day": res.cutoff_day,
                    "task": res.task,
                    "model": res.model_name,
                    "output_space": res.output_space,
                    "output_unit": res.output_unit,
                    "predicted_outcome": pred_label,
                    "predicted_at_risk_probability": round(pred_prob, 5),
                    "baseline_value": round(base_val, 5),
                    "reconstructed_output": round(reconstructed, 6),
                    "actual_model_output": round(actual_model_out, 6),
                    "additivity_abs_error": float(f"{err:.3e}"),
                    "top_risk_increasing_factors": inc[:6],
                    "top_risk_decreasing_factors": dec[:6],
                    "missing_features_count": len(missing_feats),
                    "waterfall_plot": str(wf_path),
                    "faculty_explanation": narrative,
                }
            )
    else:
        target_classes = class_filter or res.class_labels
        for rank_i, (case_tag, row_idx) in enumerate(selected_indices[:2], start=1):
            ref = f"ENROLL-D{res.cutoff_day}-{rank_i:03d}"
            raw_row = eval_raw_df.iloc[row_idx]
            probs = res.predicted_probabilities[row_idx]
            pred_idx = int(np.argmax(probs))
            pred_label = res.class_labels[pred_idx]

            per_class_explanations: dict[str, Any] = {}
            for c_idx, cls_name in enumerate(res.class_labels):
                if cls_name not in target_classes:
                    continue
                grp_mat, grp_names = aggregate_shap_by_feature_group(
                    res.shap_values[:, :, c_idx],
                    res.encoded_feature_names,
                    numeric_features,
                    categorical_features,
                )
                base_val = float(res.base_values[c_idx])
                g_vals = grp_mat[row_idx]
                actual_model_out = float(res.model_outputs[row_idx, c_idx])
                reconstructed = float(base_val + np.sum(g_vals))
                err = abs(reconstructed - actual_model_out)

                factors = []
                for g_idx, fname in enumerate(grp_names):
                    rv = raw_row.get(fname)
                    is_miss = rv is None or (isinstance(rv, (float, np.floating)) and math.isnan(float(rv)))
                    factors.append(
                        {
                            "feature": fname,
                            "raw_value": None if is_miss else (round(float(rv), 4) if isinstance(rv, (int, float, np.number)) else str(rv)),
                            "shap_value": round(float(g_vals[g_idx]), 6),
                            "was_missing": bool(is_miss),
                        }
                    )
                inc = sorted([f for f in factors if f["shap_value"] > 1e-5], key=lambda x: -x["shap_value"])
                dec = sorted([f for f in factors if f["shap_value"] < -1e-5], key=lambda x: x["shap_value"])

                wf_path = wf_dir / f"{res.task}_day{res.cutoff_day}_{res.model_name}_{ref}_{cls_name.lower()}.png"
                if cls_name in {"Fail", "Withdrawn"}:
                    _save_grouped_waterfall_plot(
                        g_vals,
                        base_val,
                        grp_names,
                        raw_row,
                        title=f"{ref} ({case_tag}) — Class '{cls_name}' ({res.model_name}, Day {res.cutoff_day}, {res.output_unit})",
                        out_path=wf_path,
                    )

                per_class_explanations[cls_name] = {
                    "predicted_class_probability": round(float(probs[c_idx]), 5),
                    "baseline_value": round(base_val, 5),
                    "reconstructed_output": round(reconstructed, 6),
                    "actual_model_output": round(actual_model_out, 6),
                    "additivity_abs_error": float(f"{err:.3e}"),
                    "top_increasing_factors": inc[:5],
                    "top_decreasing_factors": dec[:5],
                    "waterfall_plot": str(wf_path) if cls_name in {"Fail", "Withdrawn"} else None,
                }

            records.append(
                {
                    "enrollment_ref": ref,
                    "case_selection_tag": case_tag,
                    "cutoff_day": res.cutoff_day,
                    "task": res.task,
                    "model": res.model_name,
                    "output_space": res.output_space,
                    "output_unit": res.output_unit,
                    "predicted_outcome": pred_label,
                    "predicted_probabilities": {
                        lbl: round(float(probs[i]), 5) for i, lbl in enumerate(res.class_labels)
                    },
                    "class_explanations": per_class_explanations,
                }
            )
    return records

