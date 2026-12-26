"""Print held-out test-set evaluation metrics for the saved OULAD ML models.

Usage (from inside OULAD-Student-Performance-ML/):
    python evaluate_models.py                 # Evaluate Day 120 (both tasks)
    python evaluate_models.py --cutoff all    # Evaluate Days 28, 60, 90, 120
    python evaluate_models.py --task binary   # Binary XGBoost only
    python evaluate_models.py --task multiclass  # Multiclass Balanced RF only
    python evaluate_models.py --save          # Also save JSON/CSV/TXT/PNG outputs
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import joblib

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config import (
    CUTOFF_DAYS,
    DEFAULT_COHORT,
    DEFAULT_CUTOFF_DAY,
    MULTICLASS_LABELS,
    MULTICLASS_LABEL_TO_INT,
    PROCESSED_DATA_DIR,
    SAVED_MODELS_DIR,
    STUDENT_REGISTRATION_PATH,
    CohortMode,
    get_binary_model_path,
    get_multiclass_model_path,
)
from evaluation import (
    compute_binary_metrics,
    compute_multiclass_metrics,
    evaluate_binary_model,
    evaluate_multiclass_model,
)
from preprocessing import (
    filter_cohort,
    load_cutoff_dataset,
    load_registration_eligibility,
    select_verified_features,
    verify_no_student_overlap,
)


def _print_divider(title: str) -> None:
    print()
    print("=" * 72)
    print(f"  {title}")
    print("=" * 72)


def _print_binary_report(cutoff_day: int, cohort: str, overlap: dict[str, Any], metrics: dict[str, Any]) -> None:
    _print_divider(f"BINARY MODEL — XGBoost | Day {cutoff_day} | Cohort: {cohort}")
    print(
        f"Test set: {overlap['test_rows']} rows ({overlap['test_unique_students']} unique students) | "
        f"Train/Test student overlap: {overlap['overlap_students']}"
    )
    print("-" * 72)
    print(f"  Accuracy          : {metrics['accuracy']:.4f}")
    print(f"  Balanced Accuracy : {metrics['balanced_accuracy']:.4f}")
    print(f"  Precision (AtRisk): {metrics['precision']:.4f}")
    print(f"  Recall (AtRisk)   : {metrics['recall']:.4f}")
    print(f"  F1 (AtRisk)       : {metrics['f1']:.4f}")
    print(f"  Macro F1          : {metrics['macro_f1']:.4f}")
    print(f"  Weighted F1       : {metrics['weighted_f1']:.4f}")
    print(f"  ROC-AUC           : {metrics['roc_auc']:.4f}" if metrics["roc_auc"] is not None else "  ROC-AUC           : N/A")
    print(f"  PR-AUC            : {metrics['pr_auc']:.4f}" if metrics["pr_auc"] is not None else "  PR-AUC            : N/A")
    print(f"  Log Loss          : {metrics['log_loss']:.4f}" if metrics["log_loss"] is not None else "  Log Loss          : N/A")
    cm = metrics["confusion_matrix"]["matrix"]
    print("\nConfusion Matrix (rows=True, cols=Pred):")
    print(f"                  Pred 0 (Not Risk)   Pred 1 (At Risk)")
    print(f"  True 0 (Not Risk)   {cm[0][0]:>8d}          {cm[0][1]:>8d}")
    print(f"  True 1 (At Risk)    {cm[1][0]:>8d}          {cm[1][1]:>8d}")
    print("\nClassification Report:")
    print(metrics["classification_report_text"])


def _print_multiclass_report(
    cutoff_day: int, cohort: str, overlap: dict[str, Any], metrics: dict[str, Any]
) -> None:
    _print_divider(f"MULTICLASS MODEL — Balanced Random Forest | Day {cutoff_day} | Cohort: {cohort}")
    print(
        f"Test set: {overlap['test_rows']} rows ({overlap['test_unique_students']} unique students) | "
        f"Train/Test student overlap: {overlap['overlap_students']}"
    )
    print("-" * 72)
    print(f"  Accuracy          : {metrics['accuracy']:.4f}")
    print(f"  Balanced Accuracy : {metrics['balanced_accuracy']:.4f}")
    print(f"  Macro Precision   : {metrics['macro_precision']:.4f}")
    print(f"  Macro Recall      : {metrics['macro_recall']:.4f}")
    print(f"  Macro F1          : {metrics['macro_f1']:.4f}")
    print(f"  Weighted F1       : {metrics['weighted_f1']:.4f}")
    print(
        f"  ROC-AUC (OVR Mac) : {metrics['roc_auc_macro_ovr']:.4f}"
        if metrics["roc_auc_macro_ovr"] is not None
        else "  ROC-AUC (OVR Mac) : N/A"
    )
    print(
        f"  PR-AUC (OVR Mac)  : {metrics['pr_auc_macro_ovr']:.4f}"
        if metrics["pr_auc_macro_ovr"] is not None
        else "  PR-AUC (OVR Mac)  : N/A"
    )
    print(
        f"  Log Loss          : {metrics['multiclass_log_loss']:.4f}"
        if metrics["multiclass_log_loss"] is not None
        else "  Log Loss          : N/A"
    )
    cm = metrics["confusion_matrix"]["matrix"]
    print("\nConfusion Matrix (rows=True, cols=Pred):")
    header = "               " + "".join(f"{name:>12s}" for name in MULTICLASS_LABELS)
    print(header)
    for label, row in zip(MULTICLASS_LABELS, cm):
        print(f"  {label:<12s} " + "".join(f"{val:>12d}" for val in row))
    print("\nPer-Class OVR AUC:")
    for name in MULTICLASS_LABELS:
        info = metrics["per_class"][name]
        roc_v = f"{info['roc_auc_ovr']:.4f}" if "roc_auc_ovr" in info else "N/A"
        pr_v = f"{info['pr_auc_ovr']:.4f}" if "pr_auc_ovr" in info else "N/A"
        print(f"  {name:<12s}  ROC-AUC={roc_v}  PR-AUC={pr_v}  Support={info['support']}")
    print("\nClassification Report:")
    print(metrics["classification_report_text"])


def evaluate_and_print(cutoff_day: int, task: str, cohort: CohortMode, save: bool) -> None:
    raw_df = load_cutoff_dataset(PROCESSED_DATA_DIR, cutoff_day)
    reg_df = load_registration_eligibility(STUDENT_REGISTRATION_PATH)
    cohort_df, _ = filter_cohort(raw_df, reg_df, cutoff_day=cutoff_day, cohort=cohort)
    all_features, _, _ = select_verified_features(cohort_df)

    train_df = cohort_df[cohort_df["split_group_holdout"] == "train"].reset_index(drop=True)
    test_df = cohort_df[cohort_df["split_group_holdout"] == "test"].reset_index(drop=True)
    overlap = verify_no_student_overlap(train_df, test_df, f"day_{cutoff_day}_holdout")
    X_test = test_df[all_features]

    if task in {"binary", "both"}:
        model_path = get_binary_model_path(cutoff_day, SAVED_MODELS_DIR)
        pipe = joblib.load(model_path)
        y_true = test_df["target_binary_at_risk"].astype(int).to_numpy()
        y_proba = pipe.predict_proba(X_test)[:, 1]
        y_pred = pipe.predict(X_test).astype(int)
        metrics = compute_binary_metrics(y_true, y_pred, y_proba)
        _print_binary_report(cutoff_day, cohort, overlap, metrics)
        if save:
            evaluate_binary_model(cutoff_day=cutoff_day, cohort=cohort)

    if task in {"multiclass", "both"}:
        model_path = get_multiclass_model_path(cutoff_day, SAVED_MODELS_DIR)
        pipe = joblib.load(model_path)
        y_true = test_df["final_result"].map(MULTICLASS_LABEL_TO_INT).astype(int).to_numpy()
        y_proba = pipe.predict_proba(X_test)
        y_pred = pipe.predict(X_test).astype(int)
        metrics = compute_multiclass_metrics(y_true, y_pred, y_proba)
        _print_multiclass_report(cutoff_day, cohort, overlap, metrics)
        if save:
            evaluate_multiclass_model(cutoff_day=cutoff_day, cohort=cohort)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate saved OULAD models on the held-out test set and print metrics."
    )
    parser.add_argument(
        "--cutoff",
        choices=("28", "60", "90", "120", "all"),
        default=str(DEFAULT_CUTOFF_DAY),
        help="Cutoff day to evaluate (default: 120; use 'all' for all four cutoffs).",
    )
    parser.add_argument(
        "--task",
        choices=("binary", "multiclass", "both"),
        default="both",
        help="Which model task(s) to evaluate (default: both).",
    )
    parser.add_argument(
        "--cohort",
        choices=("active_at_cutoff", "all_enrollments"),
        default=DEFAULT_COHORT,
        help="Evaluation cohort rule (default: active_at_cutoff).",
    )
    parser.add_argument(
        "--save",
        action="store_true",
        help="Also save JSON/CSV/TXT metrics and PNG plots under outputs/.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    cutoffs = list(CUTOFF_DAYS) if args.cutoff == "all" else [int(args.cutoff)]
    for day in cutoffs:
        evaluate_and_print(cutoff_day=day, task=args.task, cohort=args.cohort, save=args.save)
    if args.save:
        print("\nSaved metrics, reports, confusion matrices, and plots under outputs/.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

