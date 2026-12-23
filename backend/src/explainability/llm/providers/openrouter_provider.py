"""OpenRouter OpenAI-compatible HTTP provider with strict error handling, retry-after, and secret hygiene."""

from __future__ import annotations

import json
import logging
import random
import re
import time
from typing import Any

import httpx

from ..config import OpenRouterExplanationConfig
from .base import (
    BaseLlmProvider,
    DEFAULT_MAX_RETRY_WAIT_SECONDS,
    ProviderCompletionResult,
    ProviderConfigurationError,
    ProviderResponseError,
    ProviderUnavailableError,
    classify_rate_limit_cause,
    compute_retry_delay,
    extract_rate_limit_headers,
    parse_retry_after_seconds,
    sanitize_text,
)

logger = logging.getLogger(__name__)

_UNSUPPORTED_JSON_MODE_RE = re.compile(
    r"response_format|json_object|json_schema|json\s+mode|structured\s+output|unsupported\s+parameter",
    re.IGNORECASE,
)


def _extract_openrouter_usage(data: dict[str, Any]) -> dict[str, int] | None:
    usage = data.get("usage")
    if not isinstance(usage, dict):
        return None
    out: dict[str, int] = {}
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        val = usage.get(key)
        if isinstance(val, int):
            out[key] = val
    return out or None


class OpenRouterProvider(BaseLlmProvider):
    """OpenAI-compatible Chat Completions client for OpenRouter (`POST /chat/completions`)."""

    provider_name = "openrouter"

    def __init__(
        self,
        config: OpenRouterExplanationConfig,
        *,
        http_client: httpx.Client | None = None,
        rng: random.Random | None = None,
        max_retry_wait_seconds: float | None = None,
    ) -> None:
        self.config = config
        self._http_client = http_client
        self._rng = rng or random.Random()
        self.max_retry_wait_seconds = (
            max_retry_wait_seconds
            if max_retry_wait_seconds is not None
            else getattr(config, "max_retry_wait_seconds", DEFAULT_MAX_RETRY_WAIT_SECONDS)
        )

    @property
    def is_configured(self) -> bool:
        return self.config.is_configured

    @property
    def requested_model(self) -> str:
        return self.config.model or ""

    @property
    def source_label(self) -> str:
        return "openrouter_api"

    def _endpoint(self, path: str) -> str:
        base = self.config.base_url.rstrip("/")
        return f"{base}/{path.lstrip('/')}"

    def _build_headers(self) -> dict[str, str]:
        if not self.config.api_key or not self.config.api_key.strip():
            raise ProviderConfigurationError(
                "OPENROUTER_API_KEY environment variable is not configured."
            )
        headers: dict[str, str] = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        if self.config.http_referer:
            headers["HTTP-Referer"] = self.config.http_referer
        if self.config.app_title:
            headers["X-OpenRouter-Title"] = self.config.app_title
        return headers

    def _post_json(
        self,
        url: str,
        headers: dict[str, str],
        body: dict[str, Any],
    ) -> httpx.Response:
        if self._http_client is not None:
            return self._http_client.post(
                url,
                headers=headers,
                json=body,
                timeout=self.config.timeout_seconds,
            )
        with httpx.Client(timeout=self.config.timeout_seconds) as client:
            return client.post(url, headers=headers, json=body)

    def _get_json(self, url: str, headers: dict[str, str]) -> httpx.Response:
        if self._http_client is not None:
            return self._http_client.get(
                url,
                headers=headers,
                timeout=self.config.timeout_seconds,
            )
        with httpx.Client(timeout=self.config.timeout_seconds) as client:
            return client.get(url, headers=headers)

    def _record_rate_limit_event(
        self,
        resp: httpx.Response,
        attempt: int,
        max_attempts: int,
        can_retry: bool,
    ) -> tuple[dict[str, Any], float | None]:
        headers = extract_rate_limit_headers(resp.headers)
        body_sanitized = sanitize_text(resp.text or "", api_key=self.config.api_key)
        cause = classify_rate_limit_cause(body_sanitized, headers)
        if can_retry:
            retry_after_s, sleep_s, delay_source = compute_retry_delay(
                headers,
                attempt,
                retry_backoff_seconds=self.config.retry_backoff_seconds,
                max_retry_wait_seconds=self.max_retry_wait_seconds,
                rng=self._rng,
            )
        else:
            retry_after_s = parse_retry_after_seconds(headers.get("retry-after"))
            sleep_s = None
            delay_source = "not_retried_attempts_exhausted"

        event: dict[str, Any] = {
            "provider": self.provider_name,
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
        logger.warning("OpenRouter HTTP 429 rate limit event: %s", json.dumps(event, sort_keys=True))
        return event, sleep_s

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, Any] | None = None,
    ) -> ProviderCompletionResult:
        if not self.config.api_key or not self.config.api_key.strip():
            raise ProviderConfigurationError(
                "OPENROUTER_API_KEY environment variable is not configured."
            )
        if not self.config.model or not self.config.model.strip():
            raise ProviderConfigurationError(
                "OPENROUTER_MODEL environment variable is not configured. "
                "Select an active model from OpenRouter's catalogue instead of assuming a hardcoded free model."
            )

        url = self._endpoint("chat/completions")
        headers = self._build_headers()
        max_attempts = self.config.max_retries + 1
        use_json_mode = True
        json_mode_fallback_used = False
        rate_limit_events: list[dict[str, Any]] = []
        attempts_made = 0

        while attempts_made < max_attempts:
            attempts_made += 1
            body: dict[str, Any] = {
                "model": self.config.model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": self.config.temperature,
                "max_tokens": self.config.max_tokens,
            }
            if use_json_mode:
                if self.config.response_format_mode == "json_schema" and json_schema is not None:
                    body["response_format"] = {
                        "type": "json_schema",
                        "json_schema": {
                            "name": "academic_shap_explanation",
                            "schema": json_schema,
                        },
                    }
                else:
                    body["response_format"] = {"type": "json_object"}

            t0 = time.perf_counter()
            try:
                resp = self._post_json(url, headers, body)
                latency_ms = (time.perf_counter() - t0) * 1000.0
            except (httpx.TimeoutException, httpx.TransportError, TimeoutError, ConnectionError) as exc:
                safe_msg = sanitize_text(str(exc), api_key=self.config.api_key)
                if attempts_made >= max_attempts:
                    raise ProviderUnavailableError(
                        f"OpenRouter request failed after {attempts_made} attempt(s) ({type(exc).__name__}): {safe_msg}",
                        attempts=attempts_made,
                        rate_limit_events=rate_limit_events,
                    ) from exc
                _, sleep_s, delay_source = compute_retry_delay(
                    {},
                    attempts_made,
                    retry_backoff_seconds=self.config.retry_backoff_seconds,
                    max_retry_wait_seconds=self.max_retry_wait_seconds,
                    rng=self._rng,
                )
                logger.warning(
                    "OpenRouter attempt %d/%d failed (%s); retrying in %.2fs (%s).",
                    attempts_made,
                    max_attempts,
                    type(exc).__name__,
                    sleep_s or 0.0,
                    delay_source,
                )
                if sleep_s and sleep_s > 0:
                    time.sleep(sleep_s)
                continue

            status = resp.status_code
            safe_body = sanitize_text(resp.text or "", api_key=self.config.api_key)

            if status == 200:
                try:
                    data = resp.json()
                except ValueError as exc:
                    raise ProviderResponseError(
                        f"OpenRouter returned invalid JSON envelope: {safe_body[:200]}"
                    ) from exc
                if not isinstance(data, dict):
                    raise ProviderResponseError(
                        f"OpenRouter returned unexpected JSON root type: {type(data).__name__}."
                    )
                if "error" in data and data["error"] is not None:
                    raise ProviderUnavailableError(
                        f"OpenRouter returned embedded error payload: {sanitize_text(json.dumps(data['error']), api_key=self.config.api_key)}",
                        attempts=attempts_made,
                        rate_limit_events=rate_limit_events,
                    )
                choices = data.get("choices")
                if not isinstance(choices, list) or not choices:
                    raise ProviderResponseError("OpenRouter response contained no choices.")
                message = choices[0].get("message") if isinstance(choices[0], dict) else None
                content = message.get("content") if isinstance(message, dict) else None
                if not isinstance(content, str) or not content.strip():
                    raise ProviderResponseError("OpenRouter response message content was empty.")
                returned_model = str(data.get("model") or self.config.model)
                return ProviderCompletionResult(
                    content=content.strip(),
                    model=returned_model,
                    attempts=attempts_made,
                    latency_ms=round(latency_ms, 2),
                    usage=_extract_openrouter_usage(data),
                    rate_limit_events=rate_limit_events,
                    provider=self.provider_name,
                    requested_model=self.config.model,
                    json_mode_used=use_json_mode,
                )

            if status == 429:
                can_retry = attempts_made < max_attempts
                event, sleep_s = self._record_rate_limit_event(resp, attempts_made, max_attempts, can_retry)
                rate_limit_events.append(event)
                if not can_retry or sleep_s is None:
                    raise ProviderUnavailableError(
                        f"OpenRouter rate-limited ({event['limit_cause']}) after {attempts_made} attempt(s): {event['response_body']}",
                        attempts=attempts_made,
                        rate_limit_events=rate_limit_events,
                        http_status=429,
                    )
                if sleep_s > 0:
                    time.sleep(sleep_s)
                continue

            # Unsupported response_format / JSON mode -> retry once without response_format.
            # Strict output_validator.py remains fully enforced on the returned text.
            if (
                status in {400, 422}
                and use_json_mode
                and not json_mode_fallback_used
                and _UNSUPPORTED_JSON_MODE_RE.search(safe_body)
            ):
                logger.warning(
                    "OpenRouter model %r rejected response_format (HTTP %d); retrying once without JSON mode. Output validation remains strictly enforced.",
                    self.config.model,
                    status,
                )
                use_json_mode = False
                json_mode_fallback_used = True
                # Give the compatibility retry its own slot without losing retry budget silently.
                max_attempts += 1
                continue

            # Fail fast on non-retryable client/auth/billing/model errors.
            if status in {400, 401, 402, 403, 404, 422}:
                label_map = {
                    400: "BadRequest",
                    401: "Unauthorized",
                    402: "InsufficientCredits",
                    403: "Forbidden",
                    404: "ModelOrEndpointNotFound",
                    422: "UnprocessableEntity",
                }
                raise ProviderUnavailableError(
                    f"OpenRouter rejected request (HTTP {status} {label_map[status]}): {safe_body}",
                    attempts=attempts_made,
                    rate_limit_events=rate_limit_events,
                    http_status=status,
                )

            # Retryable HTTP errors: 408 Request Timeout and 5xx server errors.
            if status == 408 or 500 <= status <= 599:
                if attempts_made >= max_attempts:
                    raise ProviderUnavailableError(
                        f"OpenRouter failed after {attempts_made} attempt(s) (HTTP {status}): {safe_body}",
                        attempts=attempts_made,
                        rate_limit_events=rate_limit_events,
                        http_status=status,
                    )
                rl_headers = extract_rate_limit_headers(resp.headers)
                _, sleep_s, delay_source = compute_retry_delay(
                    rl_headers,
                    attempts_made,
                    retry_backoff_seconds=self.config.retry_backoff_seconds,
                    max_retry_wait_seconds=self.max_retry_wait_seconds,
                    rng=self._rng,
                )
                if sleep_s is None:
                    raise ProviderUnavailableError(
                        f"OpenRouter HTTP {status} retry-after exceeded max wait: {safe_body}",
                        attempts=attempts_made,
                        rate_limit_events=rate_limit_events,
                        http_status=status,
                    )
                logger.warning(
                    "OpenRouter attempt %d/%d returned HTTP %d; retrying in %.2fs (%s).",
                    attempts_made,
                    max_attempts,
                    status,
                    sleep_s,
                    delay_source,
                )
                if sleep_s > 0:
                    time.sleep(sleep_s)
                continue

            raise ProviderUnavailableError(
                f"OpenRouter returned unexpected HTTP {status}: {safe_body}",
                attempts=attempts_made,
                rate_limit_events=rate_limit_events,
                http_status=status,
            )

        raise ProviderUnavailableError(
            f"OpenRouter exhausted {attempts_made} attempt(s).",
            attempts=attempts_made,
            rate_limit_events=rate_limit_events,
        )

    def list_available_models(self) -> list[str]:
        """Query OpenRouter's `/models` endpoint to verify model availability."""
        url = self._endpoint("models")
        headers = self._build_headers()
        try:
            resp = self._get_json(url, headers)
        except (httpx.TimeoutException, httpx.TransportError, TimeoutError, ConnectionError) as exc:
            raise ProviderUnavailableError(
                f"Failed to list OpenRouter models ({type(exc).__name__}): {sanitize_text(str(exc), api_key=self.config.api_key)}"
            ) from exc

        if resp.status_code != 200:
            raise ProviderUnavailableError(
                f"Failed to list OpenRouter models (HTTP {resp.status_code}): {sanitize_text(resp.text or '', api_key=self.config.api_key)}",
                http_status=resp.status_code,
            )
        try:
            data = resp.json()
        except ValueError as exc:
            raise ProviderResponseError("OpenRouter /models returned invalid JSON.") from exc
        items = data.get("data", []) if isinstance(data, dict) else []
        return sorted(str(item["id"]) for item in items if isinstance(item, dict) and item.get("id"))

