"""Provider-neutral LLM interface, exceptions, and shared HTTP 429 retry/redaction helpers."""

from __future__ import annotations

import random
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal

RateLimitCause = Literal["RPM", "RPD", "TPM", "TPD", "ITPM", "OTPM", "unknown"]

RATE_LIMIT_HEADERS: tuple[str, ...] = (
    "retry-after",
    "x-ratelimit-limit-requests",
    "x-ratelimit-remaining-requests",
    "x-ratelimit-reset-requests",
    "x-ratelimit-limit-tokens",
    "x-ratelimit-remaining-tokens",
    "x-ratelimit-reset-tokens",
)

DEFAULT_MAX_RETRY_WAIT_SECONDS = 60.0
_KEY_PATTERN_RE = re.compile(r"\b(?:gsk|sk-or-v1|sk)-[A-Za-z0-9_\-]{8,}\b")
_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)
_DURATION_PART_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(ms|h|m|s)", re.IGNORECASE)


class ProviderConfigurationError(RuntimeError):
    """Raised when LLM provider credentials, model, or settings are missing or invalid."""


class ProviderUnavailableError(RuntimeError):
    """Raised when an LLM provider is unreachable, times out, rejects, or rate-limits a request."""

    def __init__(
        self,
        message: str,
        *,
        attempts: int = 0,
        rate_limit_events: list[dict[str, Any]] | None = None,
        http_status: int | None = None,
    ) -> None:
        super().__init__(message)
        self.attempts = attempts
        self.rate_limit_events: list[dict[str, Any]] = list(rate_limit_events or [])
        self.http_status = http_status


class ProviderResponseError(RuntimeError):
    """Raised when an LLM provider returns an empty or structurally malformed response envelope."""


@dataclass(frozen=True)
class ProviderCompletionResult:
    """Uniform completion result returned by every LLM provider."""

    content: str
    model: str
    attempts: int
    latency_ms: float
    usage: dict[str, int] | None = None
    rate_limit_events: list[dict[str, Any]] = field(default_factory=list)
    provider: str = "groq"
    requested_model: str | None = None
    json_mode_used: bool = True


def sanitize_text(text: str, api_key: str | None = None, max_len: int = 600) -> str:
    """Redact API keys, Bearer tokens, and truncate error payloads safely."""
    cleaned = text
    if api_key:
        cleaned = cleaned.replace(api_key, "[REDACTED]")
    cleaned = _KEY_PATTERN_RE.sub("[REDACTED_API_KEY]", cleaned)
    cleaned = _BEARER_RE.sub(r"\1[REDACTED]", cleaned)
    cleaned = " ".join(cleaned.splitlines()).strip()
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len] + "...[truncated]"
    return cleaned


def extract_rate_limit_headers(raw_headers: Any) -> dict[str, str | None]:
    """Extract the seven standard rate-limit headers (case-insensitive) from HTTP headers."""
    lower_map: dict[str, str] = {}
    if raw_headers is not None:
        try:
            for k, v in raw_headers.items():
                lower_map[str(k).strip().lower()] = str(v).strip()
        except Exception:
            pass
    return {name: lower_map.get(name) for name in RATE_LIMIT_HEADERS}


def parse_reset_duration_seconds(raw: str | None) -> float | None:
    """Parse reset durations like '2m59.56s', '7.66s', '1h5m', or '500ms' into seconds."""
    if not raw or not raw.strip():
        return None
    total = 0.0
    matched = False
    for num_s, unit in _DURATION_PART_RE.findall(raw):
        matched = True
        val = float(num_s)
        u = unit.lower()
        if u == "h":
            total += val * 3600.0
        elif u == "m":
            total += val * 60.0
        elif u == "s":
            total += val
        elif u == "ms":
            total += val / 1000.0
    return total if matched else None


def parse_retry_after_seconds(raw: str | None) -> float | None:
    if not raw or not raw.strip():
        return None
    try:
        val = float(raw.strip())
    except ValueError:
        return None
    return val if val >= 0.0 else None


def classify_rate_limit_cause(
    body_text: str,
    headers: dict[str, str | None],
) -> RateLimitCause:
    """Classify HTTP 429 cause into RPM, RPD, TPM, TPD, ITPM, OTPM, or unknown."""
    low = (body_text or "").lower()

    if re.search(r"\binput\s+tokens?\s+per\s+minute\b|\(\s*itpm\s*\)|\bitpm\b", low):
        return "ITPM"
    if re.search(r"\boutput\s+tokens?\s+per\s+minute\b|\(\s*otpm\s*\)|\botpm\b", low):
        return "OTPM"
    if re.search(r"\btokens?\s+per\s+day\b|\(\s*tpd\s*\)|\btpd\b", low):
        return "TPD"
    if re.search(r"\btokens?\s+per\s+minute\b|\(\s*tpm\s*\)|\btpm\b", low):
        return "TPM"
    if re.search(r"\brequests?\s+per\s+day\b|\(\s*rpd\s*\)|\brpd\b", low):
        return "RPD"
    if re.search(r"\brequests?\s+per\s+minute\b|\(\s*rpm\s*\)|\brpm\b", low):
        return "RPM"

    rem_tok = headers.get("x-ratelimit-remaining-tokens")
    if rem_tok == "0":
        reset_s = parse_reset_duration_seconds(headers.get("x-ratelimit-reset-tokens"))
        if reset_s is not None:
            return "TPD" if reset_s >= 3600.0 else "TPM"

    rem_req = headers.get("x-ratelimit-remaining-requests")
    if rem_req == "0":
        reset_s = parse_reset_duration_seconds(headers.get("x-ratelimit-reset-requests"))
        if reset_s is not None:
            return "RPD" if reset_s >= 3600.0 else "RPM"

    return "unknown"


def compute_retry_delay(
    headers: dict[str, str | None],
    attempt: int,
    *,
    retry_backoff_seconds: float,
    max_retry_wait_seconds: float,
    rng: random.Random,
) -> tuple[float | None, float | None, str]:
    """Return (retry_after_seconds, sleep_seconds, delay_source).

    Respects `retry-after` header verbatim when provided (failing fast if above max_retry_wait_seconds);
    otherwise uses exponential backoff with jitter.
    """
    retry_after = parse_retry_after_seconds(headers.get("retry-after"))
    if retry_after is not None:
        if retry_after > max_retry_wait_seconds:
            return retry_after, None, "not_retried_exceeds_max_wait"
        return retry_after, retry_after, "retry_after_header"

    if retry_backoff_seconds == 0:
        return None, 0.0, "exponential_backoff_jitter"
    base_delay = retry_backoff_seconds * (2 ** (attempt - 1))
    jitter = rng.uniform(0.0, 0.5 * base_delay)
    sleep_s = min(max_retry_wait_seconds, round(base_delay + jitter, 3))
    return None, sleep_s, "exponential_backoff_jitter"


class BaseLlmProvider(ABC):
    """Abstract interface implemented by all supported LLM providers."""

    provider_name: str

    @property
    @abstractmethod
    def is_configured(self) -> bool:
        """Return True when required credentials (and model) are configured."""

    @property
    @abstractmethod
    def requested_model(self) -> str:
        """Return the model identifier configured for requests."""

    @property
    @abstractmethod
    def source_label(self) -> str:
        """Return the provenance label recorded in PromptMetadata.source (e.g. 'groq_api')."""

    @abstractmethod
    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, Any] | None = None,
    ) -> ProviderCompletionResult:
        """Execute a single chat completion request expecting JSON output."""

    @abstractmethod
    def list_available_models(self) -> list[str]:
        """Return model identifiers currently listed as available by the provider."""

