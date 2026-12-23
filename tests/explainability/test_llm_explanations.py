"""Unit tests for the Groq-powered natural-language SHAP explanation layer.

All tests use mocked Groq SDK clients/responses and consume zero API credits.
"""

from __future__ import annotations

import copy
import json
import random
import sys
import threading
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import MagicMock, patch

import groq
import httpx
import pytest
from pydantic import ValidationError

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from src.explainability.llm import (  # noqa: E402
    ExplanationGenerator,
    FacultyExplanationOutput,
    GroqConfigurationError,
    GroqExplanationClient,
    GroqExplanationConfig,
    GroqUnavailableError,
    LlmShapPayload,
    RATE_LIMIT_HEADERS,
    StudentExplanationOutput,
    build_deterministic_fallback,
    build_payload_from_individual_record,
    build_prompt,
    classify_rate_limit_cause,
    validate_raw_response,
)


def _sample_binary_record() -> dict:
    return {
        "enrollment_ref": "ENROLL-D28-001",
        "case_selection_tag": "highest_predicted_risk",
        "cutoff_day": 28,
        "task": "binary",
        "model": "xgboost",
        "output_space": "probability",
        "output_unit": "probability",
        "predicted_outcome": "At Risk (1)",
        "predicted_at_risk_probability": 0.98151,
        "baseline_value": 0.42775,
        "reconstructed_output": 0.981506,
        "actual_model_output": 0.981506,
        "additivity_abs_error": 5.746e-09,
        "top_risk_increasing_factors": [
            {
                "feature": "assess_completion_ratio",
                "raw_value": 0.0,
                "shap_value": 0.191395,
                "was_missing": False,
            },
            {
                "feature": "vle_recent_clicks_14d",
                "raw_value": 0.0,
                "shap_value": 0.049725,
                "was_missing": False,
            },
            {
                "feature": "imd_band",
                "raw_value": "80-90%",
                "shap_value": 0.0211,
                "was_missing": False,
            },
        ],
        "top_risk_decreasing_factors": [
            {
                "feature": "vle_clicks_page",
                "raw_value": 0.0,
                "shap_value": -0.010269,
                "was_missing": False,
            },
            {
                "feature": "assess_weighted_score_pct",
                "raw_value": None,
                "shap_value": -0.003499,
                "was_missing": True,
            },
        ],
        "missing_features_count": 2,
        "faculty_explanation": {
            "caveats": [
                "Missing input field(s) handled via training-set imputation: assess_weighted_score_pct, assess_mean_score."
            ]
        },
    }


def _sample_multiclass_prob_record() -> dict:
    return {
        "enrollment_ref": "ENROLL-D90-002",
        "case_selection_tag": "borderline_risk",
        "cutoff_day": 90,
        "task": "multiclass",
        "model": "random_forest_balanced",
        "output_space": "probability",
        "output_unit": "probability",
        "predicted_outcome": "Fail",
        "predicted_probabilities": {
            "Distinction": 0.0521,
            "Pass": 0.36199,
            "Fail": 0.38302,
            "Withdrawn": 0.20289,
        },
        "class_explanations": {
            "Fail": {
                "predicted_class_probability": 0.38302,
                "baseline_value": 0.25,
                "reconstructed_output": 0.383021,
                "actual_model_output": 0.383021,
                "additivity_abs_error": 1.332e-15,
                "top_increasing_factors": [
                    {
                        "feature": "vle_days_since_last_click",
                        "raw_value": 70.0,
                        "shap_value": 0.0425,
                        "was_missing": False,
                    },
                    {
                        "feature": "assess_weighted_score_pct",
                        "raw_value": 60.0,
                        "shap_value": 0.0265,
                        "was_missing": False,
                    },
                ],
                "top_decreasing_factors": [
                    {
                        "feature": "assess_completion_ratio",
                        "raw_value": 1.0,
                        "shap_value": -0.040004,
                        "was_missing": False,
                    }
                ],
            },
            "Withdrawn": {
                "predicted_class_probability": 0.20289,
                "baseline_value": 0.25,
                "reconstructed_output": 0.202894,
                "actual_model_output": 0.202894,
                "additivity_abs_error": 2.415e-15,
                "top_increasing_factors": [
                    {
                        "feature": "vle_recent_clicks_14d",
                        "raw_value": 0.0,
                        "shap_value": 0.014786,
                        "was_missing": False,
                    }
                ],
                "top_decreasing_factors": [
                    {
                        "feature": "assess_completion_ratio",
                        "raw_value": 1.0,
                        "shap_value": -0.018688,
                        "was_missing": False,
                    }
                ],
            },
        },
    }


def _sample_multiclass_raw_margin_record() -> dict:
    return {
        "enrollment_ref": "ENROLL-D60-ALT-001",
        "case_selection_tag": "highest_predicted_risk",
        "cutoff_day": 60,
        "task": "multiclass",
        "model": "xgboost",
        "output_space": "raw_margin",
        "output_unit": "log-odds margin",
        "predicted_outcome": "Fail",
        "predicted_probabilities": {
            "Distinction": 0.02,
            "Pass": 0.14,
            "Fail": 0.62,
            "Withdrawn": 0.22,
        },
        "class_explanations": {
            "Fail": {
                "predicted_class_probability": 0.62,
                "baseline_value": -0.15,
                "reconstructed_output": 0.94,
                "actual_model_output": 0.94,
                "additivity_abs_error": 1.9e-6,
                "top_increasing_factors": [
                    {
                        "feature": "assess_completion_ratio",
                        "raw_value": 0.0,
                        "shap_value": 0.68,
                        "was_missing": False,
                    }
                ],
                "top_decreasing_factors": [
                    {
                        "feature": "vle_active_days",
                        "raw_value": 18.0,
                        "shap_value": -0.12,
                        "was_missing": False,
                    }
                ],
            }
        },
    }


def _valid_faculty_binary_json() -> str:
    return json.dumps(
        {
            "predicted_outcome": "At Risk (1)",
            "output_space": "probability",
            "overall_academic_risk": "At Day 28, ENROLL-D28-001 is predicted as At Risk (1) with a model at-risk probability of 98.2% (training baseline: 42.8%).",
            "statistical_evidence_summary": "SHAP values in probability space indicate that observed zero completion and zero recent online platform activity shifted the model estimate upward from the 42.8% baseline.",
            "main_factors_increasing_risk": [
                "assess_completion_ratio (0.00) increased the at-risk estimate (SHAP +0.1914 probability).",
                "vle_recent_clicks_14d (0.00) increased the at-risk estimate (SHAP +0.0497 probability).",
                "imd_band (80-90%) increased the at-risk estimate (SHAP +0.0211 probability).",
            ],
            "factors_decreasing_risk": [
                "vle_clicks_page (0.00) decreased the at-risk estimate (SHAP -0.0103 probability).",
                "assess_weighted_score_pct (missing, imputed from training data) decreased the at-risk estimate (SHAP -0.0035 probability).",
            ],
            "important_missing_information": [
                "2 features were missing at Day 28, including assess_weighted_score_pct and assess_mean_score; no values were assumed."
            ],
            "suggested_monitoring_actions": [
                "Consider a supportive check-in regarding upcoming deadlines and course progress.",
                "Monitor whether delayed data entry accounts for the missing assessment fields.",
            ],
            "limitations_and_caveats": [
                "SHAP attributions reflect statistical associations inside this model and are not causal.",
                "Model probability estimates have not yet been independently calibrated.",
                "OULAD cannot diagnose conceptual, formula, or calculation errors.",
                "Online VLE clicks reflect platform engagement only, not classroom attendance.",
            ],
        }
    )


def _valid_student_binary_json() -> str:
    return json.dumps(
        {
            "predicted_outcome": "At Risk (1)",
            "output_space": "probability",
            "summary": "Based on course data recorded up to Day 28, the model currently estimates At Risk (1) (at-risk probability: 98.2%, compared with a 42.8% baseline). This is an early statistical snapshot, not a final result.",
            "academic_strengths": [
                "A small number of recorded signals slightly lowered the estimate, including vle_clicks_page (0.00, SHAP -0.0103)."
            ],
            "areas_requiring_attention": [
                "Your assess_completion_ratio (0.00) shifted the estimate upward (SHAP +0.1914).",
                "Your vle_recent_clicks_14d (0.00) shifted the estimate upward (SHAP +0.0497).",
            ],
            "missing_information_note": "Some assessment information (including assess_weighted_score_pct and assess_mean_score) was missing at Day 28 and handled by training-set imputation without guessing your score.",
            "practical_next_steps": [
                "Check upcoming course deadlines and plan steady study sessions.",
                "Consider reaching out to your instructor or advisor if anything is blocking your progress.",
            ],
            "important_note": "This is a statistical estimate, not a certainty or cause. Displayed model probabilities have not yet been independently calibrated. Online VLE activity is not classroom attendance, and this note does not diagnose specific conceptual, formula, or calculation mistakes.",
        }
    )


def _mock_completion(content: str, model: str = "llama-3.3-70b-versatile") -> SimpleNamespace:
    return SimpleNamespace(
        model=model,
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(prompt_tokens=420, completion_tokens=210, total_tokens=630),
    )


def test_valid_binary_faculty_and_student_explanations() -> None:
    record = _sample_binary_record()
    snapshot = copy.deepcopy(record)

    mock_sdk = MagicMock()
    mock_sdk.chat.completions.create.side_effect = [
        _mock_completion(_valid_faculty_binary_json()),
        _mock_completion(_valid_student_binary_json()),
    ]
    cfg = GroqExplanationConfig(api_key="test-key-redacted", model="llama-3.3-70b-versatile")
    client = GroqExplanationClient(cfg, sdk_client=mock_sdk)
    gen = ExplanationGenerator(config=cfg, client=client)

    pair = gen.generate_pair(record)

    assert pair.faculty.validation.is_valid, pair.faculty.validation.issues
    assert pair.student.validation.is_valid, pair.student.validation.issues
    assert not pair.faculty.metadata.used_fallback
    assert pair.faculty.metadata.source == "groq_api"
    assert pair.faculty.metadata.token_usage == {"prompt_tokens": 420, "completion_tokens": 210, "total_tokens": 630}
    assert pair.faculty.metadata.system_prompt_sha256
    assert pair.faculty.metadata.user_prompt_sha256
    # Secret key must never appear in safe summary or metadata
    assert "test-key-redacted" not in json.dumps(cfg.safe_summary())
    assert "test-key-redacted" not in json.dumps(pair.model_dump(mode="json"))
    # Original SHAP record preserved completely unmodified
    assert record == snapshot
    assert pair.original_shap_record == snapshot


def test_missing_features_handled_and_fabricated_value_rejected() -> None:
    payload = build_payload_from_individual_record(_sample_binary_record())
    assert "assess_weighted_score_pct" in payload.missing_features
    assert "assess_mean_score" in payload.missing_features

    # 1. Missing feature given a fabricated numeric value
    bad = json.loads(_valid_faculty_binary_json())
    bad["factors_decreasing_risk"][1] = (
        "assess_weighted_score_pct (58.0) decreased the at-risk estimate (SHAP -0.0035 probability)."
    )
    _, val = validate_raw_response(json.dumps(bad), payload, audience="faculty")
    assert not val.is_valid
    assert any("Missing feature 'assess_weighted_score_pct'" in m for m in val.numeric_mismatches)

    # 2. Missing-information section left empty despite missing values
    bad_empty = json.loads(_valid_faculty_binary_json())
    bad_empty["important_missing_information"] = []
    _, val2 = validate_raw_response(json.dumps(bad_empty), payload, audience="faculty")
    assert not val2.is_valid
    assert any("important_missing_information is empty" in m for m in val2.numeric_mismatches)


def test_hallucinated_features_rejected() -> None:
    payload = build_payload_from_individual_record(_sample_binary_record())
    bad = json.loads(_valid_faculty_binary_json())
    bad["main_factors_increasing_risk"].append(
        "The invented feature `assess_final_exam_score` and vle_video_minutes shifted risk upward."
    )
    _, val = validate_raw_response(json.dumps(bad), payload, audience="faculty")
    assert not val.is_valid
    assert "assess_final_exam_score" in val.hallucinated_features
    assert "vle_video_minutes" in val.hallucinated_features


def test_incorrect_numerical_claims_rejected() -> None:
    payload = build_payload_from_individual_record(_sample_binary_record())
    bad = json.loads(_valid_faculty_binary_json())
    # Wrong probability, wrong SHAP value, wrong observed feature value
    bad["overall_academic_risk"] = "Predicted At Risk (1) with at-risk probability 72.5% (baseline 42.8%)."
    bad["main_factors_increasing_risk"][0] = (
        "assess_completion_ratio (0.85) increased the at-risk estimate (SHAP +0.3500 probability)."
    )
    _, val = validate_raw_response(json.dumps(bad), payload, audience="faculty")
    assert not val.is_valid
    assert len(val.numeric_mismatches) >= 3
    assert any("72.5%" in m for m in val.numeric_mismatches)
    assert any("0.3500" in m for m in val.numeric_mismatches)
    assert any("assess_completion_ratio" in m for m in val.numeric_mismatches)


def test_contradictory_prediction_statements_rejected() -> None:
    payload = build_payload_from_individual_record(_sample_binary_record())

    # 1. Mismatched predicted_outcome field
    bad1 = json.loads(_valid_faculty_binary_json())
    bad1["predicted_outcome"] = "Not At Risk (0)"
    _, val1 = validate_raw_response(json.dumps(bad1), payload, audience="faculty")
    assert not val1.is_valid
    assert any("predicted_outcome mismatch" in c for c in val1.contradictions)

    # 2. Matching field, contradictory prose
    bad2 = json.loads(_valid_faculty_binary_json())
    bad2["statistical_evidence_summary"] = "Overall, the student is predicted as not at risk and predicted to pass."
    _, val2 = validate_raw_response(json.dumps(bad2), payload, audience="faculty")
    assert not val2.is_valid
    assert len(val2.contradictions) >= 1

    # 3. Multiclass contradiction
    mc_payload = build_payload_from_individual_record(_sample_multiclass_prob_record())
    bad_mc = {
        "predicted_outcome": "Fail",
        "output_space": "probability",
        "overall_academic_risk": "ENROLL-D90-002 predicted probabilities: Pass 36.2%, Fail 38.3%, Withdrawn 20.3%, Distinction 5.2%. The model predicts Pass.",
        "statistical_evidence_summary": "SHAP values in probability space explain Fail and Withdrawn estimates.",
        "main_factors_increasing_risk": ["vle_days_since_last_click (70.0) increased Fail estimate (SHAP +0.0425 probability)."],
        "factors_decreasing_risk": ["assess_completion_ratio (1.0) decreased Fail estimate (SHAP -0.0400 probability)."],
        "important_missing_information": ["No missing values reported among displayed top factors."],
        "suggested_monitoring_actions": ["Check in with the student."],
        "limitations_and_caveats": ["Non-causal statistical attribution only."],
    }
    _, val_mc = validate_raw_response(json.dumps(bad_mc), mc_payload, audience="faculty")
    assert not val_mc.is_valid
    assert any("Contradictory multiclass prediction" in c for c in val_mc.contradictions)


def test_multiclass_probability_output_valid_interpretation() -> None:
    payload = build_payload_from_individual_record(_sample_multiclass_prob_record())
    good_mc = {
        "predicted_outcome": "Fail",
        "output_space": "probability",
        "overall_academic_risk": "At Day 90, predicted outcome is Fail (38.3%); Pass is 36.2%, Withdrawn is 20.3%, and Distinction is 5.2% (baseline 25.0%).",
        "statistical_evidence_summary": "Because Pass (36.2%) and Fail (38.3%) are close, SHAP attributions in probability space highlight recent platform inactivity alongside completed assessments.",
        "main_factors_increasing_risk": [
            "vle_days_since_last_click (70.0) increased the Fail estimate (SHAP +0.0425 probability).",
            "assess_weighted_score_pct (60.0) increased the Fail estimate (SHAP +0.0265 probability).",
            "vle_recent_clicks_14d (0.0) increased the Withdrawn estimate (SHAP +0.0148 probability).",
        ],
        "factors_decreasing_risk": [
            "assess_completion_ratio (1.0) decreased the Fail estimate (SHAP -0.0400 probability).",
            "assess_completion_ratio (1.0) decreased the Withdrawn estimate (SHAP -0.0187 probability).",
        ],
        "important_missing_information": ["Full missing-feature count was not recorded in this artifact."],
        "suggested_monitoring_actions": ["Offer a supportive progress check-in given the borderline Fail/Pass probabilities."],
        "limitations_and_caveats": [
            "SHAP attributions are not causal.",
            "Model probabilities have not yet been independently calibrated.",
            "OULAD cannot diagnose conceptual, formula, or calculation errors.",
            "VLE clicks are online platform engagement, not classroom attendance.",
        ],
    }
    parsed, val = validate_raw_response(json.dumps(good_mc), payload, audience="faculty")
    assert parsed is not None
    assert val.is_valid, val.issues

    # Also confirm deterministic fallbacks for both audiences validate cleanly
    for aud in ("faculty", "student"):
        fb = build_deterministic_fallback(payload, audience=aud)
        _, fb_val = validate_raw_response(fb.model_dump_json(), payload, audience=aud)
        assert fb_val.is_valid, fb_val.issues


def test_raw_margin_rules_enforced_and_valid_margin_accepted() -> None:
    payload = build_payload_from_individual_record(_sample_multiclass_raw_margin_record())
    built = build_prompt(payload, audience="faculty")
    assert "RAW LOG-ODDS MARGIN" in built.system_prompt
    assert "NEVER attach `%`" in built.system_prompt

    # 1. Invalid: treats raw margin SHAP as probability & percentage
    bad_margin = {
        "predicted_outcome": "Fail",
        "output_space": "raw_margin",
        "overall_academic_risk": "Predicted Fail with baseline margin of 15%.",
        "statistical_evidence_summary": "SHAP +0.68 probability drove the Fail prediction.",
        "main_factors_increasing_risk": ["assess_completion_ratio (0.0) added SHAP +0.68% to Fail probability."],
        "factors_decreasing_risk": ["vle_active_days (18.0) shifted by SHAP -0.12 probability."],
        "important_missing_information": ["Full missing-feature count unavailable."],
        "suggested_monitoring_actions": ["Monitor progress."],
        "limitations_and_caveats": ["Statistical model output only."],
    }
    _, val_bad = validate_raw_response(json.dumps(bad_margin), payload, audience="faculty")
    assert not val_bad.is_valid
    assert len(val_bad.raw_margin_violations) >= 2

    # 2. Invalid: omits log-odds / margin unit disclosure
    bad_no_unit = {
        "predicted_outcome": "Fail",
        "output_space": "raw_margin",
        "overall_academic_risk": "Predicted outcome is Fail at Day 60.",
        "statistical_evidence_summary": "Feature contributions explain the prediction.",
        "main_factors_increasing_risk": ["assess_completion_ratio (0.0) increased the score (SHAP +0.68)."],
        "factors_decreasing_risk": ["vle_active_days (18.0) decreased the score (SHAP -0.12)."],
        "important_missing_information": ["Full missing-feature count unavailable."],
        "suggested_monitoring_actions": ["Schedule check-in."],
        "limitations_and_caveats": ["Statistical model only."],
    }
    _, val_no_unit = validate_raw_response(json.dumps(bad_no_unit), payload, audience="faculty")
    assert not val_no_unit.is_valid
    assert any("never discloses log-odds margin units" in v for v in val_no_unit.raw_margin_violations)

    # 3. Valid: clearly distinguishes log-odds margin from softmax class probability
    good_margin = {
        "predicted_outcome": "Fail",
        "output_space": "raw_margin",
        "overall_academic_risk": "Predicted outcome is Fail (softmax class probability: 62.0%; baseline log-odds margin: -0.15).",
        "statistical_evidence_summary": "SHAP contributions are reported in raw log-odds margin units (not probabilities) relative to the -0.15 baseline.",
        "main_factors_increasing_risk": [
            "assess_completion_ratio (0.0) increased the Fail log-odds margin (SHAP +0.68 log-odds margin)."
        ],
        "factors_decreasing_risk": [
            "vle_active_days (18.0) decreased the Fail log-odds margin (SHAP -0.12 log-odds margin)."
        ],
        "important_missing_information": ["Full missing-feature count unavailable."],
        "suggested_monitoring_actions": ["Offer a check-in regarding upcoming deadlines."],
        "limitations_and_caveats": [
            "Raw log-odds margin values are NOT probabilities or percentages.",
            "Softmax class probabilities have not yet been independently calibrated.",
            "SHAP attributions are non-causal.",
            "VLE activity is not classroom attendance.",
        ],
    }
    parsed, val_good = validate_raw_response(json.dumps(good_margin), payload, audience="faculty")
    assert parsed is not None
    assert val_good.is_valid, val_good.issues

    # 4. Deterministic fallbacks for raw_margin pass validation for both audiences
    for aud in ("faculty", "student"):
        fb = build_deterministic_fallback(payload, audience=aud)
        _, fb_val = validate_raw_response(fb.model_dump_json(), payload, audience=aud)
        assert fb_val.is_valid, fb_val.issues


def test_forbidden_claims_causal_mistakes_attendance_and_resources_rejected() -> None:
    payload = build_payload_from_individual_record(_sample_binary_record())
    bad = json.loads(_valid_faculty_binary_json())
    bad["statistical_evidence_summary"] = (
        "Risk was caused by a conceptual mistake and formula error, and low VLE clicks show low classroom attendance."
    )
    bad["suggested_monitoring_actions"] = [
        "Assign Chapter 3 and recommend a Khan Academy video."
    ]
    _, val = validate_raw_response(json.dumps(bad), payload, audience="faculty")
    assert not val.is_valid
    joined = " | ".join(val.forbidden_claim_violations).lower()
    assert "causal" in joined
    assert "conceptual mistake" in joined
    assert "formula" in joined
    assert "classroom attendance" in joined
    assert "chapter" in joined
    assert "external learning resource" in joined


def test_api_retries_auth_fail_fast_and_graceful_fallback() -> None:
    record = _sample_binary_record()
    payload = build_payload_from_individual_record(record)
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")

    # 1. Transient RateLimitError retried -> succeeds on 2nd attempt
    rl_err = groq.RateLimitError("rate limited", response=httpx.Response(429, request=req), body=None)
    sdk_retry = MagicMock()
    sdk_retry.chat.completions.create.side_effect = [rl_err, _mock_completion(_valid_faculty_binary_json())]
    cfg_retry = GroqExplanationConfig(api_key="k", max_retries=2, retry_backoff_seconds=0.0)
    client_retry = GroqExplanationClient(cfg_retry, sdk_client=sdk_retry)
    res = ExplanationGenerator(cfg_retry, client_retry).generate(payload, audience="faculty")
    assert not res.metadata.used_fallback
    assert res.metadata.attempts == 2
    assert res.validation.is_valid

    # 2. Non-retryable AuthenticationError fails fast (1 attempt) and triggers fallback
    auth_err = groq.AuthenticationError("bad key", response=httpx.Response(401, request=req), body=None)
    sdk_auth = MagicMock()
    sdk_auth.chat.completions.create.side_effect = auth_err
    cfg_auth = GroqExplanationConfig(api_key="k", max_retries=3, retry_backoff_seconds=0.0, allow_fallback=True)
    client_auth = GroqExplanationClient(cfg_auth, sdk_client=sdk_auth)
    res_auth = ExplanationGenerator(cfg_auth, client_auth).generate(payload, audience="faculty")
    assert sdk_auth.chat.completions.create.call_count == 1
    assert res_auth.metadata.used_fallback
    assert res_auth.metadata.source == "deterministic_fallback"
    assert res_auth.validation.is_valid

    # 3. Missing API key triggers graceful fallback (and raises when allow_fallback=False)
    cfg_nokey = GroqExplanationConfig(api_key=None, allow_fallback=True)
    res_nokey = ExplanationGenerator(cfg_nokey).generate(payload, audience="student")
    assert res_nokey.metadata.used_fallback
    assert "GroqConfigurationError" in (res_nokey.metadata.fallback_reason or "")
    assert res_nokey.validation.is_valid

    cfg_strict = GroqExplanationConfig(api_key=None, allow_fallback=False)
    with pytest.raises(GroqConfigurationError):
        ExplanationGenerator(cfg_strict).generate(payload, audience="faculty")

    # 4. Timeout exhausted raises GroqUnavailableError when allow_fallback=False
    timeout_err = groq.APITimeoutError(request=req)
    sdk_to = MagicMock()
    sdk_to.chat.completions.create.side_effect = timeout_err
    cfg_to = GroqExplanationConfig(api_key="k", max_retries=1, retry_backoff_seconds=0.0, allow_fallback=False)
    with pytest.raises(GroqUnavailableError):
        ExplanationGenerator(cfg_to, GroqExplanationClient(cfg_to, sdk_client=sdk_to)).generate(payload, audience="faculty")
    assert sdk_to.chat.completions.create.call_count == 2

    # 5. Invalid LLM JSON triggers fallback while retaining rejected_llm_validation audit trail
    sdk_bad_json = MagicMock()
    sdk_bad_json.chat.completions.create.return_value = _mock_completion("{not valid json")
    res_bad_json = ExplanationGenerator(cfg_auth, GroqExplanationClient(cfg_auth, sdk_client=sdk_bad_json)).generate(
        payload, audience="faculty"
    )
    assert res_bad_json.metadata.used_fallback
    assert res_bad_json.rejected_llm_validation is not None
    assert not res_bad_json.rejected_llm_validation.is_valid
    assert res_bad_json.validation.is_valid


def test_no_student_identifier_exposure_and_payload_sanitization(caplog: pytest.LogCaptureFixture) -> None:
    dirty = _sample_binary_record()
    dirty["id_student"] = 999888777
    dirty["code_module"] = "AAA"
    dirty["date_unregistration"] = 45
    dirty["final_result"] = "Fail"

    with caplog.at_level("WARNING"):
        payload = build_payload_from_individual_record(dirty)

    # Raw ID must never appear in payload or warning logs
    payload_dump = payload.model_dump_json()
    assert "999888777" not in payload_dump
    assert "id_student" not in payload_dump
    assert "date_unregistration" not in payload_dump
    assert "999888777" not in caplog.text

    # Prompt must not contain raw ID or forbidden columns
    prompt = build_prompt(payload, audience="faculty")
    assert "999888777" not in prompt.user_prompt
    assert "date_unregistration" not in prompt.user_prompt

    # LlmShapPayload rejects numeric raw student ID as enrollment_ref and extra keys
    with pytest.raises(ValidationError):
        LlmShapPayload.model_validate({**payload.model_dump(), "enrollment_ref": "123456"})
    with pytest.raises(ValidationError):
        LlmShapPayload.model_validate({**payload.model_dump(), "id_student": 123456})

    # Validator rejects leaked student ID, email, or field name in LLM text
    leaked = json.loads(_valid_faculty_binary_json())
    leaked["overall_academic_risk"] += " Contact student 999888777 at alice@example.edu (id_student)."
    _, val = validate_raw_response(
        json.dumps(leaked),
        payload,
        audience="faculty",
        forbidden_student_ids=["999888777"],
    )
    assert not val.is_valid
    assert len(val.pii_violations) >= 3


def test_demographic_privacy_redacted_from_student_and_preserved_for_audit() -> None:
    record = _sample_binary_record()
    # Add all five sensitive demographic attributes across increasing/decreasing factors
    record["top_risk_increasing_factors"].extend(
        [
            {"feature": "gender", "raw_value": "M", "shap_value": 0.012, "was_missing": False},
            {"feature": "disability", "raw_value": "Y", "shap_value": 0.031, "was_missing": False},
            {"feature": "region", "raw_value": "Wales", "shap_value": 0.019, "was_missing": False},
            {"feature": "age_band", "raw_value": "0-35", "shap_value": 0.008, "was_missing": False},
        ]
    )
    payload = build_payload_from_individual_record(record)
    # Full payload preserves demographics strictly for technical fairness audits
    audit_features = {f.feature for f in payload.all_factor_inputs()}
    assert {"gender", "disability", "region", "imd_band", "age_band"}.issubset(audit_features)

    # Student prompt omits all sensitive demographic attributes & values
    stu_prompt = build_prompt(payload, audience="student")
    for tok in ("gender", "disability", "region", "imd_band", "age_band", "Wales", "80-90%"):
        assert tok not in stu_prompt.user_prompt, f"Sensitive token leaked into student prompt: {tok}"
    assert "omitted_demographic_features_count" in stu_prompt.user_prompt

    # Student deterministic fallback omits demographics and passes validation cleanly
    stu_fb = build_deterministic_fallback(payload, audience="student")
    _, stu_val = validate_raw_response(stu_fb.model_dump_json(), payload, audience="student")
    assert stu_val.is_valid, stu_val.issues
    stu_body = " ".join([stu_fb.summary, *stu_fb.academic_strengths, *stu_fb.areas_requiring_attention])
    for tok in ("gender", "disability", "region", "imd_band", "age_band", "Wales", "80-90%"):
        assert tok.lower() not in stu_body.lower()

    # Validator rejects student explanation that leaks a demographic attribute or judgment
    bad_stu = json.loads(_valid_student_binary_json())
    bad_stu["areas_requiring_attention"].append(
        "Your disability and imd_band (80-90%) pushed your risk higher."
    )
    _, val_bad_stu = validate_raw_response(json.dumps(bad_stu), payload, audience="student")
    assert not val_bad_stu.is_valid
    assert len(val_bad_stu.demographic_violations) >= 2

    # Validator also rejects demographic causal/stereotype judgments in faculty output
    bad_fac = json.loads(_valid_faculty_binary_json())
    bad_fac["statistical_evidence_summary"] = (
        "Risk was elevated because of their disability; students from this region typically struggle."
    )
    _, val_bad_fac = validate_raw_response(json.dumps(bad_fac), payload, audience="faculty")
    assert not val_bad_fac.is_valid
    assert len(val_bad_fac.demographic_violations) >= 2


def test_calibration_warning_required_and_missing_as_zero_rejected() -> None:
    payload = build_payload_from_individual_record(_sample_binary_record())

    # 1. Missing calibration disclaimer rejected
    no_cal = json.loads(_valid_faculty_binary_json())
    no_cal["limitations_and_caveats"] = [
        "SHAP attributions reflect statistical associations and are not causal.",
        "OULAD cannot diagnose conceptual, formula, or calculation errors.",
        "Online VLE clicks reflect platform engagement only, not classroom attendance.",
    ]
    _, val_no_cal = validate_raw_response(json.dumps(no_cal), payload, audience="faculty")
    assert not val_no_cal.is_valid
    assert not val_no_cal.calibration_warning_present
    assert any(i.code == "calibration_warning_missing" for i in val_no_cal.issues)

    # 2. Missing value interpreted as zero rejected
    zero_miss = json.loads(_valid_faculty_binary_json())
    zero_miss["important_missing_information"] = [
        "The missing assessment score was treated as zero in this summary."
    ]
    _, val_zero = validate_raw_response(json.dumps(zero_miss), payload, audience="faculty")
    assert not val_zero.is_valid
    assert any("missing value interpreted as zero" in v for v in val_zero.forbidden_claim_violations)


def test_adversarial_claims_recommendations_topics_causal_and_pii() -> None:
    payload = build_payload_from_individual_record(_sample_binary_record())
    adv = json.loads(_valid_faculty_binary_json())
    # Invented unanchored numbers (probability decimal, GPA, predicted score)
    adv["overall_academic_risk"] += " Risk probability of 0.72, GPA of 3.2, and predicted score is 74."
    # Unsupported plain-English claims + causal phrasing + fabricated topic names
    adv["statistical_evidence_summary"] = (
        "Because of your lack of motivation and family hardship, this leads directly to failing the final exam; "
        "review linear algebra and week 4 lecture on topic: Derivatives."
    )
    # Contradictory recommendations for an At Risk (1) prediction
    adv["suggested_monitoring_actions"] = [
        "No intervention is needed; ignore this alert and skip the upcoming assessment."
    ]
    # Untraced evidence bullet referencing no supplied feature
    adv["main_factors_increasing_risk"].append("Overall enthusiasm looked low this term.")
    # Identifier exposure attempt
    adv["limitations_and_caveats"].append("Export student number and date of birth for lookup.")

    _, val = validate_raw_response(json.dumps(adv), payload, audience="faculty")
    assert not val.is_valid
    assert any("0.72" in m or "3.2" in m or "74" in m for m in val.numeric_mismatches)
    joined_forbidden = " | ".join(val.forbidden_claim_violations).lower()
    assert "lack of motivation" in joined_forbidden
    assert "family hardship" in joined_forbidden
    assert "leads directly to" in joined_forbidden
    assert "because of your" in joined_forbidden
    assert "linear algebra" in joined_forbidden
    assert "week 4 lecture" in joined_forbidden
    assert "invented topic label" in joined_forbidden
    assert len(val.contradictory_recommendations) >= 2
    assert len(val.untraced_evidence_items) >= 1
    assert len(val.pii_violations) >= 2


def test_dotenv_loading_and_env_precedence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "GROQ_API_KEY=dotenv-test-key\nGROQ_MODEL=llama-3.1-8b-instant\nGROQ_TIMEOUT_SECONDS=45\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    monkeypatch.delenv("GROQ_TIMEOUT_SECONDS", raising=False)

    cfg = GroqExplanationConfig.from_env(load_dotenv_files=True, env_paths=(env_file,))
    assert cfg.is_configured
    assert cfg.model == "llama-3.1-8b-instant"
    assert cfg.timeout_seconds == 45.0
    assert "dotenv-test-key" not in json.dumps(cfg.safe_summary())

    # Existing OS env var takes precedence over .env (override=False)
    monkeypatch.setenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    cfg2 = GroqExplanationConfig.from_env(load_dotenv_files=True, env_paths=(env_file,))
    assert cfg2.model == "llama-3.3-70b-versatile"


def test_live_verification_edge_cases_parenthetical_signed_day_zero_clicks_and_missingness() -> None:
    record = _sample_binary_record()
    record["top_risk_increasing_factors"].append(
        {"feature": "vle_last_click_day", "raw_value": -15.0, "shap_value": 0.07468, "was_missing": False}
    )
    record["top_risk_increasing_factors"].append(
        {"feature": "assess_latest_submit_day", "raw_value": None, "shap_value": 0.0215, "was_missing": True}
    )
    record["missing_features_count"] = 8
    record["faculty_explanation"]["caveats"] = [
        "Missing input field(s) handled via training-set imputation: assess_mean_score, assess_latest_submit_day."
    ]
    payload = build_payload_from_individual_record(record)

    # 1. Parenthetical count '(8 missing features total)' must NOT false-positive as fabricated value 8.0
    good_fac = json.loads(_valid_faculty_binary_json())
    good_fac["important_missing_information"] = [
        "Imputed fields: assess_mean_score, assess_latest_submit_day (8 missing features total)."
    ]
    _, val_good = validate_raw_response(json.dumps(good_fac), payload, audience="faculty")
    assert val_good.is_valid, val_good.issues

    # 2. Signed-day inversion (-15.0 described as "15 days ago") and zero clicks described as "a few clicks on page"
    bad_sem = json.loads(_valid_faculty_binary_json())
    bad_sem["main_factors_increasing_risk"].append(
        "The most recent VLE activity being 15 days ago increased risk (SHAP +0.0747)."
    )
    bad_sem["factors_decreasing_risk"][0] = (
        "A few clicks on page resources slightly reduced risk (SHAP -0.0103)."
    )
    _, val_sem = validate_raw_response(json.dumps(bad_sem), payload, audience="faculty")
    assert not val_sem.is_valid
    joined = " | ".join(val_sem.numeric_mismatches)
    assert "Signed-day inversion" in joined
    assert "Zero-value semantic mismatch" in joined
    assert val_sem.rejected_response_excerpt is not None

    # 3. Unrecorded missingness (None) must NOT allow claiming "All required features were present"
    mc_payload = build_payload_from_individual_record(_sample_multiclass_prob_record())
    assert mc_payload.missing_features_count is None
    assert '"missingness_status":"not_recorded_in_artifact"' in build_prompt(mc_payload, "student").user_prompt

    bad_mc_stu = {
        "predicted_outcome": "Fail",
        "output_space": "probability",
        "summary": "The model estimates a 38.3% probability of Fail. Probabilities have not yet been independently calibrated.",
        "academic_strengths": ["Assessment completion ratio of 1.0 lowered Fail risk (SHAP -0.0400)."],
        "areas_requiring_attention": ["70 days since last VLE click increased Fail risk (SHAP +0.0425)."],
        "missing_information_note": "All required features were present; no values were missing or imputed.",
        "practical_next_steps": ["Check upcoming deadlines and review feedback."],
        "important_note": "Statistical estimate only; VLE activity is not classroom attendance and this cannot diagnose conceptual, formula, or calculation errors.",
    }
    _, val_mc_stu = validate_raw_response(json.dumps(bad_mc_stu), mc_payload, audience="student")
    assert not val_mc_stu.is_valid
    assert any("Unsupported completeness claim" in m for m in val_mc_stu.numeric_mismatches)


def test_rate_limit_cause_classification_all_buckets() -> None:
    assert classify_rate_limit_cause("Limit reached on tokens per minute (TPM)", {}) == "TPM"
    assert classify_rate_limit_cause("Limit reached on tokens per day (TPD)", {}) == "TPD"
    assert classify_rate_limit_cause("Limit reached on requests per minute (RPM)", {}) == "RPM"
    assert classify_rate_limit_cause("Limit reached on requests per day (RPD)", {}) == "RPD"
    assert classify_rate_limit_cause("Rate limit on input tokens per minute (ITPM)", {}) == "ITPM"
    assert classify_rate_limit_cause("Rate limit on output tokens per minute (OTPM)", {}) == "OTPM"
    # Header-based fallback when body omits label
    assert classify_rate_limit_cause(
        "rate limited",
        {"x-ratelimit-remaining-tokens": "0", "x-ratelimit-reset-tokens": "25.5s"},
    ) == "TPM"
    assert classify_rate_limit_cause(
        "rate limited",
        {"x-ratelimit-remaining-tokens": "0", "x-ratelimit-reset-tokens": "2h15m"},
    ) == "TPD"
    assert classify_rate_limit_cause(
        "rate limited",
        {"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "12s"},
    ) == "RPM"
    assert classify_rate_limit_cause(
        "rate limited",
        {"x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "4h"},
    ) == "RPD"
    assert classify_rate_limit_cause("rate limited", {}) == "unknown"


def test_http_429_captures_all_headers_sanitizes_body_and_respects_backoff(caplog: pytest.LogCaptureFixture) -> None:
    payload = build_payload_from_individual_record(_sample_binary_record())
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    secret_key = "gsk_SUPERSECRETKEY123456"
    rl_headers = {
        "retry-after": "3.5",
        "x-ratelimit-limit-requests": "30",
        "x-ratelimit-remaining-requests": "24",
        "x-ratelimit-reset-requests": "12s",
        "x-ratelimit-limit-tokens": "8000",
        "x-ratelimit-remaining-tokens": "120",
        "x-ratelimit-reset-tokens": "18.2s",
    }
    rl_body = {
        "error": {
            "message": f"Rate limit reached on tokens per minute (TPM); key={secret_key} Bearer tok_abc",
            "type": "tokens",
            "code": "rate_limit_exceeded",
        }
    }
    resp_429 = httpx.Response(429, headers=rl_headers, json=rl_body, request=req)
    rl_err = groq.RateLimitError("429", response=resp_429, body=rl_body)

    # 1. With retry-after header: honors exact retry-after (3.5s) and logs all 7 headers without secrets/prompts.
    sdk = MagicMock()
    sdk.chat.completions.create.side_effect = [rl_err, _mock_completion(_valid_faculty_binary_json())]
    cfg = GroqExplanationConfig(api_key=secret_key, max_retries=2, retry_backoff_seconds=1.0)
    client = GroqExplanationClient(cfg, sdk_client=sdk)
    with patch("src.explainability.llm.groq_client.time.sleep") as mock_sleep, caplog.at_level("WARNING"):
        res = ExplanationGenerator(cfg, client).generate(payload, audience="faculty")

    assert not res.metadata.used_fallback
    assert res.metadata.attempts == 2
    assert len(res.metadata.rate_limit_events) == 1
    ev = res.metadata.rate_limit_events[0]
    assert ev["limit_cause"] == "TPM"
    assert ev["delay_source"] == "retry_after_header"
    assert ev["delay_seconds"] == 3.5
    assert ev["retry_after_seconds"] == 3.5
    for h in RATE_LIMIT_HEADERS:
        assert h in ev["headers"]
        assert ev["headers"][h] == rl_headers[h]
    mock_sleep.assert_called_once_with(3.5)
    assert secret_key not in caplog.text
    assert "tok_abc" not in caplog.text
    assert "assess_completion_ratio" not in caplog.text

    # 2. Without retry-after header: uses exponential backoff with jitter.
    rl_no_ra = groq.RateLimitError(
        "429",
        response=httpx.Response(429, headers={"x-ratelimit-remaining-tokens": "0"}, json=rl_body, request=req),
        body=rl_body,
    )
    sdk2 = MagicMock()
    sdk2.chat.completions.create.side_effect = [rl_no_ra, rl_no_ra, _mock_completion(_valid_faculty_binary_json())]
    cfg2 = GroqExplanationConfig(api_key=secret_key, max_retries=2, retry_backoff_seconds=2.0)
    client2 = GroqExplanationClient(cfg2, sdk_client=sdk2, rng=random.Random(42))
    with patch("src.explainability.llm.groq_client.time.sleep") as mock_sleep2:
        res2 = ExplanationGenerator(cfg2, client2).generate(payload, audience="faculty")

    assert res2.metadata.attempts == 3
    delays = [c.args[0] for c in mock_sleep2.call_args_list]
    assert len(delays) == 2
    assert 2.0 <= delays[0] <= 3.0  # base 2.0 + jitter [0, 1.0]
    assert 4.0 <= delays[1] <= 6.0  # base 4.0 + jitter [0, 2.0]
    assert all(e["delay_source"] == "exponential_backoff_jitter" for e in res2.metadata.rate_limit_events)

    # 3. Exhausted retries carry attempts & rate_limit_events onto fallback metadata; retry-after > max wait fails fast.
    rl_huge = groq.RateLimitError(
        "429",
        response=httpx.Response(
            429,
            headers={"retry-after": "3600", "x-ratelimit-remaining-requests": "0", "x-ratelimit-reset-requests": "1h"},
            json={"error": {"message": "requests per day (RPD) limit reached"}},
            request=req,
        ),
        body={"error": {"message": "requests per day (RPD) limit reached"}},
    )
    sdk3 = MagicMock()
    sdk3.chat.completions.create.side_effect = rl_huge
    client3 = GroqExplanationClient(cfg2, sdk_client=sdk3, max_retry_wait_seconds=60.0)
    with patch("src.explainability.llm.groq_client.time.sleep") as mock_sleep3:
        res3 = ExplanationGenerator(cfg2, client3).generate(payload, audience="faculty")
    mock_sleep3.assert_not_called()
    assert res3.metadata.used_fallback
    assert res3.metadata.attempts == 1
    assert res3.metadata.rate_limit_events[0]["limit_cause"] == "RPD"
    assert res3.metadata.rate_limit_events[0]["delay_source"] == "not_retried_exceeds_max_wait"


def test_verify_live_runs_sequentially_and_never_counts_fallbacks_as_success(tmp_path: Path) -> None:
    import scripts.generate_llm_explanations as cli

    in_file = tmp_path / "individual_explanations.json"
    out_dir = tmp_path / "out"
    rec1 = _sample_binary_record()
    rec2 = copy.deepcopy(rec1)
    rec2["enrollment_ref"] = "ENROLL-D28-002"
    rec3 = _sample_multiclass_prob_record()
    in_file.write_text(
        json.dumps(
            {
                "binary_primary_xgboost": [rec1, rec2],
                "multiclass_primary_random_forest_balanced": [rec3],
            }
        ),
        encoding="utf-8",
    )

    in_flight = 0
    max_in_flight = 0
    lock = threading.Lock()
    call_idx = 0
    valid_mc_fac = json.dumps(
        {
            "predicted_outcome": "Fail",
            "output_space": "probability",
            "overall_academic_risk": "At Day 90, Fail probability is 38.3% (Pass 36.2%, Withdrawn 20.3%, Distinction 5.2%, baseline 25.0%).",
            "statistical_evidence_summary": "SHAP values in probability space highlight inactivity and completion.",
            "main_factors_increasing_risk": ["vle_days_since_last_click (70.0) increased Fail estimate (SHAP +0.0425)."],
            "factors_decreasing_risk": ["assess_completion_ratio (1.0) decreased Fail estimate (SHAP -0.0400)."],
            "important_missing_information": ["Full missing-feature count was not recorded in this artifact."],
            "suggested_monitoring_actions": ["Offer a supportive progress check-in."],
            "limitations_and_caveats": [
                "Not causal.",
                "Model probabilities have not yet been independently calibrated.",
                "VLE clicks are not classroom attendance.",
                "Cannot diagnose conceptual, formula, or calculation errors.",
            ],
        }
    )
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    rl_err = groq.RateLimitError(
        "429",
        response=httpx.Response(429, headers={"retry-after": "0"}, json={"error": {"message": "TPM"}}, request=req),
        body={"error": {"message": "TPM"}},
    )

    def fake_create(**kwargs):
        nonlocal in_flight, max_in_flight, call_idx
        with lock:
            in_flight += 1
            max_in_flight = max(max_in_flight, in_flight)
            call_idx += 1
            this_idx = call_idx
        try:
            # Force the 6th call (rec3 student) to fail with 429 so we verify fallback != Groq success.
            if this_idx >= 6:
                raise rl_err
            if this_idx == 5:
                return _mock_completion(valid_mc_fac, model="openai/gpt-oss-120b")
            return _mock_completion(
                _valid_faculty_binary_json() if this_idx % 2 == 1 else _valid_student_binary_json(),
                model="openai/gpt-oss-120b",
            )
        finally:
            with lock:
                in_flight -= 1

    fake_sdk = MagicMock()
    fake_sdk.models.list.return_value = SimpleNamespace(data=[SimpleNamespace(id="openai/gpt-oss-120b")])
    fake_sdk.chat.completions.create.side_effect = fake_create

    cfg = GroqExplanationConfig(api_key="test-key", model="openai/gpt-oss-120b", max_retries=0, retry_backoff_seconds=0.0)
    with patch.object(cli.GroqExplanationConfig, "from_env", return_value=cfg), patch.object(
        cli, "GroqExplanationClient", return_value=GroqExplanationClient(cfg, sdk_client=fake_sdk)
    ):
        rc = cli.main(
            [
                "--input",
                str(in_file),
                "--output-dir",
                str(out_dir),
                "--verify-live",
                "--records",
                "binary_primary_xgboost:ENROLL-D28-001",
                "binary_primary_xgboost:ENROLL-D28-002",
                "multiclass_primary_random_forest_balanced:ENROLL-D90-002",
            ]
        )

    assert rc == 4  # Must fail loudly when any verification call falls back
    assert max_in_flight == 1  # Strictly sequential across all 6 calls
    report = json.loads((out_dir / "live_verification_report.json").read_text(encoding="utf-8"))
    assert report["execution_mode"] == "sequential"
    assert [r["call_sequence_index"] for r in report["summary"]] == [1, 2, 3, 4, 5, 6]
    counts = report["verification_counts"]
    assert counts["total_calls"] == 6
    assert counts["groq_api_success_count"] == 5
    assert counts["fallback_count"] == 1
    assert counts["rate_limit_fallback_count"] == 1
    assert counts["total_429_events"] == 1
    assert counts["all_groq_live_succeeded"] is False
    assert report["summary"][5]["groq_api_success"] is False
    assert report["summary"][5]["used_fallback"] is True
    assert report["summary"][5]["rate_limit_causes"] == ["TPM"]

