"""Official Groq Python SDK wrapper with timeout, HTTP 429 telemetry, backoff, and secret hygiene."""

from __future__ import annotations

import json
import logging
import random
import time
from dataclasses import dataclass, field
from typing import Any

from .config import GroqExplanationConfig
from .providers.base import (
    DEFAULT_MAX_RETRY_WAIT_SECONDS,
    RATE_LIMIT_HEADERS,
    ProviderConfigurationError,
    ProviderResponseError,
    ProviderUnavailableError,
    RateLimitCause,
    classify_rate_limit_cause,
    compute_retry_delay,
    extract_rate_limit_headers,
    parse_reset_duration_seconds as _parse_reset_duration_seconds,
    parse_retry_after_seconds as _parse_retry_after_seconds,
    sanitize_text as _sanitize_text,
)

logger = logging.getLogger(__name__)


class GroqConfigurationError(ProviderConfigurationError):
    """Raised when Groq credentials or configuration are missing or invalid."""


class GroqUnavailableError(ProviderUnavailableError):
    """Raised when the Groq API is unreachable, times out, rate-limits, or returns server errors."""


class GroqResponseError(ProviderResponseError):
    """Raised when Groq returns an empty or malformed response."""


@dataclass(frozen=True)
class GroqCompletionResult:
    content: str
    model: str
    attempts: int
    latency_ms: float
    usage: dict[str, int] | None = None
    rate_limit_events: list[dict[str, Any]] = field(default_factory=list)


def _extract_usage(response: Any) -> dict[str, int] | None:
    usage = getattr(response, "usage", None)
    if usage is None:
        return None
    out: dict[str, int] = {}
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        val = getattr(usage, key, None)
        if isinstance(val, int):
            out[key] = val
    return out or None


def _extract_rate_limit_headers(exc: Exception) -> dict[str, str | None]:
    resp = getattr(exc, "response", None)
    return extract_rate_limit_headers(getattr(resp, "headers", None))


def _extract_error_body(exc: Exception, api_key: str | None = None) -> str:
    """Capture HTTP response body text without exposing API keys or prompts."""
    resp = getattr(exc, "response", None)
    raw_body: str | None = None
    if resp is not None:
        text = getattr(resp, "text", None)
        if isinstance(text, str) and text.strip():
            raw_body = text
    if raw_body is None:
        body_obj = getattr(exc, "body", None)
        if body_obj is not None:
            try:
                raw_body = json.dumps(body_obj, ensure_ascii=False)
            except TypeError:
                raw_body = str(body_obj)
    if raw_body is None:
        raw_body = str(exc)
    return _sanitize_text(raw_body, api_key=api_key)


def _is_rate_limit_error(exc: Exception) -> bool:
    resp = getattr(exc, "response", None)
    status = getattr(resp, "status_code", None) or getattr(exc, "status_code", None)
    if status == 429:
        return True
    try:
        import groq as groq_mod
    except ImportError:
        return False
    return isinstance(exc, groq_mod.RateLimitError)


class GroqExplanationClient:
    """Thin wrapper over `groq.Groq` with explicit retries, 429 diagnostics, and strict secret hygiene."""

    def __init__(
        self,
        config: GroqExplanationConfig,
        sdk_client: Any | None = None,
        rng: random.Random | None = None,
        max_retry_wait_seconds: float = DEFAULT_MAX_RETRY_WAIT_SECONDS,
    ) -> None:
        self.config = config
        self._sdk_client = sdk_client
        self._rng = rng or random.Random()
        self.max_retry_wait_seconds = max_retry_wait_seconds

    def _get_client(self) -> Any:
        if self._sdk_client is not None:
            return self._sdk_client
        if not self.config.is_configured:
            raise GroqConfigurationError(
                "GROQ_API_KEY environment variable is not configured."
            )
        try:
            from groq import Groq
        except ImportError as exc:
            raise GroqConfigurationError(
                "The 'groq' Python SDK is not installed. Install with: pip install groq"
            ) from exc

        kwargs: dict[str, Any] = {
            "api_key": self.config.api_key,
            "timeout": self.config.timeout_seconds,
            "max_retries": 0,
        }
        if self.config.base_url:
            kwargs["base_url"] = self.config.base_url
        self._sdk_client = Groq(**kwargs)
        return self._sdk_client

    def _is_retryable(self, exc: Exception) -> bool:
        if _is_rate_limit_error(exc):
            return True
        try:
            import groq as groq_mod
        except ImportError:
            return isinstance(exc, (TimeoutError, ConnectionError))

        retryable_types = (
            groq_mod.APITimeoutError,
            groq_mod.APIConnectionError,
            groq_mod.RateLimitError,
            groq_mod.InternalServerError,
            TimeoutError,
            ConnectionError,
        )
        return isinstance(exc, retryable_types)

    def _is_non_retryable_api_error(self, exc: Exception) -> bool:
        try:
            import groq as groq_mod
        except ImportError:
            return False

        return isinstance(
            exc,
            (
                groq_mod.AuthenticationError,
                groq_mod.PermissionDeniedError,
                groq_mod.BadRequestError,
                groq_mod.NotFoundError,
                groq_mod.UnprocessableEntityError,
            ),
        )

    def _compute_retry_delay(
        self,
        headers: dict[str, str | None],
        attempt: int,
    ) -> tuple[float | None, float | None, str]:
        return compute_retry_delay(
            headers,
            attempt,
            retry_backoff_seconds=self.config.retry_backoff_seconds,
            max_retry_wait_seconds=self.max_retry_wait_seconds,
            rng=self._rng,
        )

    def _record_rate_limit_event(
        self,
        exc: Exception,
        attempt: int,
        max_attempts: int,
        can_retry: bool,
    ) -> tuple[dict[str, Any], float | None]:
        headers = _extract_rate_limit_headers(exc)
        body_sanitized = _extract_error_body(exc, api_key=self.config.api_key)
        cause = classify_rate_limit_cause(body_sanitized, headers)

        if can_retry:
            retry_after_s, sleep_s, delay_source = self._compute_retry_delay(headers, attempt)
        else:
            retry_after_s = _parse_retry_after_seconds(headers.get("retry-after"))
            sleep_s = None
            delay_source = "not_retried_attempts_exhausted"

        event: dict[str, Any] = {
            "provider": "groq",
            "attempt": attempt,
            "max_attempts": max_attempts,
            "http_status": 429,
            "limit_cause": cause,
            "headers": headers,
            "response_body": body_sanitized,
            "retry_after_seconds": retry_after_s,
            "delay_seconds": sleep_s,
            "delay_source": delay_source,
        }
        logger.warning("Groq HTTP 429 rate limit event: %s", json.dumps(event, sort_keys=True))
        return event, sleep_s

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, Any] | None = None,
    ) -> GroqCompletionResult:
        """Call Groq chat completions requesting JSON output with timeout & 429-aware retries."""
        client = self._get_client()
        max_attempts = self.config.max_retries + 1
        response_format: dict[str, Any]
        if self.config.response_format_mode == "json_schema" and json_schema is not None:
            response_format = {
                "type": "json_schema",
                "json_schema": {
                    "name": "academic_shap_explanation",
                    "schema": json_schema,
                },
            }
        else:
            response_format = {"type": "json_object"}

        effort = self.config.reasoning_effort
        if effort is None and self.config.model.startswith("openai/gpt-oss-"):
            effort = "low"

        rate_limit_events: list[dict[str, Any]] = []
        last_error: Exception | None = None

        for attempt in range(1, max_attempts + 1):
            t0 = time.perf_counter()
            try:
                create_kwargs: dict[str, Any] = {
                    "model": self.config.model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": self.config.temperature,
                    "max_completion_tokens": self.config.max_tokens,
                    "response_format": response_format,
                    "timeout": self.config.timeout_seconds,
                }
                if effort is not None:
                    create_kwargs["reasoning_effort"] = effort
                response = client.chat.completions.create(**create_kwargs)
                latency_ms = (time.perf_counter() - t0) * 1000.0
                choices = getattr(response, "choices", None)
                if not choices:
                    raise GroqResponseError("Groq response contained no choices.")
                message = getattr(choices[0], "message", None)
                content = getattr(message, "content", None)
                if not isinstance(content, str) or not content.strip():
                    raise GroqResponseError("Groq response message content was empty.")
                resolved_model = str(getattr(response, "model", None) or self.config.model)
                return GroqCompletionResult(
                    content=content.strip(),
                    model=resolved_model,
                    attempts=attempt,
                    latency_ms=round(latency_ms, 2),
                    usage=_extract_usage(response),
                    rate_limit_events=rate_limit_events,
                )
            except GroqResponseError:
                raise
            except Exception as exc:
                last_error = exc
                safe_msg = _sanitize_text(str(exc), api_key=self.config.api_key)
                if self._is_non_retryable_api_error(exc):
                    raise GroqUnavailableError(
                        f"Groq API rejected request ({type(exc).__name__}): {safe_msg}",
                        attempts=attempt,
                        rate_limit_events=rate_limit_events,
                    ) from exc

                if _is_rate_limit_error(exc):
                    can_retry = attempt < max_attempts
                    event, sleep_s = self._record_rate_limit_event(exc, attempt, max_attempts, can_retry)
                    rate_limit_events.append(event)
                    if not can_retry or sleep_s is None:
                        raise GroqUnavailableError(
                            f"Groq API rate-limited ({event['limit_cause']}) after {attempt} attempt(s): {event['response_body']}",
                            attempts=attempt,
                            rate_limit_events=rate_limit_events,
                            http_status=429,
                        ) from exc
                    if sleep_s > 0:
                        time.sleep(sleep_s)
                    continue

                retryable = self._is_retryable(exc)
                if not retryable or attempt >= max_attempts:
                    raise GroqUnavailableError(
                        f"Groq API call failed after {attempt} attempt(s) ({type(exc).__name__}): {safe_msg}",
                        attempts=attempt,
                        rate_limit_events=rate_limit_events,
                    ) from exc
                _, sleep_s, delay_source = self._compute_retry_delay({}, attempt)
                logger.warning(
                    "Groq call attempt %d/%d failed (%s); retrying in %.2fs (%s).",
                    attempt,
                    max_attempts,
                    type(exc).__name__,
                    sleep_s or 0.0,
                    delay_source,
                )
                if sleep_s and sleep_s > 0:
                    time.sleep(sleep_s)

        raise GroqUnavailableError(
            f"Groq API exhausted {max_attempts} attempt(s): {_sanitize_text(str(last_error), api_key=self.config.api_key)}",
            attempts=max_attempts,
            rate_limit_events=rate_limit_events,
        )

    def list_available_models(self) -> list[str]:
        """Query Groq's live models endpoint to verify model availability."""
        client = self._get_client()
        try:
            listing = client.models.list(timeout=self.config.timeout_seconds)
            data = getattr(listing, "data", []) or []
            return sorted(str(m.id) for m in data if getattr(m, "id", None))
        except Exception as exc:
            raise GroqUnavailableError(
                f"Failed to list Groq models ({type(exc).__name__}): {_sanitize_text(str(exc), api_key=self.config.api_key)}"
            ) from exc


__all__ = [
    "DEFAULT_MAX_RETRY_WAIT_SECONDS",
    "GroqCompletionResult",
    "GroqConfigurationError",
    "GroqExplanationClient",
    "GroqResponseError",
    "GroqUnavailableError",
    "RATE_LIMIT_HEADERS",
    "RateLimitCause",
    "classify_rate_limit_cause",
]
