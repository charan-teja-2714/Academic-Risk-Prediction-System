"""Automated unit tests for leakage-safe OULAD baseline modeling."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from src.modeling.oulad.config import (  # noqa: E402
    PROHIBITED_COLUMNS,
    REVIEWED_CATEGORICAL_FEATURES,
    REVIEWED_NUMERIC_FEATURES,
)
from src.modeling.oulad.data import (  # noqa: E402
    filter_cohort,
    select_verified_features,
    verify_no_student_overlap,
)
from src.modeling.oulad.features import TrainFoldPercentileClipper, build_preprocessor  # noqa: E402
from src.modeling.oulad.metrics import compute_binary_metrics, compute_multiclass_metrics  # noqa: E402
from src.modeling.oulad.models import build_model_pipeline  # noqa: E402


def _make_synthetic_processed_df(n: int = 80, seed: int = 0) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    rows = []
    reg_rows = []
    results = ["Distinction", "Pass", "Fail", "Withdrawn"]
    for i in range(n):
        stu_id = 1000 + (i // 2)  # deliberate multi-enrollment students
        mod = "AAA" if i % 2 == 0 else "BBB"
        pres = "2013J" if i < n // 2 else "2014J"
        fr = results[i % 4]
        row: dict = {
            "code_module": mod,
            "code_presentation": pres,
            "id_student": stu_id,
            "final_result": fr,
            "target_binary_at_risk": 1 if fr in {"Fail", "Withdrawn"} else 0,
            "split_group_holdout": "train" if stu_id < 1030 else "test",
            "split_group_kfold_5": stu_id % 5,
            "split_temporal_strict": "train" if pres == "2013J" else "test",
            "gender": "M" if i % 2 == 0 else "F",
            "region": "Scotland" if i % 3 == 0 else "Wales",
            "highest_education": "HE Qualification",
            "imd_band": "20-30%" if i % 10 != 0 else np.nan,
            "age_band": "0-35",
            "num_of_prev_attempts": int(rng.integers(0, 3)),
            "studied_credits": 60,
            "disability": "N",
            "module_presentation_length": 260,
            "date_registration": float(rng.integers(-60, 10)),
        }
        for c in REVIEWED_NUMERIC_FEATURES:
            if c not in row:
                val = float(rng.uniform(0, 100))
                if c == "assess_mean_score" and i % 7 == 0:
                    val = np.nan
                row[c] = val
        rows.append(row)
        unreg = float(rng.choice([np.nan, 10.0, 45.0])) if fr == "Withdrawn" else np.nan
        reg_rows.append(
            {
                "code_module": mod,
                "code_presentation": pres,
                "id_student": stu_id,
                "date_unregistration": unreg,
            }
        )
    return pd.DataFrame(rows), pd.DataFrame(reg_rows)


def test_prohibited_and_identifier_columns_excluded():
    df, _ = _make_synthetic_processed_df()
    df["date_unregistration"] = 12.0  # ensure excluded even if accidentally present
    all_cols, num_cols, cat_cols = select_verified_features(df)

    assert len(all_cols) == len(num_cols) + len(cat_cols)
    assert set(all_cols).isdisjoint(PROHIBITED_COLUMNS)
    assert "id_student" not in all_cols
    assert "code_module" not in all_cols
    assert "code_presentation" not in all_cols
    assert "final_result" not in all_cols
    assert "target_binary_at_risk" not in all_cols
    assert "date_unregistration" not in all_cols


def test_student_group_separation_check_catches_overlap():
    df, _ = _make_synthetic_processed_df()
    tr = df[df["split_group_holdout"] == "train"]
    te = df[df["split_group_holdout"] == "test"]
    info = verify_no_student_overlap(tr, te, "ok_split")
    assert info["overlap_students"] == 0

    with pytest.raises(RuntimeError, match="Student-group leakage"):
        verify_no_student_overlap(df.iloc[:10], df.iloc[1:12], "leaky_split")


def test_active_at_cutoff_cohort_and_binary_target_mapping():
    df, reg = _make_synthetic_processed_df()
    # Explicitly force known withdrawal dates
    reg["date_unregistration"] = np.nan
    reg.loc[df["final_result"] == "Withdrawn", "date_unregistration"] = 20.0
    reg.loc[(df["final_result"] == "Withdrawn").idxmax(), "date_unregistration"] = np.nan  # null-date Withdrawn kept!

    cohort_b, summary_b = filter_cohort(df, reg, cutoff_day=28, cohort="active_at_cutoff")
    assert "date_unregistration" not in cohort_b.columns
    assert summary_b["null_unregistration_withdrawn_retained"] == 1
    assert summary_b["excluded_already_unregistered"] == int((df["final_result"] == "Withdrawn").sum()) - 1
    expected_bin = cohort_b["final_result"].isin({"Fail", "Withdrawn"}).astype(int)
    assert (cohort_b["target_binary_at_risk"] == expected_bin).all()

    cohort_a, summary_a = filter_cohort(df, reg, cutoff_day=28, cohort="all_enrollments")
    assert len(cohort_a) == len(df)
    assert summary_a["excluded_already_unregistered"] == 0


def test_preprocessing_fitted_on_train_only_missing_and_unseen_categories():
    df, _ = _make_synthetic_processed_df(n=40, seed=5)
    all_cols, num_cols, cat_cols = select_verified_features(df)
    tr = df.iloc[:30].copy()
    te = df.iloc[30:].copy()

    # Inject huge outlier in test set only: median imputer & p99 clipper MUST ignore test!
    tr["vle_total_clicks"] = 10.0
    te.loc[te.index[0], "vle_total_clicks"] = 99999.0
    te.loc[te.index[0], "assess_mean_score"] = np.nan
    te.loc[te.index[0], "region"] = "UnseenRegionXYZ"

    prep = build_preprocessor(num_cols, cat_cols, scale_numeric=False, click_transform="clip_p99")
    prep.fit(tr[all_cols])
    clipper: TrainFoldPercentileClipper = prep.named_transformers_["num_clicks"].named_steps["clip_p99"]
    # Bound learned from train only (10.0), NOT test (99999.0)!
    click_idx = prep.transformers_[0][2].index("vle_total_clicks")
    assert clipper.upper_bounds_[click_idx] == 10.0

    X_te_transformed = prep.transform(te[all_cols])
    assert np.isfinite(X_te_transformed).all()


def test_model_training_prediction_and_reproducibility():
    df, _ = _make_synthetic_processed_df(n=80, seed=11)
    all_cols, num_cols, cat_cols = select_verified_features(df)
    tr = df.iloc[:60]
    te = df.iloc[60:]
    y_tr = tr["target_binary_at_risk"].to_numpy()

    p1 = build_model_pipeline("logistic_regression", "binary", num_cols, cat_cols, random_seed=42)
    p2 = build_model_pipeline("logistic_regression", "binary", num_cols, cat_cols, random_seed=42)
    p1.fit(tr[all_cols], y_tr)
    p2.fit(tr[all_cols], y_tr)
    np.testing.assert_allclose(p1.predict_proba(te[all_cols]), p2.predict_proba(te[all_cols]), atol=1e-12)

    rf = build_model_pipeline("random_forest", "binary", num_cols, cat_cols, random_seed=42)
    rf.fit(tr[all_cols], y_tr)
    assert rf.predict_proba(te[all_cols]).shape == (len(te), 2)


def test_metric_calculations():
    y_true_bin = np.array([0, 0, 1, 1])
    y_pred_bin = np.array([0, 1, 1, 1])
    y_proba_bin = np.array([0.1, 0.7, 0.8, 0.9])
    bm = compute_binary_metrics(y_true_bin, y_pred_bin, y_proba_bin)
    assert bm["at_risk_recall"] == 1.0
    assert bm["precision"] == round(2 / 3, 4)
    assert bm["roc_auc"] == 1.0
    assert bm["pr_auc"] == 1.0

    y_true_mc = np.array([0, 1, 2, 3])
    y_pred_mc = np.array([0, 1, 2, 3])
    y_proba_mc = np.eye(4)
    mm = compute_multiclass_metrics(y_true_mc, y_pred_mc, y_proba_mc)
    assert mm["macro_f1"] == 1.0
    assert mm["balanced_accuracy"] == 1.0
    assert mm["multiclass_log_loss"] < 1e-6

