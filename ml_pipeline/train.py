"""Standalone ML training, model comparison, evaluation, and artifact versioning CLI.

Examples:
    # Train default demo model on clearly-labeled synthetic college dataset
    python -m ml_pipeline.train --version v1.0.0 --dataset-type synthetic_demo --n-samples 2500

    # Retrain on real anonymized institutional college records (Excel or CSV)
    python -m ml_pipeline.train --version v1.1.0 --dataset-type custom \\
        --data path/to/institutional_records.xlsx \\
        --dataset-label "Department CS Historical Cohorts 2022-2025" \\
        --academic-level college

    # Evaluate on real UCI Student Performance dataset (tagged secondary_school)
    python -m ml_pipeline.train --version v1.0.0-uci --dataset-type uci \\
        --data path/to/student-mat.csv --no-set-active
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import shap
import sklearn
import xgboost
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_recall_fscore_support,
    r2_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import KFold, StratifiedKFold, cross_validate, train_test_split
from xgboost import XGBClassifier, XGBRegressor

from ml_pipeline.dataset_generator import generate_synthetic_college_dataset
from ml_pipeline.preprocessing import build_pipeline
from ml_pipeline.registry import DEFAULT_ARTIFACTS_DIR, save_versioned_artifacts
from ml_pipeline.schema import (
    DEFAULT_SCHEMA_PATH,
    INT_TO_RISK_LABEL,
    RISK_LABEL_TO_INT,
    RISK_LABELS,
    derive_risk_category,
    get_feature_display_map,
    get_feature_names,
    load_schema,
)
from ml_pipeline.uci_adapter import load_uci_student_performance


def _load_custom_dataset(
    data_path: Path,
    feature_names: list[str],
    target_column: str,
    dataset_label: str,
    academic_level: str,
    high_risk_lt: float,
    moderate_risk_lt: float,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    if not data_path.exists():
        raise FileNotFoundError(f"Custom dataset not found: {data_path}")
    if data_path.suffix.lower() in {".xlsx", ".xls"}:
        df = pd.read_excel(data_path)
    elif data_path.suffix.lower() == ".csv":
        df = pd.read_csv(data_path)
    else:
        raise ValueError(f"Unsupported dataset file type: {data_path.suffix}")

    if target_column not in df.columns:
        raise ValueError(f"Target column '{target_column}' not found in {data_path}")

    for col in feature_names:
        if col not in df.columns:
            df[col] = np.nan

    df = df.dropna(subset=[target_column]).copy()
    df[target_column] = pd.to_numeric(df[target_column], errors="coerce")
    df = df.dropna(subset=[target_column]).copy()

    df["risk_category"] = [
        derive_risk_category(float(score), high_risk_lt=high_risk_lt, moderate_risk_lt=moderate_risk_lt)
        for score in df[target_column]
    ]

    metadata = {
        "dataset_id": data_path.stem,
        "dataset_label": dataset_label or data_path.name,
        "source": data_path.name,
        "academic_level": academic_level,
        "is_demo": False,
        "disclaimer": (
            f"Trained on user-supplied dataset '{dataset_label or data_path.name}' "
            f"(academic_level={academic_level}). Verify cohort representativeness before deployment."
        ),
        "n_samples": int(len(df)),
        "class_distribution": {
            str(k): int(v) for k, v in df["risk_category"].value_counts().sort_index().items()
        },
        "target_score_summary": {
            "mean": round(float(df[target_column].mean()), 2),
            "std": round(float(df[target_column].std()), 2),
            "min": round(float(df[target_column].min()), 2),
            "max": round(float(df[target_column].max()), 2),
        },
    }
    return df, metadata


def _build_classifiers(random_state: int) -> dict[str, tuple[Any, bool]]:
    """Return {name: (estimator, scale_features)} for classification comparison."""
    return {
        "Logistic Regression": (
            LogisticRegression(max_iter=1500, class_weight="balanced", random_state=random_state),
            True,
        ),
        "Random Forest": (
            RandomForestClassifier(
                n_estimators=250,
                max_depth=10,
                min_samples_leaf=3,
                class_weight="balanced_subsample",
                random_state=random_state,
                n_jobs=-1,
            ),
            False,
        ),
        "XGBoost": (
            XGBClassifier(
                n_estimators=220,
                max_depth=4,
                learning_rate=0.06,
                subsample=0.85,
                colsample_bytree=0.85,
                reg_lambda=1.5,
                objective="multi:softprob",
                num_class=3,
                eval_metric="mlogloss",
                random_state=random_state,
                n_jobs=1,
            ),
            False,
        ),
    }


def _build_regressors(random_state: int) -> dict[str, tuple[Any, bool]]:
    """Return {name: (estimator, scale_features)} for regression comparison."""
    return {
        "Linear (Ridge) Baseline": (
            Ridge(alpha=1.0, random_state=random_state),
            True,
        ),
        "Random Forest": (
            RandomForestRegressor(
                n_estimators=250,
                max_depth=12,
                min_samples_leaf=3,
                random_state=random_state,
                n_jobs=-1,
            ),
            False,
        ),
        "XGBoost": (
            XGBRegressor(
                n_estimators=240,
                max_depth=4,
                learning_rate=0.06,
                subsample=0.85,
                colsample_bytree=0.85,
                reg_lambda=1.5,
                objective="reg:squarederror",
                random_state=random_state,
                n_jobs=1,
            ),
            False,
        ),
    }


def _evaluate_classifiers(
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    X_test: pd.DataFrame,
    y_test: np.ndarray,
    random_state: int,
) -> tuple[str, Any, dict[str, Any]]:
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=random_state)
    results: dict[str, Any] = {}
    fitted_pipelines: dict[str, Any] = {}

    for name, (estimator, scale_features) in _build_classifiers(random_state).items():
        pipeline = build_pipeline(estimator, scale_features=scale_features)
        cv_scores = cross_validate(
            pipeline,
            X_train,
            y_train,
            cv=cv,
            scoring={
                "f1_macro": "f1_macro",
                "recall_macro": "recall_macro",
                "roc_auc_ovr": "roc_auc_ovr",
                "accuracy": "accuracy",
            },
            n_jobs=1,
        )

        # Fit strictly on X_train, evaluate once on held-out X_test
        pipeline.fit(X_train, y_train)
        y_pred = pipeline.predict(X_test)
        y_proba = pipeline.predict_proba(X_test)

        precision, recall, f1, support = precision_recall_fscore_support(
            y_test, y_pred, labels=[0, 1, 2], zero_division=0
        )
        per_class = {
            INT_TO_RISK_LABEL[idx]: {
                "precision": round(float(precision[idx]), 4),
                "recall": round(float(recall[idx]), 4),
                "f1": round(float(f1[idx]), 4),
                "support": int(support[idx]),
            }
            for idx in range(3)
        }

        roc_auc_macro = float(roc_auc_score(y_test, y_proba, multi_class="ovr", average="macro"))
        roc_auc_weighted = float(roc_auc_score(y_test, y_proba, multi_class="ovr", average="weighted"))
        cm = confusion_matrix(y_test, y_pred, labels=[0, 1, 2]).tolist()

        results[name] = {
            "scaled_features": scale_features,
            "cv": {
                "f1_macro_mean": round(float(np.mean(cv_scores["test_f1_macro"])), 4),
                "f1_macro_std": round(float(np.std(cv_scores["test_f1_macro"])), 4),
                "recall_macro_mean": round(float(np.mean(cv_scores["test_recall_macro"])), 4),
                "recall_macro_std": round(float(np.std(cv_scores["test_recall_macro"])), 4),
                "roc_auc_ovr_mean": round(float(np.mean(cv_scores["test_roc_auc_ovr"])), 4),
                "roc_auc_ovr_std": round(float(np.std(cv_scores["test_roc_auc_ovr"])), 4),
                "accuracy_mean": round(float(np.mean(cv_scores["test_accuracy"])), 4),
            },
            "test": {
                "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
                "f1_macro": round(float(f1_score(y_test, y_pred, average="macro", zero_division=0)), 4),
                "f1_weighted": round(float(f1_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
                "recall_macro": round(float(recall_score(y_test, y_pred, average="macro", zero_division=0)), 4),
                "high_risk_recall": per_class["High"]["recall"],
                "roc_auc_ovr_macro": round(roc_auc_macro, 4),
                "roc_auc_ovr_weighted": round(roc_auc_weighted, 4),
                "per_class": per_class,
                "confusion_matrix": {
                    "labels": RISK_LABELS,
                    "matrix": cm,
                },
            },
        }
        fitted_pipelines[name] = pipeline

    # Select winning classifier purely from cross-validation metrics (never test set!)
    # Primary: CV Macro F1; tiebreaker: CV Macro ROC-AUC.
    best_name = max(
        results.keys(),
        key=lambda n: (results[n]["cv"]["f1_macro_mean"], results[n]["cv"]["roc_auc_ovr_mean"]),
    )
    return best_name, fitted_pipelines[best_name], results


def _evaluate_regressors(
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    X_test: pd.DataFrame,
    y_test: np.ndarray,
    random_state: int,
) -> tuple[str, Any, dict[str, Any]]:
    cv = KFold(n_splits=5, shuffle=True, random_state=random_state)
    results: dict[str, Any] = {}
    fitted_pipelines: dict[str, Any] = {}

    for name, (estimator, scale_features) in _build_regressors(random_state).items():
        pipeline = build_pipeline(estimator, scale_features=scale_features)
        cv_scores = cross_validate(
            pipeline,
            X_train,
            y_train,
            cv=cv,
            scoring={
                "neg_mae": "neg_mean_absolute_error",
                "neg_rmse": "neg_root_mean_squared_error",
                "r2": "r2",
            },
            n_jobs=1,
        )

        pipeline.fit(X_train, y_train)
        y_pred = np.clip(pipeline.predict(X_test), 0.0, 100.0)

        mae = float(mean_absolute_error(y_test, y_pred))
        rmse = float(np.sqrt(mean_squared_error(y_test, y_pred)))
        r2 = float(r2_score(y_test, y_pred))

        results[name] = {
            "scaled_features": scale_features,
            "cv": {
                "mae_mean": round(float(-np.mean(cv_scores["test_neg_mae"])), 4),
                "mae_std": round(float(np.std(cv_scores["test_neg_mae"])), 4),
                "rmse_mean": round(float(-np.mean(cv_scores["test_neg_rmse"])), 4),
                "rmse_std": round(float(np.std(cv_scores["test_neg_rmse"])), 4),
                "r2_mean": round(float(np.mean(cv_scores["test_r2"])), 4),
                "r2_std": round(float(np.std(cv_scores["test_r2"])), 4),
            },
            "test": {
                "mae": round(mae, 4),
                "rmse": round(rmse, 4),
                "r2": round(r2, 4),
            },
        }
        fitted_pipelines[name] = pipeline

    # Select winning regressor strictly from CV RMSE (lower is better)
    best_name = min(results.keys(), key=lambda n: results[n]["cv"]["rmse_mean"])
    return best_name, fitted_pipelines[best_name], results


def _compute_feature_importance_summary(
    classifier_pipeline: Any,
    regressor_pipeline: Any,
    feature_names: list[str],
    display_map: dict[str, str],
) -> dict[str, list[dict[str, Any]]]:
    def extract(pipeline: Any) -> list[dict[str, Any]]:
        est = pipeline.named_steps["model"]
        if hasattr(est, "feature_importances_"):
            raw = np.asarray(est.feature_importances_, dtype=float)
        elif hasattr(est, "coef_"):
            coef = np.asarray(est.coef_, dtype=float)
            raw = np.mean(np.abs(coef), axis=0) if coef.ndim > 1 else np.abs(coef)
        else:
            return []
        total = float(np.sum(raw)) or 1.0
        items = [
            {
                "feature": fname,
                "display_name": display_map.get(fname, fname),
                "importance": round(float(val / total), 4),
            }
            for fname, val in zip(feature_names, raw)
        ]
        return sorted(items, key=lambda x: x["importance"], reverse=True)

    return {
        "classifier": extract(classifier_pipeline),
        "regressor": extract(regressor_pipeline),
    }


def train_and_version(
    version: str = "v1.0.0",
    dataset_type: str = "synthetic_demo",
    data_path: Path | None = None,
    schema_path: Path = DEFAULT_SCHEMA_PATH,
    artifacts_dir: Path = DEFAULT_ARTIFACTS_DIR,
    n_samples: int = 2500,
    test_size: float = 0.2,
    random_state: int = 42,
    high_risk_lt: float = 50.0,
    moderate_risk_lt: float = 65.0,
    dataset_label: str = "",
    academic_level: str = "college",
    set_active: bool = True,
) -> Path:
    """Execute leak-free train/test split, CV comparison, training, and artifact saving."""
    schema = load_schema(schema_path)
    feature_names = get_feature_names(schema)
    display_map = get_feature_display_map(schema)
    target_column = schema.get("target_column", "final_exam_score")

    if dataset_type == "synthetic_demo":
        df, dataset_meta = generate_synthetic_college_dataset(
            n_samples=n_samples,
            seed=random_state,
            include_missing=True,
            high_risk_lt=high_risk_lt,
            moderate_risk_lt=moderate_risk_lt,
        )
    elif dataset_type == "uci":
        if not data_path:
            raise ValueError("--data path is required when --dataset-type uci")
        df, dataset_meta = load_uci_student_performance(
            data_path, high_risk_lt=high_risk_lt, moderate_risk_lt=moderate_risk_lt
        )
    elif dataset_type == "custom":
        if not data_path:
            raise ValueError("--data path is required when --dataset-type custom")
        df, dataset_meta = _load_custom_dataset(
            data_path,
            feature_names=feature_names,
            target_column=target_column,
            dataset_label=dataset_label,
            academic_level=academic_level,
            high_risk_lt=high_risk_lt,
            moderate_risk_lt=moderate_risk_lt,
        )
    else:
        raise ValueError(f"Unsupported dataset_type: {dataset_type}")

    # Strictly exclude target column and derived labels from feature matrix X
    X = df[feature_names].copy()
    y_score = df[target_column].astype(float).to_numpy()
    y_risk = df["risk_category"].map(RISK_LABEL_TO_INT).to_numpy()

    # Single stratified split shared across both tasks BEFORE any imputation or scaling
    X_train, X_test, y_score_train, y_score_test, y_risk_train, y_risk_test = train_test_split(
        X,
        y_score,
        y_risk,
        test_size=test_size,
        random_state=random_state,
        stratify=y_risk,
    )

    best_clf_name, best_clf_pipeline, clf_comparison = _evaluate_classifiers(
        X_train, y_risk_train, X_test, y_risk_test, random_state=random_state
    )
    best_reg_name, best_reg_pipeline, reg_comparison = _evaluate_regressors(
        X_train, y_score_train, X_test, y_score_test, random_state=random_state
    )

    # Save representative training-only background sample for SHAP LinearExplainer
    bg_size = min(120, len(X_train))
    background_df = X_train.sample(n=bg_size, random_state=random_state).reset_index(drop=True)

    # Record fitted training medians for transparent UI disclosure
    clf_imputer = best_clf_pipeline.named_steps["imputer"]
    training_medians = {
        fname: round(float(val), 3) if np.isfinite(val) else None
        for fname, val in zip(feature_names, clf_imputer.statistics_)
    }

    feature_ranges = {
        col["name"]: {
            "display_name": col.get("display_name", col["name"]),
            "model_min": col.get("model_min"),
            "model_max": col.get("model_max"),
            "unit": col.get("unit", ""),
        }
        for col in schema["columns"]
        if col.get("role") == "feature"
    }

    feature_importance = _compute_feature_importance_summary(
        best_clf_pipeline, best_reg_pipeline, feature_names, display_map
    )

    metadata = {
        "model_version": version,
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "schema_version": schema.get("schema_version", "1.0.0"),
        "feature_names": feature_names,
        "feature_display_map": display_map,
        "feature_ranges": feature_ranges,
        "target_column": target_column,
        "risk_labels": RISK_LABELS,
        "risk_label_to_int": RISK_LABEL_TO_INT,
        "risk_labeling_thresholds": {
            "high_risk_lt": high_risk_lt,
            "moderate_risk_lt": moderate_risk_lt,
            "note": (
                "Thresholds used ONLY to create training labels from historical final_exam_score. "
                "Runtime risk predictions come directly from the trained classifier."
            ),
        },
        "dataset": dataset_meta,
        "split": {
            "strategy": "Stratified train_test_split before preprocessing (5-fold CV inside train set)",
            "test_size": test_size,
            "random_state": random_state,
            "n_train": int(len(X_train)),
            "n_test": int(len(X_test)),
            "train_class_distribution": {
                INT_TO_RISK_LABEL[int(k)]: int(v)
                for k, v in zip(*np.unique(y_risk_train, return_counts=True))
            },
            "test_class_distribution": {
                INT_TO_RISK_LABEL[int(k)]: int(v)
                for k, v in zip(*np.unique(y_risk_test, return_counts=True))
            },
        },
        "selection_criteria": {
            "classifier": "Highest 5-fold CV Macro F1 (tiebreaker: CV Macro ROC-AUC OvR). Held-out test set untouched during selection.",
            "regressor": "Lowest 5-fold CV RMSE. Held-out test set untouched during selection.",
        },
        "selected_models": {
            "classifier": {
                "algorithm": best_clf_name,
                "estimator_class": type(best_clf_pipeline.named_steps["model"]).__name__,
                "metrics": clf_comparison[best_clf_name],
                "shap_explainer": (
                    "LinearExplainer"
                    if isinstance(best_clf_pipeline.named_steps["model"], LogisticRegression)
                    else "TreeExplainer"
                ),
                "shap_output_unit": (
                    "probability"
                    if type(best_clf_pipeline.named_steps["model"]).__name__ == "RandomForestClassifier"
                    else "log-odds"
                ),
            },
            "regressor": {
                "algorithm": best_reg_name,
                "estimator_class": type(best_reg_pipeline.named_steps["model"]).__name__,
                "metrics": reg_comparison[best_reg_name],
                "shap_explainer": (
                    "LinearExplainer"
                    if isinstance(best_reg_pipeline.named_steps["model"], Ridge)
                    else "TreeExplainer"
                ),
                "shap_output_unit": "score points",
            },
        },
        "training_medians": training_medians,
        "feature_importance": feature_importance,
        "library_versions": {
            "scikit_learn": sklearn.__version__,
            "xgboost": xgboost.__version__,
            "shap": shap.__version__,
            "pandas": pd.__version__,
            "numpy": np.__version__,
        },
    }

    model_comparison = {
        "model_version": version,
        "dataset_id": dataset_meta["dataset_id"],
        "is_demo": dataset_meta["is_demo"],
        "selected_classifier": best_clf_name,
        "selected_regressor": best_reg_name,
        "classifiers": clf_comparison,
        "regressors": reg_comparison,
    }

    shap_background = {
        "feature_names": feature_names,
        "background_df": background_df,
    }

    version_dir = save_versioned_artifacts(
        artifacts_dir=artifacts_dir,
        version=version,
        classifier_pipeline=best_clf_pipeline,
        regressor_pipeline=best_reg_pipeline,
        shap_background=shap_background,
        metadata=metadata,
        model_comparison=model_comparison,
        set_active=set_active,
    )

    print(f"\n=== Saved ML Artifact Version: {version} -> {version_dir} ===")
    print(f"Dataset: {dataset_meta['dataset_label']} (is_demo={dataset_meta['is_demo']}, n={dataset_meta['n_samples']})")
    print(f"Split: train={len(X_train)}, test={len(X_test)} (stratified, leak-free)")
    print("\n--- Classification Comparison (Low / Moderate / High) ---")
    for name, m in clf_comparison.items():
        marker = " [SELECTED]" if name == best_clf_name else ""
        print(
            f"  {name}{marker}: CV F1={m['cv']['f1_macro_mean']:.4f} | "
            f"Test F1(macro)={m['test']['f1_macro']:.4f} | "
            f"Test ROC-AUC={m['test']['roc_auc_ovr_macro']:.4f} | "
            f"Test High-Risk Recall={m['test']['high_risk_recall']:.4f}"
        )
    print("\n--- Regression Comparison (Final Exam Score 0-100) ---")
    for name, m in reg_comparison.items():
        marker = " [SELECTED]" if name == best_reg_name else ""
        print(
            f"  {name}{marker}: CV RMSE={m['cv']['rmse_mean']:.4f} | "
            f"Test MAE={m['test']['mae']:.4f} | "
            f"Test RMSE={m['test']['rmse']:.4f} | "
            f"Test R2={m['test']['r2']:.4f}"
        )
    return version_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="Train and version academic risk prediction models.")
    parser.add_argument("--version", default="v1.0.0", help="Artifact version tag (e.g., v1.0.0).")
    parser.add_argument(
        "--dataset-type",
        choices=["synthetic_demo", "custom", "uci"],
        default="synthetic_demo",
        help="Training data source type.",
    )
    parser.add_argument("--data", type=Path, default=None, help="Path to CSV/XLSX for custom or UCI dataset.")
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA_PATH, help="Path to academic schema JSON.")
    parser.add_argument("--artifacts-dir", type=Path, default=DEFAULT_ARTIFACTS_DIR, help="Output artifact directory.")
    parser.add_argument("--n-samples", type=int, default=2500, help="Sample size for synthetic_demo.")
    parser.add_argument("--test-size", type=float, default=0.2, help="Held-out test split fraction.")
    parser.add_argument("--random-state", type=int, default=42, help="Random seed.")
    parser.add_argument("--high-risk-lt", type=float, default=50.0, help="Training label threshold for High Risk.")
    parser.add_argument("--moderate-risk-lt", type=float, default=65.0, help="Training label threshold for Moderate Risk.")
    parser.add_argument("--dataset-label", default="", help="Human-readable label for custom dataset.")
    parser.add_argument("--academic-level", default="college", help="Dataset level (e.g. college, secondary_school).")
    parser.add_argument("--no-set-active", action="store_true", help="Save artifact without updating active_version.json.")
    args = parser.parse_args()

    train_and_version(
        version=args.version,
        dataset_type=args.dataset_type,
        data_path=args.data,
        schema_path=args.schema,
        artifacts_dir=args.artifacts_dir,
        n_samples=args.n_samples,
        test_size=args.test_size,
        random_state=args.random_state,
        high_risk_lt=args.high_risk_lt,
        moderate_risk_lt=args.moderate_risk_lt,
        dataset_label=args.dataset_label,
        academic_level=args.academic_level,
        set_active=not args.no_set_active,
    )


if __name__ == "__main__":
    main()

"""Standalone ML training, model comparison, evaluation, and artifact versioning CLI.

Examples:
    # Train default demo model on clearly-labeled synthetic college dataset
    python -m ml_pipeline.train --version v1.0.0 --dataset-type synthetic_demo --n-samples 2500

    # Retrain on real anonymized institutional college records (Excel or CSV)
    python -m ml_pipeline.train --version v1.1.0 --dataset-type custom \\
        --data path/to/institutional_records.xlsx \\
        --dataset-label "Department CS Historical Cohorts 2022-2025" \\
        --academic-level college

    # Evaluate on real UCI Student Performance dataset (tagged secondary_school)
    python -m ml_pipeline.train --version v1.0.0-uci --dataset-type uci \\
        --data path/to/student-mat.csv --no-set-active
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import shap
import sklearn
import xgboost
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_recall_fscore_support,
    r2_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import KFold, StratifiedKFold, cross_validate, train_test_split
from xgboost import XGBClassifier, XGBRegressor

from ml_pipeline.dataset_generator import generate_synthetic_college_dataset
from ml_pipeline.preprocessing import build_pipeline
from ml_pipeline.registry import DEFAULT_ARTIFACTS_DIR, save_versioned_artifacts
from ml_pipeline.schema import (
    DEFAULT_SCHEMA_PATH,
    INT_TO_RISK_LABEL,
    RISK_LABEL_TO_INT,
    RISK_LABELS,
    derive_risk_category,
    get_feature_display_map,
    get_feature_names,
    load_schema,
)
from ml_pipeline.uci_adapter import load_uci_student_performance


def _load_custom_dataset(
    data_path: Path,
    feature_names: list[str],
    target_column: str,
    dataset_label: str,
    academic_level: str,
    high_risk_lt: float,
    moderate_risk_lt: float,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    if not data_path.exists():
        raise FileNotFoundError(f"Custom dataset not found: {data_path}")
    if data_path.suffix.lower() in {".xlsx", ".xls"}:
        df = pd.read_excel(data_path)
    elif data_path.suffix.lower() == ".csv":
        df = pd.read_csv(data_path)
    else:
        raise ValueError(f"Unsupported dataset file type: {data_path.suffix}")

    if target_column not in df.columns:
        raise ValueError(f"Target column '{target_column}' not found in {data_path}")

    for col in feature_names:
        if col not in df.columns:
            df[col] = np.nan

    df = df.dropna(subset=[target_column]).copy()
    df[target_column] = pd.to_numeric(df[target_column], errors="coerce")
    df = df.dropna(subset=[target_column]).copy()

    df["risk_category"] = [
        derive_risk_category(float(score), high_risk_lt=high_risk_lt, moderate_risk_lt=moderate_risk_lt)
        for score in df[target_column]
    ]

    metadata = {
        "dataset_id": data_path.stem,
        "dataset_label": dataset_label or data_path.name,
        "source": data_path.name,
        "academic_level": academic_level,
        "is_demo": False,
        "disclaimer": (
            f"Trained on user-supplied dataset '{dataset_label or data_path.name}' "
            f"(academic_level={academic_level}). Verify cohort representativeness before deployment."
        ),
        "n_samples": int(len(df)),
        "class_distribution": {
            str(k): int(v) for k, v in df["risk_category"].value_counts().sort_index().items()
        },
        "target_score_summary": {
            "mean": round(float(df[target_column].mean()), 2),
            "std": round(float(df[target_column].std()), 2),
            "min": round(float(df[target_column].min()), 2),
            "max": round(float(df[target_column].max()), 2),
        },
    }
    return df, metadata


def _build_classifiers(random_state: int) -> dict[str, tuple[Any, bool]]:
    """Return {name: (estimator, scale_features)} for classification comparison."""
    return {
        "Logistic Regression": (
            LogisticRegression(max_iter=1500, class_weight="balanced", random_state=random_state),
            True,
        ),
        "Random Forest": (
            RandomForestClassifier(
                n_estimators=250,
                max_depth=10,
                min_samples_leaf=3,
                class_weight="balanced_subsample",
                random_state=random_state,
                n_jobs=-1,
            ),
            False,
        ),
        "XGBoost": (
            XGBClassifier(
                n_estimators=220,
                max_depth=4,
                learning_rate=0.06,
                subsample=0.85,
                colsample_bytree=0.85,
                reg_lambda=1.5,
                objective="multi:softprob",
                num_class=3,
                eval_metric="mlogloss",
                random_state=random_state,
                n_jobs=1,
            ),
            False,
        ),
    }


def _build_regressors(random_state: int) -> dict[str, tuple[Any, bool]]:
    """Return {name: (estimator, scale_features)} for regression comparison."""
    return {
        "Linear (Ridge) Baseline": (
            Ridge(alpha=1.0, random_state=random_state),
            True,
        ),
        "Random Forest": (
            RandomForestRegressor(
                n_estimators=250,
                max_depth=12,
                min_samples_leaf=3,
                random_state=random_state,
                n_jobs=-1,
            ),
            False,
        ),
        "XGBoost": (
            XGBRegressor(
                n_estimators=240,
                max_depth=4,
                learning_rate=0.06,
                subsample=0.85,
                colsample_bytree=0.85,
                reg_lambda=1.5,
                objective="reg:squarederror",
                random_state=random_state,
                n_jobs=1,
            ),
            False,
        ),
    }


def _evaluate_classifiers(
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    X_test: pd.DataFrame,
    y_test: np.ndarray,
    random_state: int,
) -> tuple[str, Any, dict[str, Any]]:
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=random_state)
    results: dict[str, Any] = {}
    fitted_pipelines: dict[str, Any] = {}

    for name, (estimator, scale_features) in _build_classifiers(random_state).items():
        pipeline = build_pipeline(estimator, scale_features=scale_features)
        cv_scores = cross_validate(
            pipeline,
            X_train,
            y_train,
            cv=cv,
            scoring={
                "f1_macro": "f1_macro",
                "recall_macro": "recall_macro",
                "roc_auc_ovr": "roc_auc_ovr",
                "accuracy": "accuracy",
            },
            n_jobs=1,
        )

        # Fit strictly on X_train, evaluate once on held-out X_test
        pipeline.fit(X_train, y_train)
        y_pred = pipeline.predict(X_test)
        y_proba = pipeline.predict_proba(X_test)

        precision, recall, f1, support = precision_recall_fscore_support(
            y_test, y_pred, labels=[0, 1, 2], zero_division=0
        )
        per_class = {
            INT_TO_RISK_LABEL[idx]: {
                "precision": round(float(precision[idx]), 4),
                "recall": round(float(recall[idx]), 4),
                "f1": round(float(f1[idx]), 4),
                "support": int(support[idx]),
            }
            for idx in range(3)
        }

        roc_auc_macro = float(roc_auc_score(y_test, y_proba, multi_class="ovr", average="macro"))
        roc_auc_weighted = float(roc_auc_score(y_test, y_proba, multi_class="ovr", average="weighted"))
        cm = confusion_matrix(y_test, y_pred, labels=[0, 1, 2]).tolist()

        results[name] = {
            "scaled_features": scale_features,
            "cv": {
                "f1_macro_mean": round(float(np.mean(cv_scores["test_f1_macro"])), 4),
                "f1_macro_std": round(float(np.std(cv_scores["test_f1_macro"])), 4),
                "recall_macro_mean": round(float(np.mean(cv_scores["test_recall_macro"])), 4),
                "recall_macro_std": round(float(np.std(cv_scores["test_recall_macro"])), 4),
                "roc_auc_ovr_mean": round(float(np.mean(cv_scores["test_roc_auc_ovr"])), 4),
                "roc_auc_ovr_std": round(float(np.std(cv_scores["test_roc_auc_ovr"])), 4),
                "accuracy_mean": round(float(np.mean(cv_scores["test_accuracy"])), 4),
            },
            "test": {
                "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
                "f1_macro": round(float(f1_score(y_test, y_pred, average="macro", zero_division=0)), 4),
                "f1_weighted": round(float(f1_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
                "recall_macro": round(float(recall_score(y_test, y_pred, average="macro", zero_division=0)), 4),
                "high_risk_recall": per_class["High"]["recall"],
                "roc_auc_ovr_macro": round(roc_auc_macro, 4),
                "roc_auc_ovr_weighted": round(roc_auc_weighted, 4),
                "per_class": per_class,
                "confusion_matrix": {
                    "labels": RISK_LABELS,
                    "matrix": cm,
                },
            },
        }
        fitted_pipelines[name] = pipeline

    # Select winning classifier purely from cross-validation metrics (never test set!)
    # Primary: CV Macro F1; tiebreaker: CV Macro ROC-AUC.
    best_name = max(
        results.keys(),
        key=lambda n: (results[n]["cv"]["f1_macro_mean"], results[n]["cv"]["roc_auc_ovr_mean"]),
    )
    return best_name, fitted_pipelines[best_name], results


def _evaluate_regressors(
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    X_test: pd.DataFrame,
    y_test: np.ndarray,
    random_state: int,
) -> tuple[str, Any, dict[str, Any]]:
    cv = KFold(n_splits=5, shuffle=True, random_state=random_state)
    results: dict[str, Any] = {}
    fitted_pipelines: dict[str, Any] = {}

    for name, (estimator, scale_features) in _build_regressors(random_state).items():
        pipeline = build_pipeline(estimator, scale_features=scale_features)
        cv_scores = cross_validate(
            pipeline,
            X_train,
            y_train,
            cv=cv,
            scoring={
                "neg_mae": "neg_mean_absolute_error",
                "neg_rmse": "neg_root_mean_squared_error",
                "r2": "r2",
            },
            n_jobs=1,
        )

        pipeline.fit(X_train, y_train)
        y_pred = np.clip(pipeline.predict(X_test), 0.0, 100.0)

        mae = float(mean_absolute_error(y_test, y_pred))
        rmse = float(np.sqrt(mean_squared_error(y_test, y_pred)))
        r2 = float(r2_score(y_test, y_pred))

        results[name] = {
            "scaled_features": scale_features,
            "cv": {
                "mae_mean": round(float(-np.mean(cv_scores["test_neg_mae"])), 4),
                "mae_std": round(float(np.std(cv_scores["test_neg_mae"])), 4),
                "rmse_mean": round(float(-np.mean(cv_scores["test_neg_rmse"])), 4),
                "rmse_std": round(float(np.std(cv_scores["test_neg_rmse"])), 4),
                "r2_mean": round(float(np.mean(cv_scores["test_r2"])), 4),
                "r2_std": round(float(np.std(cv_scores["test_r2"])), 4),
            },
            "test": {
                "mae": round(mae, 4),
                "rmse": round(rmse, 4),
                "r2": round(r2, 4),
            },
        }
        fitted_pipelines[name] = pipeline

    # Select winning regressor strictly from CV RMSE (lower is better)
    best_name = min(results.keys(), key=lambda n: results[n]["cv"]["rmse_mean"])
    return best_name, fitted_pipelines[best_name], results


def _compute_feature_importance_summary(
    classifier_pipeline: Any,
    regressor_pipeline: Any,
    feature_names: list[str],
    display_map: dict[str, str],
) -> dict[str, list[dict[str, Any]]]:
    def extract(pipeline: Any) -> list[dict[str, Any]]:
        est = pipeline.named_steps["model"]
        if hasattr(est, "feature_importances_"):
            raw = np.asarray(est.feature_importances_, dtype=float)
        elif hasattr(est, "coef_"):
            coef = np.asarray(est.coef_, dtype=float)
            raw = np.mean(np.abs(coef), axis=0) if coef.ndim > 1 else np.abs(coef)
        else:
            return []
        total = float(np.sum(raw)) or 1.0
        items = [
            {
                "feature": fname,
                "display_name": display_map.get(fname, fname),
                "importance": round(float(val / total), 4),
            }
            for fname, val in zip(feature_names, raw)
        ]
        return sorted(items, key=lambda x: x["importance"], reverse=True)

    return {
        "classifier": extract(classifier_pipeline),
        "regressor": extract(regressor_pipeline),
    }


def train_and_version(
    version: str = "v1.0.0",
    dataset_type: str = "synthetic_demo",
    data_path: Path | None = None,
    schema_path: Path = DEFAULT_SCHEMA_PATH,
    artifacts_dir: Path = DEFAULT_ARTIFACTS_DIR,
    n_samples: int = 2500,
    test_size: float = 0.2,
    random_state: int = 42,
    high_risk_lt: float = 50.0,
    moderate_risk_lt: float = 65.0,
    dataset_label: str = "",
    academic_level: str = "college",
    set_active: bool = True,
) -> Path:
    """Execute leak-free train/test split, CV comparison, training, and artifact saving."""
    schema = load_schema(schema_path)
    feature_names = get_feature_names(schema)
    display_map = get_feature_display_map(schema)
    target_column = schema.get("target_column", "final_exam_score")

    if dataset_type == "synthetic_demo":
        df, dataset_meta = generate_synthetic_college_dataset(
            n_samples=n_samples,
            seed=random_state,
            include_missing=True,
            high_risk_lt=high_risk_lt,
            moderate_risk_lt=moderate_risk_lt,
        )
    elif dataset_type == "uci":
        if not data_path:
            raise ValueError("--data path is required when --dataset-type uci")
        df, dataset_meta = load_uci_student_performance(
            data_path, high_risk_lt=high_risk_lt, moderate_risk_lt=moderate_risk_lt
        )
    elif dataset_type == "custom":
        if not data_path:
            raise ValueError("--data path is required when --dataset-type custom")
        df, dataset_meta = _load_custom_dataset(
            data_path,
            feature_names=feature_names,
            target_column=target_column,
            dataset_label=dataset_label,
            academic_level=academic_level,
            high_risk_lt=high_risk_lt,
            moderate_risk_lt=moderate_risk_lt,
        )
    else:
        raise ValueError(f"Unsupported dataset_type: {dataset_type}")

    # Strictly exclude target column and derived labels from feature matrix X
    X = df[feature_names].copy()
    y_score = df[target_column].astype(float).to_numpy()
    y_risk = df["risk_category"].map(RISK_LABEL_TO_INT).to_numpy()

    # Single stratified split shared across both tasks BEFORE any imputation or scaling
    X_train, X_test, y_score_train, y_score_test, y_risk_train, y_risk_test = train_test_split(
        X,
        y_score,
        y_risk,
        test_size=test_size,
        random_state=random_state,
        stratify=y_risk,
    )

    best_clf_name, best_clf_pipeline, clf_comparison = _evaluate_classifiers(
        X_train, y_risk_train, X_test, y_risk_test, random_state=random_state
    )
    best_reg_name, best_reg_pipeline, reg_comparison = _evaluate_regressors(
        X_train, y_score_train, X_test, y_score_test, random_state=random_state
    )

    # Save representative training-only background sample for SHAP LinearExplainer
    bg_size = min(120, len(X_train))
    background_df = X_train.sample(n=bg_size, random_state=random_state).reset_index(drop=True)

    # Record fitted training medians for transparent UI disclosure
    clf_imputer = best_clf_pipeline.named_steps["imputer"]
    training_medians = {
        fname: round(float(val), 3) if np.isfinite(val) else None
        for fname, val in zip(feature_names, clf_imputer.statistics_)
    }

    feature_ranges = {
        col["name"]: {
            "display_name": col.get("display_name", col["name"]),
            "model_min": col.get("model_min"),
            "model_max": col.get("model_max"),
            "unit": col.get("unit", ""),
        }
        for col in schema["columns"]
        if col.get("role") == "feature"
    }

    feature_importance = _compute_feature_importance_summary(
        best_clf_pipeline, best_reg_pipeline, feature_names, display_map
    )

    metadata = {
        "model_version": version,
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "schema_version": schema.get("schema_version", "1.0.0"),
        "feature_names": feature_names,
        "feature_display_map": display_map,
        "feature_ranges": feature_ranges,
        "target_column": target_column,
        "risk_labels": RISK_LABELS,
        "risk_label_to_int": RISK_LABEL_TO_INT,
        "risk_labeling_thresholds": {
            "high_risk_lt": high_risk_lt,
            "moderate_risk_lt": moderate_risk_lt,
            "note": (
                "Thresholds used ONLY to create training labels from historical final_exam_score. "
                "Runtime risk predictions come directly from the trained classifier."
            ),
        },
        "dataset": dataset_meta,
        "split": {
            "strategy": "Stratified train_test_split before preprocessing (5-fold CV inside train set)",
            "test_size": test_size,
            "random_state": random_state,
            "n_train": int(len(X_train)),
            "n_test": int(len(X_test)),
            "train_class_distribution": {
                INT_TO_RISK_LABEL[int(k)]: int(v)
                for k, v in zip(*np.unique(y_risk_train, return_counts=True))
            },
            "test_class_distribution": {
                INT_TO_RISK_LABEL[int(k)]: int(v)
                for k, v in zip(*np.unique(y_risk_test, return_counts=True))
            },
        },
        "selection_criteria": {
            "classifier": "Highest 5-fold CV Macro F1 (tiebreaker: CV Macro ROC-AUC OvR). Held-out test set untouched during selection.",
            "regressor": "Lowest 5-fold CV RMSE. Held-out test set untouched during selection.",
        },
        "selected_models": {
            "classifier": {
                "algorithm": best_clf_name,
                "estimator_class": type(best_clf_pipeline.named_steps["model"]).__name__,
                "metrics": clf_comparison[best_clf_name],
                "shap_explainer": (
                    "LinearExplainer"
                    if isinstance(best_clf_pipeline.named_steps["model"], LogisticRegression)
                    else "TreeExplainer"
                ),
                "shap_output_unit": (
                    "probability"
                    if type(best_clf_pipeline.named_steps["model"]).__name__ == "RandomForestClassifier"
                    else "log-odds"
                ),
            },
            "regressor": {
                "algorithm": best_reg_name,
                "estimator_class": type(best_reg_pipeline.named_steps["model"]).__name__,
                "metrics": reg_comparison[best_reg_name],
                "shap_explainer": (
                    "LinearExplainer"
                    if isinstance(best_reg_pipeline.named_steps["model"], Ridge)
                    else "TreeExplainer"
                ),
                "shap_output_unit": "score points",
            },
        },
        "training_medians": training_medians,
        "feature_importance": feature_importance,
        "library_versions": {
            "scikit_learn": sklearn.__version__,
            "xgboost": xgboost.__version__,
            "shap": shap.__version__,
            "pandas": pd.__version__,
            "numpy": np.__version__,
        },
    }

    model_comparison = {
        "model_version": version,
        "dataset_id": dataset_meta["dataset_id"],
        "is_demo": dataset_meta["is_demo"],
        "selected_classifier": best_clf_name,
        "selected_regressor": best_reg_name,
        "classifiers": clf_comparison,
        "regressors": reg_comparison,
    }

    shap_background = {
        "feature_names": feature_names,
        "background_df": background_df,
    }

    version_dir = save_versioned_artifacts(
        artifacts_dir=artifacts_dir,
        version=version,
        classifier_pipeline=best_clf_pipeline,
        regressor_pipeline=best_reg_pipeline,
        shap_background=shap_background,
        metadata=metadata,
        model_comparison=model_comparison,
        set_active=set_active,
    )

    print(f"\n=== Saved ML Artifact Version: {version} -> {version_dir} ===")
    print(f"Dataset: {dataset_meta['dataset_label']} (is_demo={dataset_meta['is_demo']}, n={dataset_meta['n_samples']})")
    print(f"Split: train={len(X_train)}, test={len(X_test)} (stratified, leak-free)")
    print("\n--- Classification Comparison (Low / Moderate / High) ---")
    for name, m in clf_comparison.items():
        marker = " [SELECTED]" if name == best_clf_name else ""
        print(
            f"  {name}{marker}: CV F1={m['cv']['f1_macro_mean']:.4f} | "
            f"Test F1(macro)={m['test']['f1_macro']:.4f} | "
            f"Test ROC-AUC={m['test']['roc_auc_ovr_macro']:.4f} | "
            f"Test High-Risk Recall={m['test']['high_risk_recall']:.4f}"
        )
    print("\n--- Regression Comparison (Final Exam Score 0-100) ---")
    for name, m in reg_comparison.items():
        marker = " [SELECTED]" if name == best_reg_name else ""
        print(
            f"  {name}{marker}: CV RMSE={m['cv']['rmse_mean']:.4f} | "
            f"Test MAE={m['test']['mae']:.4f} | "
            f"Test RMSE={m['test']['rmse']:.4f} | "
            f"Test R2={m['test']['r2']:.4f}"
        )
    return version_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="Train and version academic risk prediction models.")
    parser.add_argument("--version", default="v1.0.0", help="Artifact version tag (e.g., v1.0.0).")
    parser.add_argument(
        "--dataset-type",
        choices=["synthetic_demo", "custom", "uci"],
        default="synthetic_demo",
        help="Training data source type.",
    )
    parser.add_argument("--data", type=Path, default=None, help="Path to CSV/XLSX for custom or UCI dataset.")
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA_PATH, help="Path to academic schema JSON.")
    parser.add_argument("--artifacts-dir", type=Path, default=DEFAULT_ARTIFACTS_DIR, help="Output artifact directory.")
    parser.add_argument("--n-samples", type=int, default=2500, help="Sample size for synthetic_demo.")
    parser.add_argument("--test-size", type=float, default=0.2, help="Held-out test split fraction.")
    parser.add_argument("--random-state", type=int, default=42, help="Random seed.")
    parser.add_argument("--high-risk-lt", type=float, default=50.0, help="Training label threshold for High Risk.")
    parser.add_argument("--moderate-risk-lt", type=float, default=65.0, help="Training label threshold for Moderate Risk.")
    parser.add_argument("--dataset-label", default="", help="Human-readable label for custom dataset.")
    parser.add_argument("--academic-level", default="college", help="Dataset level (e.g. college, secondary_school).")
    parser.add_argument("--no-set-active", action="store_true", help="Save artifact without updating active_version.json.")
    args = parser.parse_args()

    train_and_version(
        version=args.version,
        dataset_type=args.dataset_type,
        data_path=args.data,
        schema_path=args.schema,
        artifacts_dir=args.artifacts_dir,
        n_samples=args.n_samples,
        test_size=args.test_size,
        random_state=args.random_state,
        high_risk_lt=args.high_risk_lt,
        moderate_risk_lt=args.moderate_risk_lt,
        dataset_label=args.dataset_label,
        academic_level=args.academic_level,
        set_active=not args.no_set_active,
    )


if __name__ == "__main__":
    main()

