"""Publication-quality PNG evaluation plots using headless matplotlib."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score, roc_curve
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import label_binarize

from utils import ensure_parent_dir


def plot_confusion_matrix(
    cm: np.ndarray | list[list[int]],
    labels: list[str],
    title: str,
    output_path: Path,
) -> Path:
    """Plot confusion matrix heatmap annotated with raw counts and row-normalized percentages."""
    ensure_parent_dir(output_path)
    arr = np.asarray(cm, dtype=float)
    row_sums = arr.sum(axis=1, keepdims=True)
    pct = np.divide(arr, row_sums, out=np.zeros_like(arr), where=row_sums != 0) * 100.0
    annot = np.array(
        [[f"{int(arr[i, j])}\n({pct[i, j]:.1f}%)" for j in range(arr.shape[1])] for i in range(arr.shape[0])]
    )

    fig, ax = plt.subplots(figsize=(7.5, 6.0))
    sns.heatmap(
        pct,
        annot=annot,
        fmt="",
        cmap="Blues",
        vmin=0.0,
        vmax=100.0,
        xticklabels=labels,
        yticklabels=labels,
        cbar_kws={"label": "Row Percentage (%)"},
        ax=ax,
    )
    ax.set_title(title, fontsize=12, fontweight="bold", pad=12)
    ax.set_xlabel("Predicted Label", fontsize=11)
    ax.set_ylabel("True Label", fontsize=11)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    return output_path


def plot_binary_roc_curve(
    y_true: np.ndarray,
    y_proba_pos: np.ndarray,
    title: str,
    output_path: Path,
) -> Path:
    """Plot binary ROC curve with AUC score and diagonal random baseline."""
    ensure_parent_dir(output_path)
    fpr, tpr, _ = roc_curve(y_true, y_proba_pos)
    auc_score = roc_auc_score(y_true, y_proba_pos)

    fig, ax = plt.subplots(figsize=(6.8, 5.5))
    ax.plot(fpr, tpr, color="#1d4ed8", linewidth=2.0, label=f"ROC curve (AUC = {auc_score:.4f})")
    ax.plot([0, 1], [0, 1], color="#6b7280", linestyle="--", linewidth=1.2, label="Random baseline")
    ax.set_xlim(0.0, 1.0)
    ax.set_ylim(0.0, 1.02)
    ax.set_xlabel("False Positive Rate", fontsize=11)
    ax.set_ylabel("True Positive Rate (Recall)", fontsize=11)
    ax.set_title(title, fontsize=12, fontweight="bold", pad=10)
    ax.grid(alpha=0.3)
    ax.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    return output_path


def plot_binary_pr_curve(
    y_true: np.ndarray,
    y_proba_pos: np.ndarray,
    title: str,
    output_path: Path,
) -> Path:
    """Plot binary Precision-Recall curve with Average Precision (PR-AUC) and prevalence baseline."""
    ensure_parent_dir(output_path)
    precision, recall, _ = precision_recall_curve(y_true, y_proba_pos)
    ap_score = average_precision_score(y_true, y_proba_pos)
    prevalence = float(np.mean(y_true))

    fig, ax = plt.subplots(figsize=(6.8, 5.5))
    ax.plot(recall, precision, color="#0f766e", linewidth=2.0, label=f"PR curve (AP = {ap_score:.4f})")
    ax.axhline(
        prevalence,
        color="#6b7280",
        linestyle="--",
        linewidth=1.2,
        label=f"Positive prevalence ({prevalence:.3f})",
    )
    ax.set_xlim(0.0, 1.0)
    ax.set_ylim(0.0, 1.02)
    ax.set_xlabel("Recall", fontsize=11)
    ax.set_ylabel("Precision", fontsize=11)
    ax.set_title(title, fontsize=12, fontweight="bold", pad=10)
    ax.grid(alpha=0.3)
    ax.legend(loc="lower left")
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    return output_path


def plot_multiclass_pr_curves(
    y_true: np.ndarray,
    y_proba: np.ndarray,
    label_names: list[str],
    title: str,
    output_path: Path,
) -> Path:
    """Plot one-vs-rest Precision-Recall curves for every class in the multiclass task."""
    ensure_parent_dir(output_path)
    classes = list(range(len(label_names)))
    y_bin = label_binarize(y_true, classes=classes)
    palette = ["#1d4ed8", "#0f766e", "#d97706", "#b91c1c"]

    fig, ax = plt.subplots(figsize=(7.2, 5.8))
    for i, name in enumerate(label_names):
        if len(np.unique(y_bin[:, i])) < 2:
            continue
        precision, recall, _ = precision_recall_curve(y_bin[:, i], y_proba[:, i])
        ap = average_precision_score(y_bin[:, i], y_proba[:, i])
        ax.plot(
            recall,
            precision,
            color=palette[i % len(palette)],
            linewidth=1.8,
            label=f"{name} (AP = {ap:.4f})",
        )

    ax.set_xlim(0.0, 1.0)
    ax.set_ylim(0.0, 1.02)
    ax.set_xlabel("Recall", fontsize=11)
    ax.set_ylabel("Precision", fontsize=11)
    ax.set_title(title, fontsize=12, fontweight="bold", pad=10)
    ax.grid(alpha=0.3)
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    return output_path


def extract_feature_importances(pipeline: Pipeline) -> pd.DataFrame | None:
    """Extract sorted feature importances from a fitted sklearn Pipeline if supported."""
    if "preprocessor" not in pipeline.named_steps or "model" not in pipeline.named_steps:
        return None
    model = pipeline.named_steps["model"]
    if not hasattr(model, "feature_importances_"):
        return None
    preprocessor = pipeline.named_steps["preprocessor"]
    feature_names = [str(name) for name in preprocessor.get_feature_names_out()]
    importances = np.asarray(model.feature_importances_, dtype=float)
    df = pd.DataFrame({"feature": feature_names, "importance": importances})
    return df.sort_values("importance", ascending=False).reset_index(drop=True)


def plot_feature_importance(
    importance_df: pd.DataFrame,
    title: str,
    output_path: Path,
    top_n: int = 20,
) -> Path:
    """Plot horizontal bar chart of the top-N most important transformed features."""
    ensure_parent_dir(output_path)
    top = importance_df.head(top_n).iloc[::-1]

    fig, ax = plt.subplots(figsize=(9.0, max(5.0, top_n * 0.3)))
    ax.barh(top["feature"], top["importance"], color="#2563eb")
    ax.set_xlabel("Feature Importance", fontsize=11)
    ax.set_title(title, fontsize=12, fontweight="bold", pad=10)
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
    return output_path

