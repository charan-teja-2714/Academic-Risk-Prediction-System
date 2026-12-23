"""Global SHAP importance tables, summary bar plots, beeswarm plots, dependence plots, and cutoff comparison."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap

from .explainer import ShapExplanationResult
from .feature_grouping import (
    aggregate_shap_by_feature_group,
    compute_importance_tables,
    summarize_feature_category,
)


def _save_grouped_bar_plot(
    grouped_df: pd.DataFrame,
    title: str,
    xlabel: str,
    out_path: Path,
    top_n: int = 15,
) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sub = grouped_df.head(top_n).iloc[::-1]
    colors = ["#4F46E5" if not is_cat else "#0EA5E9" for is_cat in sub["is_categorical"]]
    fig, ax = plt.subplots(figsize=(9, 5.8))
    ax.barh(sub["feature"], sub["mean_abs_shap_grouped"], color=colors)
    ax.set_xlabel(xlabel, fontsize=10)
    ax.set_title(title, fontsize=11, fontweight="bold", pad=10)
    ax.grid(axis="x", linestyle="--", alpha=0.4)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.text(
        0.01,
        0.01,
        "Note: Indigo = numeric feature; Blue = grouped one-hot categorical feature. Non-causal model contribution.",
        fontsize=7.5,
        color="#475569",
    )
    plt.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def _save_beeswarm_plot(
    shap_matrix: np.ndarray,
    X_transformed: np.ndarray,
    feature_names: list[str],
    title: str,
    out_path: Path,
    max_display: int = 15,
) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=(9.5, 6.2))
    shap.summary_plot(
        shap_matrix,
        features=X_transformed,
        feature_names=feature_names,
        max_display=max_display,
        show=False,
        plot_type="dot",
    )
    plt.title(title, fontsize=11, fontweight="bold", pad=12)
    plt.tight_layout()
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def _save_dependence_plot(
    shap_matrix: np.ndarray,
    X_transformed: np.ndarray,
    encoded_feature_names: list[str],
    raw_df: pd.DataFrame,
    orig_feature: str,
    title: str,
    ylabel: str,
    out_path: Path,
) -> bool:
    """Plot SHAP value vs raw (unimputed) observed value for a top numeric feature."""
    enc_name = f"num__{orig_feature}"
    if enc_name not in encoded_feature_names or orig_feature not in raw_df.columns:
        return False
    idx = encoded_feature_names.index(enc_name)
    raw_vals = pd.to_numeric(raw_df[orig_feature], errors="coerce").to_numpy(dtype=float)
    valid_mask = np.isfinite(raw_vals)
    if valid_mask.sum() < 15:
        return False

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(7.5, 4.6))
    ax.scatter(
        raw_vals[valid_mask],
        shap_matrix[valid_mask, idx],
        s=14,
        alpha=0.5,
        c="#4F46E5",
        edgecolors="none",
    )
    ax.axhline(0.0, color="#64748b", linestyle="--", linewidth=1)
    ax.set_xlabel(f"{orig_feature} (observed non-missing values)", fontsize=10)
    ax.set_ylabel(ylabel, fontsize=10)
    ax.set_title(title, fontsize=10.5, fontweight="bold")
    ax.grid(alpha=0.25)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    plt.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    return True


def generate_global_artifacts(
    res: ShapExplanationResult,
    eval_raw_df: pd.DataFrame,
    numeric_features: list[str],
    categorical_features: list[str],
    out_dir: Path,
    make_plots: bool = True,
    make_dependence_plots: bool = False,
) -> dict[str, Any]:
    """Generate encoded & grouped importance CSVs, bar, beeswarm, and optional dependence plots."""
    tables_dir = out_dir / "tables"
    plots_dir = out_dir / "plots"
    tables_dir.mkdir(parents=True, exist_ok=True)
    plots_dir.mkdir(parents=True, exist_ok=True)

    prefix = f"{res.task}_day{res.cutoff_day}_{res.model_name}"
    saved: dict[str, Any] = {"tables": {}, "plots": {}, "grouped_dfs": {}}

    if res.task == "binary":
        enc_df, grp_df = compute_importance_tables(
            res.shap_values, res.encoded_feature_names, numeric_features, categorical_features
        )
        enc_path = tables_dir / f"{prefix}_encoded_importance.csv"
        grp_path = tables_dir / f"{prefix}_grouped_importance.csv"
        enc_df.to_csv(enc_path, index=False)
        grp_df.to_csv(grp_path, index=False)
        saved["tables"]["at_risk_encoded"] = str(enc_path)
        saved["tables"]["at_risk_grouped"] = str(grp_path)
        saved["grouped_dfs"]["At Risk (1)"] = grp_df

        if make_plots:
            bar_p = plots_dir / f"{prefix}_bar_grouped.png"
            _save_grouped_bar_plot(
                grp_df,
                title=f"Global Grouped SHAP — Binary At-Risk ({res.model_name}, Day {res.cutoff_day})",
                xlabel=f"Mean |SHAP| ({res.output_unit})",
                out_path=bar_p,
            )
            bee_p = plots_dir / f"{prefix}_beeswarm_encoded.png"
            _save_beeswarm_plot(
                res.shap_values,
                res.X_transformed,
                res.encoded_feature_names,
                title=f"SHAP Beeswarm — At-Risk ({res.model_name}, Day {res.cutoff_day}, unit: {res.output_unit})",
                out_path=bee_p,
            )
            saved["plots"]["bar"] = str(bar_p)
            saved["plots"]["beeswarm"] = str(bee_p)

        if make_dependence_plots:
            top_nums = [f for f in grp_df["feature"].tolist() if f in set(numeric_features)][:4]
            dep_paths = []
            for feat in top_nums:
                dp = plots_dir / f"{prefix}_dep_{feat}.png"
                if _save_dependence_plot(
                    res.shap_values,
                    res.X_transformed,
                    res.encoded_feature_names,
                    eval_raw_df,
                    feat,
                    title=f"SHAP Dependence: {feat} (Binary {res.model_name}, Day {res.cutoff_day})",
                    ylabel=f"SHAP contribution ({res.output_unit})",
                    out_path=dp,
                ):
                    dep_paths.append(str(dp))
            saved["plots"]["dependence"] = dep_paths
    else:
        for c_idx, cls_name in enumerate(res.class_labels):
            cls_slug = cls_name.lower()
            sv_c = res.shap_values[:, :, c_idx]
            enc_df, grp_df = compute_importance_tables(
                sv_c, res.encoded_feature_names, numeric_features, categorical_features
            )
            enc_path = tables_dir / f"{prefix}_{cls_slug}_encoded_importance.csv"
            grp_path = tables_dir / f"{prefix}_{cls_slug}_grouped_importance.csv"
            enc_df.to_csv(enc_path, index=False)
            grp_df.to_csv(grp_path, index=False)
            saved["tables"][f"{cls_name}_encoded"] = str(enc_path)
            saved["tables"][f"{cls_name}_grouped"] = str(grp_path)
            saved["grouped_dfs"][cls_name] = grp_df

            if make_plots and cls_name in {"Fail", "Withdrawn"}:
                bar_p = plots_dir / f"{prefix}_{cls_slug}_bar_grouped.png"
                _save_grouped_bar_plot(
                    grp_df,
                    title=f"Global Grouped SHAP — {cls_name} ({res.model_name}, Day {res.cutoff_day})",
                    xlabel=f"Mean |SHAP| ({res.output_unit})",
                    out_path=bar_p,
                )
                bee_p = plots_dir / f"{prefix}_{cls_slug}_beeswarm_encoded.png"
                _save_beeswarm_plot(
                    sv_c,
                    res.X_transformed,
                    res.encoded_feature_names,
                    title=f"SHAP Beeswarm — {cls_name} ({res.model_name}, Day {res.cutoff_day}, {res.output_unit})",
                    out_path=bee_p,
                )
                saved["plots"][f"{cls_name}_bar"] = str(bar_p)
                saved["plots"][f"{cls_name}_beeswarm"] = str(bee_p)

    # Save exact sample SHAP matrices (compressed NPZ, NO student IDs!) for independent verification
    npz_dir = out_dir / "shap_samples"
    npz_dir.mkdir(parents=True, exist_ok=True)
    npz_path = npz_dir / f"{prefix}_samples.npz"
    np.savez_compressed(
        npz_path,
        shap_values=res.shap_values,
        base_values=res.base_values,
        model_outputs=res.model_outputs,
        predicted_probabilities=res.predicted_probabilities,
        encoded_feature_names=np.array(res.encoded_feature_names, dtype=object),
    )
    saved["sample_npz"] = str(npz_path)
    return saved


def build_cutoff_comparison(
    binary_grouped_by_cutoff: dict[int, pd.DataFrame],
    out_dir: Path,
    model_name: str,
) -> tuple[pd.DataFrame, pd.DataFrame, str]:
    """Compare grouped feature importance and domain shares across cutoffs 28, 60, 90, 120."""
    cutoffs = sorted(binary_grouped_by_cutoff.keys())
    long_rows = []
    domain_rows = []

    for t in cutoffs:
        df = binary_grouped_by_cutoff[t].copy()
        df["domain"] = [summarize_feature_category(f) for f in df["feature"]]
        total_imp = float(df["mean_abs_shap_grouped"].sum()) or 1.0
        for _, r in df.iterrows():
            long_rows.append(
                {
                    "cutoff_day": t,
                    "feature": r["feature"],
                    "domain": r["domain"],
                    "rank": int(r["rank"]),
                    "mean_abs_shap_grouped": round(float(r["mean_abs_shap_grouped"]), 6),
                    "share_pct": round(float(r["mean_abs_shap_grouped"]) / total_imp * 100.0, 3),
                }
            )
        dom_sum = df.groupby("domain")["mean_abs_shap_grouped"].sum()
        for dom, val in dom_sum.items():
            domain_rows.append(
                {
                    "cutoff_day": t,
                    "domain": dom,
                    "mean_abs_shap_sum": round(float(val), 6),
                    "share_pct": round(float(val) / total_imp * 100.0, 3),
                }
            )

    long_df = pd.DataFrame(long_rows)
    dom_df = pd.DataFrame(domain_rows)

    tables_dir = out_dir / "tables"
    plots_dir = out_dir / "plots"
    tables_dir.mkdir(parents=True, exist_ok=True)
    plots_dir.mkdir(parents=True, exist_ok=True)
    long_df.to_csv(tables_dir / f"cutoff_comparison_features_{model_name}.csv", index=False)
    dom_df.to_csv(tables_dir / f"cutoff_comparison_domains_{model_name}.csv", index=False)

    # Stacked bar plot of domain importance share across cutoffs
    pivot = dom_df.pivot(index="cutoff_day", columns="domain", values="share_pct").fillna(0.0)
    plot_path = plots_dir / f"cutoff_domain_share_{model_name}.png"
    fig, ax = plt.subplots(figsize=(8.2, 4.8))
    domain_order = [d for d in ["Assessment Performance", "VLE Online Engagement", "Enrollment Context", "Student Background"] if d in pivot.columns]
    colors = {
        "Assessment Performance": "#DC2626",
        "VLE Online Engagement": "#4F46E5",
        "Enrollment Context": "#0EA5E9",
        "Student Background": "#64748B",
    }
    bottom = np.zeros(len(pivot))
    x_labels = [f"Day {t}" for t in pivot.index]
    for dom in domain_order:
        vals = pivot[dom].to_numpy()
        ax.bar(x_labels, vals, bottom=bottom, label=dom, color=colors[dom], width=0.55)
        bottom += vals
    ax.set_ylabel("Share of Total Mean |SHAP| (%)", fontsize=10)
    ax.set_title(f"Feature Domain Importance Share Across Cutoffs ({model_name}, Binary At-Risk)", fontsize=10.5, fontweight="bold")
    ax.set_ylim(0, 105)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2, frameon=False, fontsize=9)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    plt.tight_layout()
    fig.savefig(plot_path, dpi=150, bbox_inches="tight")
    plt.close(fig)

    return long_df, dom_df, str(plot_path)

