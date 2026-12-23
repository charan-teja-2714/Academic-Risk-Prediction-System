"""Baseline model factory (fixed, documented baseline configurations — no extensive tuning)."""

from __future__ import annotations

from typing import Any

from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from xgboost import XGBClassifier

from .config import ClickTransformMode, TaskMode
from .features import build_preprocessor


def get_model_hyperparameters(model_name: str, task: TaskMode, random_seed: int) -> dict[str, Any]:
    """Return documented baseline estimator specs (no hyperparameter tuning)."""
    if model_name == "dummy_stratified":
        return {"strategy": "stratified", "random_state": random_seed}
    if model_name == "logistic_regression":
        return {"max_iter": 1000, "tol": 1e-3, "C": 1.0, "class_weight": None, "random_state": random_seed}
    if model_name == "logistic_regression_balanced":
        return {"max_iter": 1000, "tol": 1e-3, "C": 1.0, "class_weight": "balanced", "random_state": random_seed}
    if model_name == "random_forest":
        return {
            "n_estimators": 200,
            "max_depth": 14,
            "min_samples_leaf": 3,
            "class_weight": None,
            "random_state": random_seed,
            "n_jobs": -1,
        }
    if model_name == "random_forest_balanced":
        return {
            "n_estimators": 200,
            "max_depth": 14,
            "min_samples_leaf": 3,
            "class_weight": "balanced_subsample",
            "random_state": random_seed,
            "n_jobs": -1,
        }
    if model_name == "hist_gradient_boosting":
        return {
            "max_iter": 150,
            "max_depth": 6,
            "learning_rate": 0.08,
            "min_samples_leaf": 20,
            "random_state": random_seed,
        }
    if model_name == "xgboost":
        base = {
            "n_estimators": 180,
            "max_depth": 4,
            "learning_rate": 0.08,
            "subsample": 0.85,
            "colsample_bytree": 0.85,
            "reg_lambda": 1.5,
            "tree_method": "hist",
            "random_state": random_seed,
            "n_jobs": 8,
        }
        if task == "multiclass":
            base.update({"objective": "multi:softprob", "num_class": 4, "eval_metric": "mlogloss"})
        else:
            base.update({"objective": "binary:logistic", "eval_metric": "logloss"})
        return base
    raise ValueError(f"Unsupported model name: {model_name}")


def build_model_pipeline(
    model_name: str,
    task: TaskMode,
    numeric_cols: list[str],
    categorical_cols: list[str],
    random_seed: int = 42,
    click_transform: ClickTransformMode = "none",
) -> Pipeline:
    """Wrap preprocessing + estimator into a single leakage-safe scikit-learn Pipeline."""
    scale_numeric = model_name in {"logistic_regression", "logistic_regression_balanced"}
    params = get_model_hyperparameters(model_name, task, random_seed)

    if model_name == "dummy_stratified":
        est = DummyClassifier(**params)
    elif model_name in {"logistic_regression", "logistic_regression_balanced"}:
        est = LogisticRegression(**params)
    elif model_name in {"random_forest", "random_forest_balanced"}:
        est = RandomForestClassifier(**params)
    elif model_name == "hist_gradient_boosting":
        est = HistGradientBoostingClassifier(**params)
    elif model_name == "xgboost":
        est = XGBClassifier(**params)
    else:
        raise ValueError(f"Unsupported model name: {model_name}")

    preprocessor = build_preprocessor(
        numeric_cols=numeric_cols,
        categorical_cols=categorical_cols,
        scale_numeric=scale_numeric,
        click_transform=click_transform,
    )
    return Pipeline(steps=[("preprocessor", preprocessor), ("model", est)])

