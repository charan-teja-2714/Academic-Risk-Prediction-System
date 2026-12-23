"""Groq provider adapter wrapping the existing GroqExplanationClient with zero behavior drift."""

from __future__ import annotations

import random
from typing import Any

from ..config import GroqExplanationConfig
from ..groq_client import GroqExplanationClient
from .base import BaseLlmProvider, DEFAULT_MAX_RETRY_WAIT_SECONDS, ProviderCompletionResult


class GroqProvider(BaseLlmProvider):
    """Adapter implementing BaseLlmProvider over the existing GroqExplanationClient."""

    provider_name = "groq"

    def __init__(
        self,
        config: GroqExplanationConfig,
        *,
        client: GroqExplanationClient | None = None,
        sdk_client: Any | None = None,
        rng: random.Random | None = None,
        max_retry_wait_seconds: float = DEFAULT_MAX_RETRY_WAIT_SECONDS,
    ) -> None:
        self.config = config
        self.client = client or GroqExplanationClient(
            config,
            sdk_client=sdk_client,
            rng=rng,
            max_retry_wait_seconds=max_retry_wait_seconds,
        )

    @property
    def is_configured(self) -> bool:
        return self.config.is_configured

    @property
    def requested_model(self) -> str:
        return self.config.model

    @property
    def source_label(self) -> str:
        return "groq_api"

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, Any] | None = None,
    ) -> ProviderCompletionResult:
        res = self.client.generate_json(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            json_schema=json_schema,
        )
        return ProviderCompletionResult(
            content=res.content,
            model=res.model,
            attempts=res.attempts,
            latency_ms=res.latency_ms,
            usage=res.usage,
            rate_limit_events=list(res.rate_limit_events),
            provider=self.provider_name,
            requested_model=self.config.model,
            json_mode_used=True,
        )

    def list_available_models(self) -> list[str]:
        return self.client.list_available_models()

