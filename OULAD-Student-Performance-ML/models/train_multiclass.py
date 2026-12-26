"""Multiclass outcome model training (Balanced Random Forest: 0=Distinction, 1=Pass, 2=Fail, 3=Withdrawn)."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import GroupKFold

from config import (
    DEFAULT_COHORT,
    DEFAULT_CUTOFF_DAY,
    MULTICLASS_LABEL_TO_INT,
    N_CV_FOLDS,
    PROCESSED_DATA_DIR,
    RANDOM_SEED,
    SAVED_MODELS_DIR,
    STUDENT_REGISTRATION_PATH,
    CohortMode,
    get_multiclass_model_path,
)
from preprocessing import (
    filter_cohort,
    load_cutoff_dataset,
    load_registration_eligibility,
    select_verified_features,
    verify_no_student_overlap,
)
from utils import get_runtime_versions, save_json, set_global_seed
from .model_config import DEFAULT_MULTICLASS_RF_PARAMS, build_multiclass_pipeline

logger = logging.getLogger(__name__)


def train_multiclass_model(
    cutoff_day: int = DEFAULT_CUTOFF_DAY,
    cohort: CohortMode = DEFAULT_COHORT,
    processed_dir: Path = PROCESSED_DATA_DIR,
    raw_registration_path: Path = STUDENT_REGISTRATION_PATH,
    output_dir: Path = SAVED_MODELS_DIR,
    n_cv_folds: int = N_CV_FOLDS,
    random_seed: int = RANDOM_SEED,
    hyperparams: dict[str, Any] | None = None,
    run_cv: bool = True,
    overwrite_existing: bool = False,
) -> dict[str, Any]:
    """Train 4-class Balanced Random Forest strictly on the student-grouped training split.

    Never touches the held-out test set during fitting or cross-validation.
    """
    set_global_seed(random_seed)
    output_dir.mkdir(parents=True, exist_ok=True)

    params = dict(DEFAULT_MULTICLASS_RF_PARAMS)
    params["random_state"] = random_seed
    if hyperparams:
        params.update(hyperparams)

    raw_df = load_cutoff_dataset(processed_dir, cutoff_day)
    reg_df = load_registration_eligibility(raw_registration_path)
    cohort_df, cohort_summary = filter_cohort(raw_df, reg_df, cutoff_day=cutoff_day, cohort=cohort)
    all_features, num_cols, cat_cols = select_verified_features(cohort_df)

    train_df = cohort_df[cohort_df["split_group_holdout"] == "train"].reset_index(drop=True)
    test_df = cohort_df[cohort_df["split_group_holdout"] == "test"].reset_index(drop=True)
    overlap_check = verify_no_student_overlap(train_df, test_df, f"multiclass_day_{cutoff_day}_holdout")

    X_train = train_df[all_features]
    y_train = train_df["final_result"].map(MULTICLASS_LABEL_TO_INT).astype(int).to_numpy()
    groups_train = train_df["id_student"].to_numpy()

    cv_summary: dict[str, Any] | None = None
    if run_cv:
        gkf = GroupKFold(n_splits=min(n_cv_folds, int(train_df["id_student"].nunique())))
        fold_macro_f1: list[float] = []
        fold_weighted_f1: list[float] = []
        fold_acc: list[float] = []
        for fold_idx, (tr_idx, va_idx) in enumerate(gkf.split(X_train, y_train, groups=groups_train)):
            pipe = build_multiclass_pipeline(num_cols, cat_cols, params=params)
            pipe.fit(X_train.iloc[tr_idx], y_train[tr_idx])
            preds = pipe.predict(X_train.iloc[va_idx])
            fold_macro_f1.append(float(f1_score(y_train[va_idx], preds, average="macro", zero_division=0)))
            fold_weighted_f1.append(
                float(f1_score(y_train[va_idx], preds, average="weighted", zero_division=0))
            )
            fold_acc.append(float(accuracy_score(y_train[va_idx], preds)))
            logger.info(
                "Multiclass Day %d CV fold %d/%d: Macro-F1=%.4f Weighted-F1=%.4f Acc=%.4f",
                cutoff_day,
                fold_idx + 1,
                gkf.get_n_splits(),
                fold_macro_f1[-1],
                fold_weighted_f1[-1],
                fold_acc[-1],
            )
        cv_summary = {
            "n_splits": gkf.get_n_splits(),
            "macro_f1_mean": round(float(np.mean(fold_macro_f1)), 4),
            "macro_f1_std": round(float(np.std(fold_macro_f1)), 4),
            "weighted_f1_mean": round(float(np.mean(fold_weighted_f1)), 4),
            "weighted_f1_std": round(float(np.std(fold_weighted_f1)), 4),
            "accuracy_mean": round(float(np.mean(fold_acc)), 4),
            "accuracy_std": round(float(np.std(fold_acc)), 4),
        }

    # Fit final pipeline on full student-grouped training partition only
    final_pipeline = build_multiclass_pipeline(num_cols, cat_cols, params=params)
    final_pipeline.fit(X_train, y_train)

    model_path = get_multiclass_model_path(cutoff_day, models_dir=output_dir)
    if not overwrite_existing and model_path.exists():
        model_path = output_dir / f"multiclass_day_{cutoff_day}_random_forest_balanced_retrained.joblib"
    joblib.dump(final_pipeline, model_path)
    logger.info("Saved multiclass Balanced Random Forest model to %s", model_path)

    metadata = {
        "task": "multiclass",
        "model_name": "random_forest_balanced",
        "label_encoding": MULTICLASS_LABEL_TO_INT,
        "cutoff_day": cutoff_day,
        "cohort": cohort,
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "model_path": str(model_path),
        "random_seed": random_seed,
        "hyperparameters": params,
        "feature_count": len(all_features),
        "numeric_features": num_cols,
        "categorical_features": cat_cols,
        "cohort_summary": cohort_summary,
        "overlap_check": overlap_check,
        "cv_summary": cv_summary,
        "package_versions": get_runtime_versions(),
    }
    meta_path = output_dir / f"multiclass_day_{cutoff_day}_random_forest_balanced_training_metadata.json"
    save_json(metadata, meta_path)
    return metadata

