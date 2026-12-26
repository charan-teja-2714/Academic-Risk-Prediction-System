"""Self-contained automated tests for the independent OULAD desktop demonstration."""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.oulad_schema import CORE_FIELD_SPECS, derive_and_assemble_features  # noqa: E402
from standalone_oulad_demo.config import (  # noqa: E402
    BINARY_CLASS_MAPPING,
    BINARY_MODEL_PATH,
    FEATURE_METADATA_PATH,
    INTERNAL_HORIZON_DAY,
    MODEL_CONFIG_PATH,
    MULTICLASS_CLASS_MAPPING,
    MULTICLASS_MODEL_PATH,
)
from standalone_oulad_demo.inference import (  # noqa: E402
    InputValidationError,
    StandaloneOuladPredictor,
    validate_manual_inputs,
)

VALID_SAMPLE = {
    "age_band": "0-35",
    "num_of_prev_attempts": "0",
    "studied_credits": "60",
    "assess_due_count_by_cutoff": "2",
    "assess_submitted_count": "2",
    "assess_mean_score": "76.5",
    "assess_latest_score": "83",
    "vle_total_clicks": "320",
    "vle_active_days": "18",
    "vle_recent_clicks_14d": "55",
}


@pytest.fixture(scope="module")
def predictor() -> StandaloneOuladPredictor:
    p = StandaloneOuladPredictor()
    p.load()
    return p


def test_models_load_and_match_metadata(predictor: StandaloneOuladPredictor) -> None:
    feat_meta = json.loads(FEATURE_METADATA_PATH.read_text(encoding="utf-8"))
    cfg_meta = json.loads(MODEL_CONFIG_PATH.read_text(encoding="utf-8"))

    assert predictor.loaded is True
    assert len(predictor.feature_names) == 57
    assert predictor.feature_names == list(feat_meta["all_features"])
    assert predictor.binary_classes == [0, 1]
    assert predictor.multiclass_classes == [0, 1, 2, 3]
    assert INTERNAL_HORIZON_DAY == 120
    assert BINARY_CLASS_MAPPING == {0: "Pass or Distinction", 1: "Fail or Withdrawn"}
    for label, idx in cfg_meta["multiclass_label_encoding"].items():
        assert MULTICLASS_CLASS_MAPPING[int(idx)] == label


def test_no_unsupported_attendance_feature(predictor: StandaloneOuladPredictor) -> None:
    for feat in predictor.feature_names:
        assert "attendance" not in feat.lower()
    for spec in CORE_FIELD_SPECS:
        assert "attendance" not in spec.model_feature.lower()
        assert "attendance" not in spec.excel_header.lower()


def test_valid_inference_and_reproducibility(predictor: StandaloneOuladPredictor) -> None:
    r1 = predictor.predict(VALID_SAMPLE)
    r2 = predictor.predict(VALID_SAMPLE)

    assert r1.risk_class_id in (0, 1)
    assert r1.final_result_class_id in (0, 1, 2, 3)
    assert r1.probabilities_calibrated is False
    assert abs(sum(r1.risk_class_probabilities.values()) - 1.0) < 1e-3
    assert abs(sum(r1.final_result_probabilities.values()) - 1.0) < 1e-3
    assert r1.data_completeness == "partial_core_oulad"
    assert r1.risk_probability_positive == r2.risk_probability_positive
    assert r1.final_result_probabilities == r2.final_result_probabilities


def test_matches_raw_pipeline_directly(predictor: StandaloneOuladPredictor) -> None:
    clean_core, errors = validate_manual_inputs(VALID_SAMPLE, horizon_day=INTERNAL_HORIZON_DAY)
    assert errors == []

    row, _, _ = derive_and_assemble_features(
        clean_core, checkpoint_day=INTERNAL_HORIZON_DAY, all_model_features=predictor.feature_names
    )
    X_df = pd.DataFrame([row], columns=predictor.feature_names)
    for col in predictor.numeric_features:
        X_df[col] = pd.to_numeric(X_df[col], errors="coerce")
    for col in predictor.categorical_features:
        X_df[col] = X_df[col].apply(lambda v: np.nan if v is None else str(v))

    raw_bin = joblib.load(BINARY_MODEL_PATH)
    raw_mc = joblib.load(MULTICLASS_MODEL_PATH)
    res = predictor.predict(VALID_SAMPLE)

    assert res.risk_class_id == int(raw_bin.predict(X_df)[0])
    assert abs(res.risk_probability_positive - float(raw_bin.predict_proba(X_df)[0, 1])) < 1e-5
    assert res.final_result_class_id == int(raw_mc.predict(X_df)[0])
    raw_mc_probs = raw_mc.predict_proba(X_df)[0]
    for i, cls_int in enumerate(predictor.multiclass_classes):
        lbl = MULTICLASS_CLASS_MAPPING[cls_int]
        assert abs(res.final_result_probabilities[lbl] - float(raw_mc_probs[i])) < 1e-5


def test_missing_required_and_invalid_inputs_rejected(predictor: StandaloneOuladPredictor) -> None:
    with pytest.raises(InputValidationError) as exc_info:
        predictor.predict({})
    for label in ("Previous Attempts", "Credits Enrolled", "Assessments Due", "Assessments Submitted"):
        assert label in str(exc_info.value)

    bad = dict(VALID_SAMPLE)
    bad["age_band"] = "18-22"
    bad["assess_mean_score"] = "150"
    bad["num_of_prev_attempts"] = "two"
    with pytest.raises(InputValidationError) as exc_bad:
        predictor.predict(bad)
    assert "Age Group" in str(exc_bad.value)
    assert "Average Assessment Score" in str(exc_bad.value)
    assert "Previous Attempts" in str(exc_bad.value)

    contra = dict(VALID_SAMPLE)
    contra["vle_first_click_day"] = "20"
    contra["vle_last_click_day"] = "10"
    contra["assess_min_score"] = "90"
    contra["assess_max_score"] = "50"
    with pytest.raises(InputValidationError) as exc_c:
        predictor.predict(contra)
    assert "First Activity Day" in str(exc_c.value)
    assert "Lowest Assessment Score" in str(exc_c.value)


def test_blank_optional_vle_remains_missing_not_zero(predictor: StandaloneOuladPredictor) -> None:
    minimal = {
        "num_of_prev_attempts": "0",
        "studied_credits": "60",
        "assess_due_count_by_cutoff": "2",
        "assess_submitted_count": "1",
    }
    res = predictor.predict(minimal)
    assert res.data_completeness == "limited_missing_vle"
    assert "vle_total_clicks" in res.imputed_features
    assert "vle_active_days" in res.imputed_features
    assert "vle_clicks_forumng" in res.imputed_features


def test_standalone_has_no_original_repo_or_web_imports() -> None:
    gui_src = (ROOT / "standalone_oulad_demo" / "gui.py").read_text(encoding="utf-8")
    for forbidden in ("Day 28", "Day 60", "Day 90", "Day 120", "checkpoint_day"):
        assert forbidden not in gui_src

    py_files = [
        ROOT / "demo.py",
        *(ROOT / "standalone_oulad_demo").glob("*.py"),
        *(ROOT / "src").glob("*.py"),
    ]
    banned_pkgs = {"fastapi", "sqlite3", "uvicorn", "sqlalchemy", "app", "backend"}
    for py_file in py_files:
        text = py_file.read_text(encoding="utf-8")
        assert "I:\\FYP26_27" not in text, f"Hardcoded original repo path found in {py_file}"
        if py_file.parent.name != "src":
            assert "backend/models" not in text, f"Original repo path reference found in {py_file}"
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in banned_pkgs
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in banned_pkgs
