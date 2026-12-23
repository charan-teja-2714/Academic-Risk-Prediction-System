"""Mocked unit tests for OpenRouter provider integration, abstraction, and comparison mode.

Zero real HTTP calls or API credits are consumed: all OpenRouter traffic uses httpx.MockTransport.
"""

from __future__ import annotations

import copy
import json
import random
import sys
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import scripts.generate_llm_explanations as cli  # noqa: E402
from src.explainability.llm import (  # noqa: E402
    ExplanationGenerator,
    GroqExplanationClient,
    GroqExplanationConfig,
    GroqProvider,
    OpenRouterExplanationConfig,
    OpenRouterProvider,
    ProviderConfigurationError,
    ProviderResponseError,
    ProviderUnavailableError,
    RATE_LIMIT_HEADERS,
    build_payload_from_individual_record,
    build_prompt,
    load_provider_config,
    resolve_provider_name,
)


def _sample_binary_record(ref: str = "ENROLL-D60-001") -> dict:
    return {
        "enrollment_ref": ref,
        "case_selection_tag": "highest_predicted_risk",
        "cutoff_day": 60,
        "task": "binary",
        "model": "xgboost",
        "output_space": "probability",
        "output_unit": "probability",
        "predicted_outcome": "At Risk (1)",
        "predicted_at_risk_probability": 0.99614,
        "baseline_value": 0.406,
        "reconstructed_output": 0.99614,
        "actual_model_output": 0.99614,
        "additivity_abs_error": 1.2e-8,
        "top_risk_increasing_factors": [
            {"feature": "assess_completion_ratio", "raw_value": 0.0, "shap_value": 0.2159, "was_missing": False},
            {"feature": "vle_recent_clicks_14d", "raw_value": 0.0, "shap_value": 0.054, "was_missing": False},
            {"feature": "imd_band", "raw_value": "60-70%", "shap_value": 0.011, "was_missing": False},
        ],
        "top_risk_decreasing_factors": [
            {"feature": "vle_clicks_homepage", "raw_value": 1.0, "shap_value": -0.012, "was_missing": False},
        ],
        "missing_features_count": 0,
        "faculty_explanation": {"caveats": []},
    }


def _sample_multiclass_record() -> dict:
    return {
        "enrollment_ref": "ENROLL-D90-002",
        "case_selection_tag": "borderline_risk",
        "cutoff_day": 90,
        "task": "multiclass",
        "model": "random_forest_balanced",
        "output_space": "probability",
        "output_unit": "probability",
        "predicted_outcome": "Fail",
        "predicted_probabilities": {"Distinction": 0.05, "Pass": 0.364, "Fail": 0.383, "Withdrawn": 0.203},
        "class_explanations": {
            "Fail": {
                "predicted_class_probability": 0.383,
                "baseline_value": 0.25,
                "reconstructed_output": 0.383,
                "actual_model_output": 0.383,
                "additivity_abs_error": 1e-15,
                "top_increasing_factors": [
                    {"feature": "vle_days_since_last_click", "raw_value": 70.0, "shap_value": 0.0425, "was_missing": False}
                ],
                "top_decreasing_factors": [
                    {"feature": "assess_completion_ratio", "raw_value": 1.0, "shap_value": -0.04, "was_missing": False}
                ],
            }
        },
    }


def _valid_faculty_json(ref: str = "ENROLL-D60-001") -> str:
    return json.dumps(
        {
            "predicted_outcome": "At Risk (1)",
            "output_space": "probability",
            "overall_academic_risk": f"At Day 60, {ref} is predicted as At Risk (1) (probability 99.6%, baseline 40.6%).",
            "statistical_evidence_summary": "SHAP values in probability space indicate zero completion and zero recent VLE clicks raised the model estimate.",
            "main_factors_increasing_risk": [
                "assess_completion_ratio (0.0) increased the at-risk estimate (SHAP +0.2159).",
                "vle_recent_clicks_14d (0.0) increased the at-risk estimate (SHAP +0.0540).",
            ],
            "factors_decreasing_risk": [
                "vle_clicks_homepage (1.0) decreased the at-risk estimate (SHAP -0.0120)."
            ],
            "important_missing_information": ["No missing values were reported at Day 60."],
            "suggested_monitoring_actions": ["Consider a supportive check-in on upcoming coursework progress."],
            "limitations_and_caveats": [
                "SHAP attributions are non-causal.",
                "Model probabilities have not yet been independently calibrated.",
                "VLE clicks reflect online platform engagement, not classroom attendance.",
                "OULAD cannot diagnose conceptual, formula, or calculation errors.",
            ],
        }
    )


def _valid_student_json() -> str:
    return json.dumps(
        {
            "predicted_outcome": "At Risk (1)",
            "output_space": "probability",
            "summary": "Up to Day 60, the model estimates At Risk (1) (estimated probability 99.6%, baseline 40.6%). This is a statistical snapshot, not a final result.",
            "academic_strengths": [
                "vle_clicks_homepage (1.0) slightly reduced the estimate (SHAP -0.0120)."
            ],
            "areas_requiring_attention": [
                "assess_completion_ratio (0.0) increased the estimate (SHAP +0.2159).",
                "vle_recent_clicks_14d (0.0) increased the estimate (SHAP +0.0540).",
            ],
            "missing_information_note": "No missing values were reported at Day 60.",
            "practical_next_steps": [
                "Check upcoming deadlines and reach out to your instructor or advisor if helpful."
            ],
            "important_note": "Statistical estimate only, not a guarantee or cause. Probabilities have not yet been independently calibrated. Online VLE activity is not classroom attendance, and this cannot diagnose conceptual, formula, or calculation errors.",
        }
    )


def _valid_mc_faculty_json() -> str:
    return json.dumps(
        {
            "predicted_outcome": "Fail",
            "output_space": "probability",
            "overall_academic_risk": "At Day 90, predicted outcome is Fail (38.3%; Pass 36.4%, Withdrawn 20.3%, Distinction 5.0%, baseline 25.0%).",
            "statistical_evidence_summary": "SHAP values in probability space explain Fail probability shifts.",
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


def _valid_mc_student_json() -> str:
    return json.dumps(
        {
            "predicted_outcome": "Fail",
            "output_space": "probability",
            "summary": "Up to Day 90, the model estimates Fail (38.3%, baseline 25.0%). This is an early statistical snapshot.",
            "academic_strengths": ["assess_completion_ratio (1.0) lowered Fail estimate (SHAP -0.0400)."],
            "areas_requiring_attention": ["vle_days_since_last_click (70.0) raised Fail estimate (SHAP +0.0425)."],
            "missing_information_note": "Full missing-feature count was not recorded in this artifact.",
            "practical_next_steps": ["Review upcoming course deadlines and check in with your advisor if helpful."],
            "important_note": "Statistical estimate only; probabilities have not yet been independently calibrated. VLE activity is not classroom attendance, and this cannot diagnose conceptual, formula, or calculation errors.",
        }
    )


def _or_ok_payload(content: str, returned_model: str = "vendor/example-model-v1") -> dict:
    return {
        "id": "gen-test-1",
        "model": returned_model,
        "choices": [{"index": 0, "message": {"role": "assistant", "content": content}}],
        "usage": {"prompt_tokens": 510, "completion_tokens": 240, "total_tokens": 750},
    }


def _make_or_cfg(**overrides) -> OpenRouterExplanationConfig:
    defaults = {
        "api_key": "sk-or-v1-TESTSECRET123456",
        "model": "vendor/test-model:free",
        "base_url": "https://openrouter.ai/api/v1",
        "timeout_seconds": 15.0,
        "max_retries": 2,
        "retry_backoff_seconds": 1.0,
        "max_retry_wait_seconds": 60.0,
        "temperature": 0.1,
        "max_tokens": 1500,
        "http_referer": "https://example.edu/academic-xai",
        "app_title": "Academic XAI Test",
    }
    defaults.update(overrides)
    return OpenRouterExplanationConfig(**defaults)


def test_openrouter_successful_completion_and_headers() -> None:
    seen_requests: list[httpx.Request] = []
    record = _sample_binary_record()
    snapshot = copy.deepcopy(record)

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append(request)
        body = json.loads(request.content.decode("utf-8"))
        assert body["model"] == "vendor/test-model:free"
        assert body["response_format"] == {"type": "json_object"}
        assert body["temperature"] == 0.1
        assert body["max_tokens"] == 1500
        assert request.headers["authorization"] == "Bearer sk-or-v1-TESTSECRET123456"
        assert request.headers["http-referer"] == "https://example.edu/academic-xai"
        assert request.headers["x-openrouter-title"] == "Academic XAI Test"
        content = _valid_faculty_json() if len(seen_requests) == 1 else _valid_student_json()
        return httpx.Response(200, json=_or_ok_payload(content, returned_model="vendor/test-model-actual"))

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    cfg = _make_or_cfg()
    provider = OpenRouterProvider(cfg, http_client=http_client)
    pair = ExplanationGenerator(config=cfg, provider=provider).generate_pair(record)

    assert len(seen_requests) == 2
    assert pair.faculty.validation.is_valid, pair.faculty.validation.issues
    assert pair.student.validation.is_valid, pair.student.validation.issues
    assert pair.faculty.metadata.provider == "openrouter"
    assert pair.faculty.metadata.source == "openrouter_api"
    assert pair.faculty.metadata.requested_model == "vendor/test-model:free"
    assert pair.faculty.metadata.model == "vendor/test-model-actual"
    assert pair.faculty.metadata.json_mode_used is True
    assert pair.faculty.metadata.token_usage == {"prompt_tokens": 510, "completion_tokens": 240, "total_tokens": 750}
    assert pair.faculty.metadata.used_fallback is False
    # Demographic redacted from student explanation, preserved in original payload
    assert "imd_band" not in pair.student.explanation.model_dump_json()
    assert any(f.feature == "imd_band" for f in pair.student.original_shap_payload.all_factor_inputs())
    assert "sk-or-v1-TESTSECRET123456" not in json.dumps(cfg.safe_summary())
    assert record == snapshot
    assert pair.original_shap_record == snapshot


@pytest.mark.parametrize("status_code,label", [(401, "Unauthorized"), (402, "InsufficientCredits"), (403, "Forbidden"), (404, "ModelOrEndpointNotFound")])
def test_openrouter_non_retryable_http_errors_fail_fast(status_code: int, label: str) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            status_code,
            json={"error": {"message": f"Error {status_code} key=sk-or-v1-TESTSECRET123456"}},
        )

    cfg = _make_or_cfg(max_retries=3, allow_fallback=True)
    provider = OpenRouterProvider(cfg, http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    payload = build_payload_from_individual_record(_sample_binary_record())
    res = ExplanationGenerator(config=cfg, provider=provider).generate(payload, audience="faculty")

    assert calls == 1  # Fail fast without retrying auth/billing/not-found
    assert res.metadata.used_fallback is True
    assert res.metadata.attempts == 1
    assert label in (res.metadata.fallback_reason or "")
    assert "sk-or-v1-TESTSECRET123456" not in (res.metadata.fallback_reason or "")
    assert res.validation.is_valid


def test_openrouter_rate_limit_headers_retry_after_and_jitter_backoff(caplog: pytest.LogCaptureFixture) -> None:
    rl_headers = {
        "retry-after": "2.5",
        "x-ratelimit-limit-requests": "20",
        "x-ratelimit-remaining-requests": "10",
        "x-ratelimit-reset-requests": "30s",
        "x-ratelimit-limit-tokens": "10000",
        "x-ratelimit-remaining-tokens": "0",
        "x-ratelimit-reset-tokens": "12s",
    }
    secret = "sk-or-v1-LEAKCHECK99999"

    # 1. Honors retry-after verbatim and logs sanitized 429 headers without secret or prompt
    seq1 = 0

    def h_retry_after(request: httpx.Request) -> httpx.Response:
        nonlocal seq1
        seq1 += 1
        if seq1 == 1:
            return httpx.Response(429, headers=rl_headers, json={"error": {"message": f"TPM limit hit key={secret}"}})
        return httpx.Response(200, json=_or_ok_payload(_valid_faculty_json()))

    cfg = _make_or_cfg(api_key=secret, max_retries=2, retry_backoff_seconds=1.0)
    p1 = OpenRouterProvider(cfg, http_client=httpx.Client(transport=httpx.MockTransport(h_retry_after)))
    payload = build_payload_from_individual_record(_sample_binary_record())
    with patch("src.explainability.llm.providers.openrouter_provider.time.sleep") as mock_sleep, caplog.at_level("WARNING"):
        res1 = ExplanationGenerator(cfg, provider=p1).generate(payload, audience="faculty")

    assert not res1.metadata.used_fallback
    assert res1.metadata.attempts == 2
    ev = res1.metadata.rate_limit_events[0]
    assert ev["limit_cause"] == "TPM"
    assert ev["delay_source"] == "retry_after_header"
    assert ev["delay_seconds"] == 2.5
    for h in RATE_LIMIT_HEADERS:
        assert ev["headers"][h] == rl_headers[h]
    mock_sleep.assert_called_once_with(2.5)
    assert secret not in caplog.text
    assert "assess_completion_ratio" not in caplog.text

    # 2. Without retry-after: exponential backoff with jitter + 5xx/408 retry
    seq2 = 0

    def h_jitter(request: httpx.Request) -> httpx.Response:
        nonlocal seq2
        seq2 += 1
        if seq2 == 1:
            return httpx.Response(429, json={"error": {"message": "requests per minute (RPM) exceeded"}})
        if seq2 == 2:
            return httpx.Response(503, text="upstream unavailable")
        return httpx.Response(200, json=_or_ok_payload(_valid_faculty_json()))

    cfg2 = _make_or_cfg(api_key=secret, max_retries=2, retry_backoff_seconds=2.0)
    p2 = OpenRouterProvider(cfg2, http_client=httpx.Client(transport=httpx.MockTransport(h_jitter)), rng=random.Random(7))
    with patch("src.explainability.llm.providers.openrouter_provider.time.sleep") as mock_sleep2:
        res2 = ExplanationGenerator(cfg2, provider=p2).generate(payload, audience="faculty")

    assert res2.metadata.attempts == 3
    delays = [c.args[0] for c in mock_sleep2.call_args_list]
    assert 2.0 <= delays[0] <= 3.0
    assert 4.0 <= delays[1] <= 6.0
    assert res2.metadata.rate_limit_events[0]["limit_cause"] == "RPM"
    assert res2.metadata.rate_limit_events[0]["delay_source"] == "exponential_backoff_jitter"

    # 3. Excessive retry-after (> max_retry_wait_seconds) fails fast without sleeping
    def h_long(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"retry-after": "3600"}, json={"error": {"message": "RPD limit"}})

    cfg3 = _make_or_cfg(api_key=secret, max_retries=2, max_retry_wait_seconds=60.0)
    p3 = OpenRouterProvider(cfg3, http_client=httpx.Client(transport=httpx.MockTransport(h_long)))
    with patch("src.explainability.llm.providers.openrouter_provider.time.sleep") as mock_sleep3:
        res3 = ExplanationGenerator(cfg3, provider=p3).generate(payload, audience="faculty")
    mock_sleep3.assert_not_called()
    assert res3.metadata.used_fallback
    assert res3.metadata.rate_limit_events[0]["delay_source"] == "not_retried_exceeds_max_wait"


def test_openrouter_unsupported_json_mode_retries_without_weakening_validation() -> None:
    bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        bodies.append(body)
        if len(bodies) == 1:
            return httpx.Response(400, json={"error": {"message": "response_format json_object is not supported for this model"}})
        return httpx.Response(200, json=_or_ok_payload(_valid_faculty_json()))

    cfg = _make_or_cfg(max_retries=1)
    p = OpenRouterProvider(cfg, http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    payload = build_payload_from_individual_record(_sample_binary_record())
    res = ExplanationGenerator(cfg, provider=p).generate(payload, audience="faculty")

    assert len(bodies) == 2
    assert "response_format" in bodies[0]
    assert "response_format" not in bodies[1]
    assert res.metadata.json_mode_used is False
    assert res.metadata.used_fallback is False
    assert res.validation.is_valid


def test_openrouter_malformed_envelope_and_malformed_content_json() -> None:
    payload = build_payload_from_individual_record(_sample_binary_record())

    # 1. Malformed HTTP JSON envelope -> ProviderResponseError (or fallback if enabled)
    cfg_strict = _make_or_cfg(allow_fallback=False)
    p_bad_env = OpenRouterProvider(
        cfg_strict,
        http_client=httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, text="<html>not json</html>"))),
    )
    with pytest.raises(ProviderResponseError):
        ExplanationGenerator(cfg_strict, provider=p_bad_env).generate(payload, audience="faculty")

    # 2. Valid envelope with malformed LLM JSON content -> validator rejects & deterministic fallback runs
    cfg_fb = _make_or_cfg(allow_fallback=True)
    p_bad_content = OpenRouterProvider(
        cfg_fb,
        http_client=httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, json=_or_ok_payload("{not valid json")))),
    )
    res = ExplanationGenerator(cfg_fb, provider=p_bad_content).generate(payload, audience="faculty")
    assert res.metadata.used_fallback is True
    assert res.rejected_llm_validation is not None
    assert not res.rejected_llm_validation.is_valid
    assert res.validation.is_valid


def test_provider_env_selection_and_invalid_provider_error(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # Default is groq
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    assert resolve_provider_name(load_dotenv_files=False) == "groq"

    # OPENROUTER_MODEL is never silently hardcoded to an assumed free model
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_MODEL", raising=False)
    or_cfg = OpenRouterExplanationConfig.from_env(load_dotenv_files=False)
    assert or_cfg.model is None
    assert or_cfg.is_configured is False
    with pytest.raises(ProviderConfigurationError):
        OpenRouterProvider(or_cfg).generate_json("sys", "user")

    # Selecting openrouter via LLM_PROVIDER env
    env_file = tmp_path / ".env"
    env_file.write_text(
        "LLM_PROVIDER=openrouter\nOPENROUTER_API_KEY=sk-or-v1-ENVKEY\nOPENROUTER_MODEL=test/model\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("LLM_PROVIDER", "openrouter")
    loaded = load_provider_config(load_dotenv_files=True, env_paths=(env_file,))
    assert isinstance(loaded, OpenRouterExplanationConfig)
    assert loaded.is_configured is True
    assert loaded.model == "test/model"

    # Invalid provider produces clear error
    with pytest.raises(ValueError, match="Unsupported LLM_PROVIDER"):
        resolve_provider_name("invalid_provider", load_dotenv_files=False)


def test_identical_prompts_generated_across_groq_and_openrouter() -> None:
    payload = build_payload_from_individual_record(_sample_binary_record())
    groq_cfg = GroqExplanationConfig(api_key="gsk_test123456", model="openai/gpt-oss-120b")
    or_cfg = _make_or_cfg()

    mock_sdk = MagicMock()
    mock_sdk.chat.completions.create.return_value = SimpleNamespace(
        model="openai/gpt-oss-120b",
        choices=[SimpleNamespace(message=SimpleNamespace(content=_valid_faculty_json()))],
        usage=SimpleNamespace(prompt_tokens=100, completion_tokens=50, total_tokens=150),
    )
    p_groq = GroqProvider(groq_cfg, sdk_client=mock_sdk)
    p_or = OpenRouterProvider(
        or_cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, json=_or_ok_payload(_valid_faculty_json())))),
    )

    res_g = ExplanationGenerator(groq_cfg, provider=p_groq).generate(payload, audience="faculty")
    res_o = ExplanationGenerator(or_cfg, provider=p_or).generate(payload, audience="faculty")

    assert res_g.metadata.system_prompt_sha256 == res_o.metadata.system_prompt_sha256
    assert res_g.metadata.user_prompt_sha256 == res_o.metadata.user_prompt_sha256
    assert res_g.metadata.source == "groq_api"
    assert res_o.metadata.source == "openrouter_api"


def test_cli_provider_override_sequential_verification_fallback_exit_and_comparison(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    in_file = tmp_path / "individual_explanations.json"
    out_dir = tmp_path / "out"
    rec1 = _sample_binary_record("ENROLL-D60-001")
    rec2 = _sample_binary_record("ENROLL-D60-004")
    rec3 = _sample_multiclass_record()
    in_file.write_text(
        json.dumps(
            {
                "binary_primary_xgboost": [rec1, rec2],
                "multiclass_primary_random_forest_balanced": [rec3],
            }
        ),
        encoding="utf-8",
    )
    # Seed an existing Groq report to verify it is NEVER overwritten by OpenRouter or comparison mode.
    out_dir.mkdir()
    existing_groq = out_dir / "live_verification_report.json"
    existing_groq.write_text('{"sentinel": "preserve-groq-report"}', encoding="utf-8")

    # Env says groq; CLI overrides to openrouter without mutating env.
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    or_cfg = _make_or_cfg(max_retries=0, retry_backoff_seconds=0.0)
    groq_cfg = GroqExplanationConfig(api_key="gsk_test123456", model="openai/gpt-oss-120b", max_retries=0, retry_backoff_seconds=0.0)

    in_flight = 0
    max_in_flight = 0
    lock = threading.Lock()
    or_call_idx = 0

    def or_handler(request: httpx.Request) -> httpx.Response:
        nonlocal in_flight, max_in_flight, or_call_idx
        if request.method == "GET":
            return httpx.Response(200, json={"data": [{"id": "vendor/test-model:free"}]})
        with lock:
            in_flight += 1
            max_in_flight = max(max_in_flight, in_flight)
            or_call_idx += 1
            idx = or_call_idx
        try:
            # Make 6th call fail with 429 so fallback count = 1 & exit code = 4
            if idx == 6:
                return httpx.Response(429, headers={"retry-after": "0"}, json={"error": {"message": "TPM limit"}})
            if idx == 1 or idx == 3:
                return httpx.Response(200, json=_or_ok_payload(_valid_faculty_json("ENROLL-D60-001" if idx == 1 else "ENROLL-D60-004")))
            if idx == 2 or idx == 4:
                return httpx.Response(200, json=_or_ok_payload(_valid_student_json()))
            return httpx.Response(200, json=_or_ok_payload(_valid_mc_faculty_json()))
        finally:
            with lock:
                in_flight -= 1

    def groq_factory(cfg):
        mock_sdk = MagicMock()
        mock_sdk.models.list.return_value = SimpleNamespace(data=[SimpleNamespace(id="openai/gpt-oss-120b")])
        mock_sdk.chat.completions.create.side_effect = [
            SimpleNamespace(model="openai/gpt-oss-120b", choices=[SimpleNamespace(message=SimpleNamespace(content=_valid_faculty_json("ENROLL-D60-001")))], usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15)),
            SimpleNamespace(model="openai/gpt-oss-120b", choices=[SimpleNamespace(message=SimpleNamespace(content=_valid_student_json()))], usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15)),
            SimpleNamespace(model="openai/gpt-oss-120b", choices=[SimpleNamespace(message=SimpleNamespace(content=_valid_faculty_json("ENROLL-D60-004")))], usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15)),
            SimpleNamespace(model="openai/gpt-oss-120b", choices=[SimpleNamespace(message=SimpleNamespace(content=_valid_student_json()))], usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15)),
            SimpleNamespace(model="openai/gpt-oss-120b", choices=[SimpleNamespace(message=SimpleNamespace(content=_valid_mc_faculty_json()))], usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15)),
            SimpleNamespace(model="openai/gpt-oss-120b", choices=[SimpleNamespace(message=SimpleNamespace(content=_valid_mc_student_json()))], usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15)),
        ]
        return GroqProvider(cfg, sdk_client=mock_sdk)

    def fake_load_cfg(provider_override=None, **kwargs):
        return or_cfg if provider_override == "openrouter" else groq_cfg

    def fake_build_provider(name, cfg):
        if name == "openrouter":
            return OpenRouterProvider(cfg, http_client=httpx.Client(transport=httpx.MockTransport(or_handler)))
        return groq_factory(cfg)

    with patch.object(cli, "load_provider_config", side_effect=fake_load_cfg), patch.object(
        cli, "_build_provider_for_cli", side_effect=fake_build_provider
    ):
        rc_or = cli.main(
            [
                "--input", str(in_file),
                "--output-dir", str(out_dir),
                "--verify-live",
                "--provider", "openrouter",
            ]
        )

        assert rc_or == 4
        assert max_in_flight == 1
        assert json.loads(existing_groq.read_text(encoding="utf-8")) == {"sentinel": "preserve-groq-report"}
        assert resolve_provider_name(load_dotenv_files=False) == "groq"

        or_report = json.loads((out_dir / "live_verification_report_openrouter.json").read_text(encoding="utf-8"))
        assert or_report["provider"] == "openrouter"
        assert or_report["execution_mode"] == "sequential"
        assert [r["call_sequence_index"] for r in or_report["summary"]] == [1, 2, 3, 4, 5, 6]
        assert or_report["verification_counts"]["successful_live_api_calls"] == 5
        assert or_report["verification_counts"]["fallback_count"] == 1
        assert or_report["verification_counts"]["final_verification_status"] == "INCOMPLETE"

        # Now run --compare-providers groq openrouter
        or_call_idx = 0
        rc_cmp = cli.main(
            [
                "--input", str(in_file),
                "--output-dir", str(out_dir),
                "--verify-live",
                "--compare-providers", "groq", "openrouter",
            ]
        )

    assert rc_cmp == 4  # openrouter had 1 fallback -> nonzero exit code
    assert json.loads(existing_groq.read_text(encoding="utf-8")) == {"sentinel": "preserve-groq-report"}
    comp = json.loads((out_dir / "provider_comparison_report.json").read_text(encoding="utf-8"))
    assert comp["identical_prompts_verified"] is True
    assert comp["execution_mode"] == "sequential"
    assert len(comp["providers"]) == 2
    assert comp["providers"][0]["provider"] == "groq"
    assert comp["providers"][0]["successful_live_api_calls"] == 6
    assert comp["providers"][0]["final_verification_status"] == "PASS"
    assert comp["providers"][1]["provider"] == "openrouter"
    assert comp["providers"][1]["fallback_count"] == 1
    assert comp["providers"][1]["rate_limit_fallback_count"] == 1

