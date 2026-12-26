"""Evaluate the saved 4-class Balanced Random Forest model strictly on the held-out test split."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from config import (
    CLASSIFICATION_REPORTS_DIR,
    CONFUSION_MATRICES_DIR,
    DEFAULT_COHORT,
    DEFAULT_CUTOFF_DAY,
    METRICS_DIR,
    MULTICLASS_LABELS,
    MULTICLASS_LABEL_TO_INT,
    PLOTS_DIR,
    PROCESSED_DATA_DIR,
    SAVED_MODELS_DIR,
    STUDENT_REGISTRATION_PATH,
    CohortMode,
    ensure_output_dirs,
    get_multiclass_model_path,
)
from preprocessing import (
    filter_cohort,
    load_cutoff_dataset,
    load_registration_eligibility,
    select_verified_features,
    verify_no_student_overlap,
)
from utils import save_json, save_text
from .metrics import compute_multiclass_metrics
from .visualizations import (
    extract_feature_importances,
    plot_confusion_matrix,
    plot_feature_importance,
    plot_multiclass_pr_curves,
)

logger = logging.getLogger(__name__)


def evaluate_multiclass_model(
    cutoff_day: int = DEFAULT_CUTOFF_DAY,
    cohort: CohortMode = DEFAULT_COHORT,
    processed_dir: Path = PROCESSED_DATA_DIR,
    raw_registration_path: Path = STUDENT_REGISTRATION_PATH,
    model_path: Path | None = None,
) -> dict[str, Any]:
    """Load saved 4-class Balanced RF pipeline and evaluate strictly on split_group_holdout == 'test'."""
    ensure_output_dirs()
    resolved_model_path = model_path or get_multiclass_model_path(cutoff_day, SAVED_MODELS_DIR)
    if not resolved_model_path.is_file():
        raise FileNotFoundError(
            f"Saved multiclass model not found: {resolved_model_path}. Run training first if needed."
        )

    pipeline = joblib.load(resolved_model_path)
    raw_df = load_cutoff_dataset(processed_dir, cutoff_day)
    reg_df = load_registration_eligibility(raw_registration_path)
    cohort_df, cohort_summary = filter_cohort(raw_df, reg_df, cutoff_day=cutoff_day, cohort=cohort)
    all_features, _, _ = select_verified_features(cohort_df)

    train_df = cohort_df[cohort_df["split_group_holdout"] == "train"].reset_index(drop=True)
    test_df = cohort_df[cohort_df["split_group_holdout"] == "test"].reset_index(drop=True)
    overlap_check = verify_no_student_overlap(train_df, test_df, f"multiclass_eval_day_{cutoff_day}")

    X_test = test_df[all_features]
    y_test = test_df["final_result"].map(MULTICLASS_LABEL_TO_INT).astype(int).to_numpy()
    y_proba = pipeline.predict_proba(X_test)
    y_pred = pipeline.predict(X_test).astype(int)

    metrics = compute_multiclass_metrics(y_test, y_pred, y_proba)
    prefix = f"multiclass_day_{cutoff_day}_{cohort}"

    summary_payload = {
        "task": "multiclass",
        "model_name": "random_forest_balanced",
        "label_encoding": MULTICLASS_LABEL_TO_INT,
        "model_path": str(resolved_model_path),
        "cutoff_day": cutoff_day,
        "cohort": cohort,
        "evaluated_at_utc": datetime.now(timezone.utc).isoformat(),
        "test_rows": int(len(test_df)),
        "overlap_check": overlap_check,
        "cohort_summary": cohort_summary,
        "metrics": {
            k: v
            for k, v in metrics.items()
            if k not in {"classification_report_dict", "classification_report_text"}
        },
    }
    save_json(summary_payload, METRICS_DIR / f"{prefix}_metrics.json")

    scalar_row = {
        "task": "multiclass",
        "model": "random_forest_balanced",
        "cutoff_day": cutoff_day,
        "cohort": cohort,
        "test_rows": int(len(test_df)),
        "accuracy": metrics["accuracy"],
        "balanced_accuracy": metrics["balanced_accuracy"],
        "macro_precision": metrics["macro_precision"],
        "macro_recall": metrics["macro_recall"],
        "macro_f1": metrics["macro_f1"],
        "weighted_f1": metrics["weighted_f1"],
        "roc_auc_macro_ovr": metrics["roc_auc_macro_ovr"],
        "pr_auc_macro_ovr": metrics["pr_auc_macro_ovr"],
        "multiclass_log_loss": metrics["multiclass_log_loss"],
    }
    pd.DataFrame([scalar_row]).to_csv(METRICS_DIR / f"{prefix}_metrics.csv", index=False)

    # Save confusion matrix CSV + PNG
    cm_labels = metrics["confusion_matrix"]["labels"]
    cm_df = pd.DataFrame(
        metrics["confusion_matrix"]["matrix"],
        index=[f"true_{lbl}" for lbl in cm_labels],
        columns=[f"pred_{lbl}" for lbl in cm_labels],
    )
    cm_df.to_csv(CONFUSION_MATRICES_DIR / f"{prefix}_confusion_matrix.csv")
    plot_confusion_matrix(
        metrics["confusion_matrix"]["matrix"],
        labels=list(MULTICLASS_LABELS),
        title=f"Multiclass Balanced RF Confusion Matrix — Day {cutoff_day} ({cohort})",
        output_path=PLOTS_DIR / f"{prefix}_confusion_matrix.png",
    )

    # Save classification report JSON + TXT
    save_json(
        metrics["classification_report_dict"],
        CLASSIFICATION_REPORTS_DIR / f"{prefix}_classification_report.json",
    )
    save_text(
        metrics["classification_report_text"],
        CLASSIFICATION_REPORTS_DIR / f"{prefix}_classification_report.txt",
    )

    # Save OVR PR curves
    plot_multiclass_pr_curves(
        y_test,
        y_proba,
        label_names=list(MULTICLASS_LABELS),
        title=f"Multiclass Balanced RF Precision-Recall Curves (OVR) — Day {cutoff_day}",
        output_path=PLOTS_DIR / f"{prefix}_pr_curves.png",
    )

    # Save feature importance CSV + PNG
    imp_df = extract_feature_importances(pipeline)
    if imp_df is not None:
        imp_df.to_csv(METRICS_DIR / f"{prefix}_feature_importance.csv", index=False)
        plot_feature_importance(
            imp_df,
            title=f"Multiclass Balanced RF Top-20 Feature Importances — Day {cutoff_day}",
            output_path=PLOTS_DIR / f"{prefix}_feature_importance.png",
            top_n=20,
        )

    logger.info(
        "Multiclass Day %d evaluation complete | Acc=%.4f Macro-F1=%.4f Weighted-F1=%.4f ROC-AUC-OVR=%.4f PR-AUC-OVR=%.4f",
        cutoff_day,
        metrics["accuracy"],
        metrics["macro_f1"],
        metrics["weighted_f1"],
        metrics["roc_auc_macro_ovr"] or 0.0,
        metrics["pr_auc_macro_ovr"] or 0.0,
    )
    return summary_payload

