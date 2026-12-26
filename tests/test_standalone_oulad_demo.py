"""Automated verification tests for the standalone OULAD Tkinter desktop demo."""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from standalone_oulad_demo.config import (  # noqa: E402
    BINARY_CLASS_MAPPING,
    FEATURE_METADATA_PATH,
    INTERNAL_HORIZON_DAY,
    MODEL_CONFIG_PATH,
    MULTICLASS_CLASS_MAPPING,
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

    # Confirm exact class label parity with model_config.json
    assert BINARY_CLASS_MAPPING == {0: "Pass or Distinction", 1: "Fail or Withdrawn"}
    for label, idx in cfg_meta["multiclass_label_encoding"].items():
        assert MULTICLASS_CLASS_MAPPING[int(idx)] == label


def test_no_unsupported_attendance_feature(predictor: StandaloneOuladPredictor) -> None:
    for feat in predictor.feature_names:
        assert "attendance" not in feat.lower()
    from oulad_schema import CORE_FIELD_SPECS  # type: ignore

    for spec in CORE_FIELD_SPECS:
        assert "attendance" not in spec.model_feature.lower()
        assert "attendance" not in spec.excel_header.lower()


def test_valid_inference_and_reproducibility(predictor: StandaloneOuladPredictor) -> None:
    r1 = predictor.predict(VALID_SAMPLE)
    r2 = predictor.predict(VALID_SAMPLE)

    assert r1.risk_class_id in (0, 1)
    assert r1.risk_label == BINARY_CLASS_MAPPING[r1.risk_class_id]
    assert r1.final_result_class_id in (0, 1, 2, 3)
    assert r1.final_result_label == MULTICLASS_CLASS_MAPPING[r1.final_result_class_id]
    assert r1.probabilities_calibrated is False
    assert r1.risk_class_probabilities is not None
    assert r1.final_result_probabilities is not None
    assert abs(sum(r1.risk_class_probabilities.values()) - 1.0) < 1e-3
    assert abs(sum(r1.final_result_probabilities.values()) - 1.0) < 1e-3
    assert r1.data_completeness == "partial_core_oulad"
    assert r1.risk_probability_positive == r2.risk_probability_positive
    assert r1.final_result_probabilities == r2.final_result_probabilities


def test_exact_parity_with_existing_oulad_service(predictor: StandaloneOuladPredictor) -> None:
    from app.services.oulad_prediction_service import oulad_prediction_service  # noqa: E402

    clean_core, errors = validate_manual_inputs(VALID_SAMPLE, horizon_day=INTERNAL_HORIZON_DAY)
    assert errors == []

    standalone_res = predictor.predict(VALID_SAMPLE)
    service_res = oulad_prediction_service.predict_records(
        [{"student_reference": "PARITY-CHECK", "core_values": clean_core}],
        checkpoint_day=INTERNAL_HORIZON_DAY,
    )[0]

    assert standalone_res.risk_class_id == service_res["risk_class"]
    assert abs(standalone_res.risk_probability_positive - service_res["risk_score"]) < 1e-6
    assert standalone_res.final_result_class_id == service_res["outcome_class"]
    assert standalone_res.final_result_probabilities == service_res["class_scores"]
    assert standalone_res.imputed_features == service_res["imputed_features"]


def test_missing_required_and_invalid_inputs_rejected(predictor: StandaloneOuladPredictor) -> None:
    # Missing required fields
    with pytest.raises(InputValidationError) as exc_info:
        predictor.predict({})
    msg = str(exc_info.value)
    assert "Previous Attempts" in msg
    assert "Credits Enrolled" in msg
    assert "Assessments Due" in msg
    assert "Assessments Submitted" in msg

    # Out-of-range & invalid category & non-numeric
    bad = dict(VALID_SAMPLE)
    bad["age_band"] = "18-22"
    bad["assess_mean_score"] = "150"
    bad["num_of_prev_attempts"] = "two"
    with pytest.raises(InputValidationError) as exc_bad:
        predictor.predict(bad)
    assert "Age Group" in str(exc_bad.value)
    assert "Average Assessment Score" in str(exc_bad.value)
    assert "Previous Attempts" in str(exc_bad.value)

    # Logical contradiction: first_click_day > last_click_day and min_score > max_score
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
    assert any("cannot replace online platform activity" in w for w in res.warnings)


def test_gui_has_no_horizon_selector_or_backend_imports() -> None:
    gui_src = (ROOT / "standalone_oulad_demo" / "gui.py").read_text(encoding="utf-8")
    for forbidden in ("Day 28", "Day 60", "Day 90", "Day 120", "checkpoint_day"):
        assert forbidden not in gui_src, f"GUI must not expose horizon text: {forbidden}"

    for py_file in (ROOT / "demo.py", *(ROOT / "standalone_oulad_demo").glob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in ("fastapi", "sqlite3", "uvicorn")
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in ("fastapi", "sqlite3", "uvicorn")

