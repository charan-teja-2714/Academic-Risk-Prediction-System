"""Unit tests for the standalone ML training pipeline, versioning, prediction, and SHAP additivity."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml_pipeline.dataset_generator import generate_synthetic_college_dataset  # noqa: E402
from ml_pipeline.explain import AcademicShapExplainer  # noqa: E402
from ml_pipeline.preprocessing import preprocess_without_estimator  # noqa: E402
from ml_pipeline.registry import load_versioned_artifacts  # noqa: E402
from ml_pipeline.schema import RISK_LABELS  # noqa: E402
from ml_pipeline.train import train_and_version  # noqa: E402


def test_active_artifacts_provenance_and_no_leakage():
    bundle = load_versioned_artifacts()
    meta = bundle["metadata"]
    comp = bundle["model_comparison"]

    assert meta["dataset"]["is_demo"] is True
    assert "SYNTHETIC" in meta["dataset"]["disclaimer"].upper()
    assert meta["target_column"] not in meta["feature_names"]
    assert "risk_category" not in meta["feature_names"]

    assert set(comp["classifiers"].keys()) == {"Logistic Regression", "Random Forest", "XGBoost"}
    assert set(comp["regressors"].keys()) == {"Linear (Ridge) Baseline", "Random Forest", "XGBoost"}

    for metrics in comp["classifiers"].values():
        assert 0.0 <= metrics["test"]["f1_macro"] <= 1.0
        assert 0.0 <= metrics["test"]["roc_auc_ovr_macro"] <= 1.0
        assert 0.0 <= metrics["test"]["high_risk_recall"] <= 1.0

    for metrics in comp["regressors"].values():
        assert metrics["test"]["mae"] > 0.0
        assert metrics["test"]["rmse"] >= metrics["test"]["mae"]


def test_shap_values_are_genuine_and_additive():
    bundle = load_versioned_artifacts()
    meta = bundle["metadata"]
    features = meta["feature_names"]
    clf_pipe = bundle["classifier_pipeline"]
    reg_pipe = bundle["regressor_pipeline"]
    bg_df = bundle["shap_background"]["background_df"]

    explainer = AcademicShapExplainer(
        classifier_pipeline=clf_pipe,
        regressor_pipeline=reg_pipe,
        background_df=bg_df,
        feature_names=features,
        class_labels=RISK_LABELS,
    )

    sample_df, _ = generate_synthetic_college_dataset(n_samples=10, seed=1234, include_missing=True)
    X_sample = sample_df[features]

    probas = clf_pipe.predict_proba(X_sample)
    assert np.allclose(probas.sum(axis=1), 1.0, atol=1e-5)

    reg_preds = reg_pipe.predict(X_sample)
    explanations = explainer.explain_batch(X_sample)
    assert len(explanations) == 10

    # Check exact additivity for regressor SHAP
    for i, exp in enumerate(explanations):
        reg_sum = exp["regressor_base_value"] + sum(exp["regressor_shap_values"].values())
        assert np.isclose(reg_sum, reg_preds[i], atol=0.1), (
            f"Regressor SHAP additivity failed on row {i}: {reg_sum} vs {reg_preds[i]}"
        )

    # Check exact additivity for classifier SHAP against raw decision_function / margin / probability
    clf_est = clf_pipe.named_steps["model"]
    X_clf = preprocess_without_estimator(clf_pipe, X_sample)
    est_name = type(clf_est).__name__
    for i, exp in enumerate(explanations):
        for c_idx, label in enumerate(RISK_LABELS):
            shap_sum = exp["classifier_base_values"][label] + sum(
                exp["classifier_shap_values"][label].values()
            )
            if est_name == "LogisticRegression":
                expected = float(clf_est.decision_function(X_clf[i : i + 1])[0, c_idx])
                assert np.isclose(shap_sum, expected, atol=1e-3), (
                    f"LogReg SHAP additivity failed on row {i} class {label}: {shap_sum} vs {expected}"
                )
            elif est_name == "RandomForestClassifier":
                expected = float(clf_est.predict_proba(X_clf[i : i + 1])[0, c_idx])
                assert np.isclose(shap_sum, expected, atol=1e-3), (
                    f"RF SHAP additivity failed on row {i} class {label}: {shap_sum} vs {expected}"
                )
            else:
                expected = float(clf_est.predict(X_clf[i : i + 1], output_margin=True)[0, c_idx])
                assert np.isclose(shap_sum, expected, atol=1e-2), (
                    f"XGB SHAP additivity failed on row {i} class {label}: {shap_sum} vs {expected}"
                )


def test_training_pipeline_writes_isolated_version(tmp_path: Path):
    out_dir = tmp_path / "artifacts"
    version_dir = train_and_version(
        version="v0.0.1-test",
        dataset_type="synthetic_demo",
        artifacts_dir=out_dir,
        n_samples=300,
        random_state=7,
        set_active=True,
    )
    assert (version_dir / "classifier_pipeline.joblib").exists()
    assert (version_dir / "regressor_pipeline.joblib").exists()
    assert (version_dir / "metadata.json").exists()
    assert (version_dir / "model_comparison.json").exists()
    assert (out_dir / "active_version.json").exists()

