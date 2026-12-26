"""Evaluation metrics for binary risk and 4-class academic outcome prediction."""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_recall_fscore_support,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.preprocessing import label_binarize

from config import BINARY_LABELS, BINARY_LABEL_NAMES, MULTICLASS_LABELS


def compute_binary_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_proba_pos: np.ndarray | None = None,
) -> dict[str, Any]:
    """Compute comprehensive binary metrics including ROC-AUC, PR-AUC, macro/weighted F1, and report."""
    cm = confusion_matrix(y_true, y_pred, labels=list(BINARY_LABELS)).tolist()
    roc_auc: float | None = None
    pr_auc: float | None = None
    ll: float | None = None
    if y_proba_pos is not None and len(np.unique(y_true)) == 2:
        roc_auc = round(float(roc_auc_score(y_true, y_proba_pos)), 4)
        pr_auc = round(float(average_precision_score(y_true, y_proba_pos)), 4)
        p_clip = np.clip(y_proba_pos, 1e-15, 1.0 - 1e-15)
        ll = round(float(log_loss(y_true, p_clip, labels=list(BINARY_LABELS))), 4)

    report_dict = classification_report(
        y_true,
        y_pred,
        labels=list(BINARY_LABELS),
        target_names=list(BINARY_LABEL_NAMES),
        output_dict=True,
        zero_division=0,
    )
    report_text = classification_report(
        y_true,
        y_pred,
        labels=list(BINARY_LABELS),
        target_names=list(BINARY_LABEL_NAMES),
        digits=4,
        zero_division=0,
    )

    at_risk_recall = round(float(recall_score(y_true, y_pred, pos_label=1, zero_division=0)), 4)
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "balanced_accuracy": round(float(balanced_accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, pos_label=1, zero_division=0)), 4),
        "recall": at_risk_recall,
        "at_risk_recall": at_risk_recall,
        "f1": round(float(f1_score(y_true, y_pred, pos_label=1, zero_division=0)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "weighted_f1": round(float(f1_score(y_true, y_pred, average="weighted", zero_division=0)), 4),
        "roc_auc": roc_auc,
        "pr_auc": pr_auc,
        "log_loss": ll,
        "confusion_matrix": {"labels": list(BINARY_LABEL_NAMES), "matrix": cm},
        "classification_report_dict": report_dict,
        "classification_report_text": report_text,
    }


def compute_multiclass_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_proba: np.ndarray | None = None,
    labels: tuple[int, ...] = (0, 1, 2, 3),
    label_names: tuple[str, ...] = MULTICLASS_LABELS,
) -> dict[str, Any]:
    """Compute comprehensive 4-class metrics including macro/weighted F1, OVR ROC-AUC/PR-AUC, and report."""
    precision, recall, f1, support = precision_recall_fscore_support(
        y_true, y_pred, labels=list(labels), zero_division=0
    )
    per_class: dict[str, dict[str, Any]] = {
        label_names[i]: {
            "precision": round(float(precision[i]), 4),
            "recall": round(float(recall[i]), 4),
            "f1": round(float(f1[i]), 4),
            "support": int(support[i]),
        }
        for i in range(len(labels))
    }

    ll: float | None = None
    roc_auc_macro_ovr: float | None = None
    pr_auc_macro_ovr: float | None = None
    if y_proba is not None:
        proba_clipped = np.clip(y_proba, 1e-15, 1.0)
        proba_clipped = proba_clipped / proba_clipped.sum(axis=1, keepdims=True)
        ll = round(float(log_loss(y_true, proba_clipped, labels=list(labels))), 4)

        y_bin = label_binarize(y_true, classes=list(labels))
        per_class_roc: list[float] = []
        per_class_pr: list[float] = []
        for i in range(len(labels)):
            if len(np.unique(y_bin[:, i])) == 2:
                roc_i = float(roc_auc_score(y_bin[:, i], proba_clipped[:, i]))
                pr_i = float(average_precision_score(y_bin[:, i], proba_clipped[:, i]))
                per_class[label_names[i]]["roc_auc_ovr"] = round(roc_i, 4)
                per_class[label_names[i]]["pr_auc_ovr"] = round(pr_i, 4)
                per_class_roc.append(roc_i)
                per_class_pr.append(pr_i)
        if per_class_roc:
            roc_auc_macro_ovr = round(float(np.mean(per_class_roc)), 4)
        if per_class_pr:
            pr_auc_macro_ovr = round(float(np.mean(per_class_pr)), 4)

    cm = confusion_matrix(y_true, y_pred, labels=list(labels)).tolist()
    report_dict = classification_report(
        y_true,
        y_pred,
        labels=list(labels),
        target_names=list(label_names),
        output_dict=True,
        zero_division=0,
    )
    report_text = classification_report(
        y_true,
        y_pred,
        labels=list(labels),
        target_names=list(label_names),
        digits=4,
        zero_division=0,
    )

    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "balanced_accuracy": round(float(balanced_accuracy_score(y_true, y_pred)), 4),
        "macro_precision": round(
            float(precision_score(y_true, y_pred, average="macro", zero_division=0)), 4
        ),
        "macro_recall": round(float(recall_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "weighted_f1": round(float(f1_score(y_true, y_pred, average="weighted", zero_division=0)), 4),
        "roc_auc_macro_ovr": roc_auc_macro_ovr,
        "pr_auc_macro_ovr": pr_auc_macro_ovr,
        "multiclass_log_loss": ll,
        "per_class": per_class,
        "confusion_matrix": {"labels": list(label_names), "matrix": cm},
        "classification_report_dict": report_dict,
        "classification_report_text": report_text,
    }

