"""Provider abstraction layer supporting Groq and OpenRouter."""

from __future__ import annotations

from typing import Union

from ..config import GroqExplanationConfig, OpenRouterExplanationConfig
from .base import (
    BaseLlmProvider,
    DEFAULT_MAX_RETRY_WAIT_SECONDS,
    RATE_LIMIT_HEADERS,
    ProviderCompletionResult,
    ProviderConfigurationError,
    ProviderResponseError,
    ProviderUnavailableError,
    classify_rate_limit_cause,
    compute_retry_delay,
    extract_rate_limit_headers,
    parse_reset_duration_seconds,
    parse_retry_after_seconds,
    sanitize_text,
)
from .groq_provider import GroqProvider
from .openrouter_provider import OpenRouterProvider

AnyProviderConfig = Union[GroqExplanationConfig, OpenRouterExplanationConfig]


def create_llm_provider(config: AnyProviderConfig) -> BaseLlmProvider:
    """Instantiate the concrete LLM provider matching the given configuration."""
    if isinstance(config, GroqExplanationConfig):
        return GroqProvider(config)
    if isinstance(config, OpenRouterExplanationConfig):
        return OpenRouterProvider(config)
    raise ValueError(f"Unsupported LLM provider configuration type: {type(config).__name__}")


__all__ = [
    "AnyProviderConfig",
    "BaseLlmProvider",
    "DEFAULT_MAX_RETRY_WAIT_SECONDS",
    "GroqProvider",
    "OpenRouterProvider",
    "ProviderCompletionResult",
    "ProviderConfigurationError",
    "ProviderResponseError",
    "ProviderUnavailableError",
    "RATE_LIMIT_HEADERS",
    "classify_rate_limit_cause",
    "compute_retry_delay",
    "create_llm_provider",
    "extract_rate_limit_headers",
    "parse_reset_duration_seconds",
    "parse_retry_after_seconds",
    "sanitize_text",
]

