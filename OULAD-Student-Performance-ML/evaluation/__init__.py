"""Evaluation metrics, visualizations, and runners for binary and multiclass OULAD models."""

from .evaluate_binary import evaluate_binary_model
from .evaluate_multiclass import evaluate_multiclass_model
from .metrics import compute_binary_metrics, compute_multiclass_metrics
from .visualizations import (
    extract_feature_importances,
    plot_binary_pr_curve,
    plot_binary_roc_curve,
    plot_confusion_matrix,
    plot_feature_importance,
    plot_multiclass_pr_curves,
)

__all__ = [
    "compute_binary_metrics",
    "compute_multiclass_metrics",
    "evaluate_binary_model",
    "evaluate_multiclass_model",
    "extract_feature_importances",
    "plot_binary_pr_curve",
    "plot_binary_roc_curve",
    "plot_confusion_matrix",
    "plot_feature_importance",
    "plot_multiclass_pr_curves",
]

