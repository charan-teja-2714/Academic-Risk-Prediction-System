"""Comprehensive evaluation metrics for 4-class outcome and binary academic risk tasks."""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_recall_fscore_support,
    precision_score,
    recall_score,
    roc_auc_score,
)

from .config import BINARY_LABELS, MULTICLASS_LABELS


def compute_multiclass_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_proba: np.ndarray | None = None,
    labels: tuple[int, ...] = (0, 1, 2, 3),
    label_names: tuple[str, ...] = MULTICLASS_LABELS,
) -> dict[str, Any]:
    precision, recall, f1, support = precision_recall_fscore_support(
        y_true, y_pred, labels=list(labels), zero_division=0
    )
    per_class = {
        label_names[i]: {
            "precision": round(float(precision[i]), 4),
            "recall": round(float(recall[i]), 4),
            "f1": round(float(f1[i]), 4),
            "support": int(support[i]),
        }
        for i in range(len(labels))
    }

    ll: float | None = None
    if y_proba is not None:
        proba_clipped = np.clip(y_proba, 1e-15, 1.0)
        proba_clipped = proba_clipped / proba_clipped.sum(axis=1, keepdims=True)
        ll = round(float(log_loss(y_true, proba_clipped, labels=list(labels))), 4)

    cm = confusion_matrix(y_true, y_pred, labels=list(labels)).tolist()
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "balanced_accuracy": round(float(balanced_accuracy_score(y_true, y_pred)), 4),
        "macro_precision": round(float(precision_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "macro_recall": round(float(recall_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "multiclass_log_loss": ll,
        "per_class": per_class,
        "confusion_matrix": {"labels": list(label_names), "matrix": cm},
    }


def compute_binary_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_proba_pos: np.ndarray | None = None,
) -> dict[str, Any]:
    cm = confusion_matrix(y_true, y_pred, labels=list(BINARY_LABELS)).tolist()
    roc_auc: float | None = None
    pr_auc: float | None = None
    if y_proba_pos is not None and len(np.unique(y_true)) == 2:
        roc_auc = round(float(roc_auc_score(y_true, y_proba_pos)), 4)
        pr_auc = round(float(average_precision_score(y_true, y_proba_pos)), 4)

    at_risk_recall = round(float(recall_score(y_true, y_pred, pos_label=1, zero_division=0)), 4)
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, pos_label=1, zero_division=0)), 4),
        "recall": at_risk_recall,
        "at_risk_recall": at_risk_recall,
        "f1": round(float(f1_score(y_true, y_pred, pos_label=1, zero_division=0)), 4),
        "balanced_accuracy": round(float(balanced_accuracy_score(y_true, y_pred)), 4),
        "roc_auc": roc_auc,
        "pr_auc": pr_auc,
        "confusion_matrix": {"labels": ["not_at_risk_0", "at_risk_1"], "matrix": cm},
    }

