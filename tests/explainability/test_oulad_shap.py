"""Unit tests for OULAD SHAP explainability, grouping, additivity, direction, and safety."""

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

from src.explainability.oulad.explainer import OuladPipelineShapExplainer, verify_input_features_clean  # noqa: E402
from src.explainability.oulad.faculty_explanations import format_factor_statement, generate_faculty_narrative  # noqa: E402
from src.explainability.oulad.feature_grouping import (  # noqa: E402
    aggregate_shap_by_feature_group,
    compute_importance_tables,
    map_encoded_to_original_feature,
)
from src.explainability.oulad.individual_explanations import (  # noqa: E402
    generate_individual_examples,
    select_representative_indices,
)
from src.explainability.oulad.validation import verify_shap_result  # noqa: E402
from src.modeling.oulad.models import build_model_pipeline  # noqa: E402


def _make_tiny_dataset(n: int = 80, seed: int = 7) -> tuple[pd.DataFrame, list[str], list[str]]:
    rng = np.random.default_rng(seed)
    num_cols = ["assess_mean_score", "vle_total_clicks", "studied_credits"]
    cat_cols = ["highest_education", "imd_band"]
    rows = []
    for i in range(n):
        score = float(rng.uniform(20, 95))
        if i % 9 == 0:
            score = np.nan
        clicks = float(rng.integers(0, 400))
        edu = ["HE Qualification", "A Level or Equivalent", "Lower Than A Level"][i % 3]
        imd = ["10-20%", "50-60%", "90-100%"][i % 3]
        risk_signal = (0 if np.isnan(score) else (60 - score) * 0.04) + (120 - clicks) * 0.005
        y_bin = int(risk_signal + rng.normal(0, 0.3) > 0)
        if not np.isnan(score) and score >= 78 and clicks >= 180:
            y_mc = 0
        elif not np.isnan(score) and score >= 55:
            y_mc = 1
        elif clicks >= 80:
            y_mc = 2
        else:
            y_mc = 3
        rows.append(
            {
                "assess_mean_score": score,
                "vle_total_clicks": clicks,
                "studied_credits": float(rng.choice([30, 60, 120])),
                "highest_education": edu,
                "imd_band": imd,
                "y_bin": y_bin,
                "y_mc": y_mc,
            }
        )
    return pd.DataFrame(rows), num_cols, cat_cols


def test_onehot_feature_grouping_handles_underscores():
    cats = ["highest_education", "imd_band", "age_band"]
    nums = ["assess_mean_score", "vle_total_clicks"]
    assert map_encoded_to_original_feature("num__assess_mean_score", nums, cats) == "assess_mean_score"
    assert map_encoded_to_original_feature("cat__highest_education_A Level or Equivalent", nums, cats) == "highest_education"
    assert map_encoded_to_original_feature("cat__imd_band_10-20%", nums, cats) == "imd_band"


def test_binary_xgboost_shap_additivity_reproducibility_and_alignment(tmp_path: Path):
    df, nums, cats = _make_tiny_dataset()
    feat_cols = nums + cats
    tr, te = df.iloc[:60], df.iloc[60:].reset_index(drop=True)
    pipe = build_model_pipeline("xgboost", "binary", nums, cats, random_seed=42)
    pipe.fit(tr[feat_cols], tr["y_bin"].to_numpy())

    expl = OuladPipelineShapExplainer(pipe, feat_cols, tr.iloc[:25], task="binary", model_name="xgboost", cutoff_day=28)
    r1 = expl.explain(te)
    r2 = expl.explain(te)

    # Reproducibility
    np.testing.assert_allclose(r1.shap_values, r2.shap_values, atol=1e-10)
    assert r1.output_space == "probability"
    assert r1.class_indices == (0, 1)

    ver = verify_shap_result(r1, feat_cols, nums, cats)
    assert ver["all_passed"] is True

    # Encoded vs grouped importance tables
    enc_df, grp_df = compute_importance_tables(r1.shap_values, r1.encoded_feature_names, nums, cats)
    assert set(grp_df["feature"]) == set(feat_cols)
    assert len(enc_df) == len(r1.encoded_feature_names)

    # Individual explanation consistency + direction + missing-value handling
    selected = select_representative_indices(te[feat_cols], r1.predicted_probabilities[:, 1])
    ind = generate_individual_examples(r1, te[feat_cols], nums, cats, selected, tmp_path)
    assert len(ind) >= 3
    for item in ind:
        assert abs(item["reconstructed_output"] - item["actual_model_output"]) < 1e-4
        for f in item["top_risk_increasing_factors"]:
            assert f["shap_value"] > 0
        for f in item["top_risk_decreasing_factors"]:
            assert f["shap_value"] < 0


def test_multiclass_rf_and_xgboost_shap_shapes_and_additivity():
    df, nums, cats = _make_tiny_dataset(n=100, seed=19)
    feat_cols = nums + cats
    tr, te = df.iloc[:80], df.iloc[80:].reset_index(drop=True)

    # Multiclass Balanced RF -> exact probability space
    rf_pipe = build_model_pipeline("random_forest_balanced", "multiclass", nums, cats, random_seed=42)
    rf_pipe.fit(tr[feat_cols], tr["y_mc"].to_numpy())
    rf_expl = OuladPipelineShapExplainer(
        rf_pipe, feat_cols, tr.iloc[:25], task="multiclass", model_name="random_forest_balanced", cutoff_day=60
    )
    rf_res = rf_expl.explain(te)
    assert rf_res.output_space == "probability"
    assert rf_res.class_labels == ("Distinction", "Pass", "Fail", "Withdrawn")
    assert verify_shap_result(rf_res, feat_cols, nums, cats)["all_passed"] is True

    # Multiclass XGBoost -> transparently raw_margin space with exact margin additivity
    xgb_pipe = build_model_pipeline("xgboost", "multiclass", nums, cats, random_seed=42)
    xgb_pipe.fit(tr[feat_cols], tr["y_mc"].to_numpy())
    xgb_expl = OuladPipelineShapExplainer(
        xgb_pipe, feat_cols, tr.iloc[:25], task="multiclass", model_name="xgboost", cutoff_day=60
    )
    xgb_res = xgb_expl.explain(te)
    assert xgb_res.output_space == "raw_margin"
    assert verify_shap_result(xgb_res, feat_cols, nums, cats)["all_passed"] is True


def test_prohibited_columns_rejected_from_shap_inputs():
    with pytest.raises(ValueError, match="Prohibited"):
        verify_input_features_clean(["assess_mean_score", "id_student"])
    with pytest.raises(ValueError, match="Prohibited"):
        verify_input_features_clean(["vle_total_clicks", "date_unregistration"])
    with pytest.raises(ValueError, match="Prohibited"):
        verify_input_features_clean(["final_result", "studied_credits"])


def test_missing_feature_handling_and_non_causal_faculty_text():
    stmt_miss = format_factor_statement("assess_mean_score", float("nan"), 0.08, "probability", "at-risk")
    assert "missing value" in stmt_miss.lower()
    assert "increased" in stmt_miss.lower()

    nar = generate_faculty_narrative(
        enrollment_ref="ENROLL-D28-001",
        cutoff_day=28,
        predicted_label="At Risk (1)",
        predicted_prob=0.74,
        baseline_prob=0.41,
        top_risk_factors=[{"feature": "assess_mean_score", "raw_value": None, "shap_value": 0.12}],
        top_protective_factors=[{"feature": "vle_total_clicks", "raw_value": 240, "shap_value": -0.09}],
        output_unit="probability",
        missing_features_note=["assess_mean_score"],
    )
    assert "do NOT establish causal" in " ".join(nar["caveats"])
    assert "cannot diagnose conceptual" in " ".join(nar["caveats"])
    assert "missing" in nar["factors_increasing_target"][0].lower()
    assert "ENROLL-D28-001" in nar["summary"]


def test_grouped_shap_preserves_exact_sum():
    nums = ["a", "b"]
    cats = ["region"]
    enc_names = ["num__a", "num__b", "cat__region_East", "cat__region_West"]
    sv = np.array([[0.1, -0.05, 0.02, 0.03], [-0.2, 0.4, -0.01, -0.04]])
    grp, gnames = aggregate_shap_by_feature_group(sv, enc_names, nums, cats)
    assert gnames == ["a", "b", "region"]
    np.testing.assert_allclose(grp.sum(axis=1), sv.sum(axis=1), atol=1e-12)

