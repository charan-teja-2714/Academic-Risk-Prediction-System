"""Environment-driven configuration for Groq natural-language SHAP explanations.

Never hardcode API keys or expose credentials to frontend code.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_DOTENV_PATHS: tuple[Path, ...] = (
    PROJECT_ROOT / ".env",
    PROJECT_ROOT / "backend" / ".env",
)


def load_project_env(env_paths: tuple[Path, ...] = DEFAULT_DOTENV_PATHS) -> list[Path]:
    """Load key=value pairs from project .env file(s) without overriding existing OS env vars."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        return []

    loaded: list[Path] = []
    for path in env_paths:
        if path.is_file():
            load_dotenv(dotenv_path=path, override=False)
            loaded.append(path)
    return loaded

SUPPORTED_PROVIDERS: tuple[str, ...] = ("groq", "openrouter")
DEFAULT_LLM_PROVIDER = "groq"
DEFAULT_OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# Verified live against Groq /openai/v1/models (2026-12-22).
# Overridable via GROQ_MODEL environment variable without code changes.
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"
RECOMMENDED_PRODUCTION_MODELS: tuple[str, ...] = (
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3.8-27b",
)
PROMPT_VERSION = "1.1.0"
CALIBRATION_STATUS = "uncalibrated"
CALIBRATION_WARNING = (
    "Calibration limitation: the displayed model probabilities have not yet been independently "
    "calibrated and should be treated as relative model estimates rather than exact empirical frequencies."
)


def _parse_int(name: str, default: int, minimum: int = 0) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        val = int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be an integer; got {raw!r}") from exc
    if val < minimum:
        raise ValueError(f"Environment variable {name} must be >= {minimum}; got {val}")
    return val


def _parse_float(name: str, default: float, minimum: float = 0.0, maximum: float | None = None) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        val = float(raw.strip())
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be a number; got {raw!r}") from exc
    if val < minimum or (maximum is not None and val > maximum):
        bound = f"[{minimum}, {maximum}]" if maximum is not None else f">= {minimum}"
        raise ValueError(f"Environment variable {name} must be in {bound}; got {val}")
    return val


@dataclass(frozen=True)
class GroqExplanationConfig:
    """Configuration for Groq API calls and deterministic fallback behavior."""

    api_key: str | None = field(default=None, repr=False)
    model: str = DEFAULT_GROQ_MODEL
    timeout_seconds: float = 30.0
    max_retries: int = 2
    retry_backoff_seconds: float = 1.0
    temperature: float = 0.1
    max_tokens: int = 1500
    response_format_mode: str = "json_object"
    reasoning_effort: str | None = None
    base_url: str | None = None
    allow_fallback: bool = True

    def __post_init__(self) -> None:
        if not self.model or not self.model.strip():
            raise ValueError("model must be a non-empty string.")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be > 0.")
        if self.max_retries < 0:
            raise ValueError("max_retries must be >= 0.")
        if self.retry_backoff_seconds < 0:
            raise ValueError("retry_backoff_seconds must be >= 0.")
        if not (0.0 <= self.temperature <= 2.0):
            raise ValueError("temperature must be between 0.0 and 2.0.")
        if self.max_tokens <= 0:
            raise ValueError("max_tokens must be > 0.")
        if self.response_format_mode not in {"json_object", "json_schema"}:
            raise ValueError("response_format_mode must be 'json_object' or 'json_schema'.")

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key and self.api_key.strip())

    @classmethod
    def from_env(cls, load_dotenv_files: bool = True, env_paths: tuple[Path, ...] = DEFAULT_DOTENV_PATHS) -> GroqExplanationConfig:
        """Load configuration from .env (if present) and environment variables without exposing secrets."""
        if load_dotenv_files:
            load_project_env(env_paths=env_paths)
        raw_key = os.environ.get("GROQ_API_KEY")
        api_key = raw_key.strip() if raw_key and raw_key.strip() else None
        model = (os.environ.get("GROQ_MODEL") or DEFAULT_GROQ_MODEL).strip()
        response_mode = (os.environ.get("GROQ_RESPONSE_FORMAT_MODE") or "json_object").strip()
        raw_base_url = os.environ.get("GROQ_BASE_URL")
        base_url = raw_base_url.strip() if raw_base_url and raw_base_url.strip() else None
        raw_effort = os.environ.get("GROQ_REASONING_EFFORT")
        reasoning_effort = raw_effort.strip().lower() if raw_effort and raw_effort.strip() else None
        allow_fb_raw = (os.environ.get("GROQ_ALLOW_FALLBACK") or "true").strip().lower()
        allow_fallback = allow_fb_raw not in {"0", "false", "no"}

        return cls(
            api_key=api_key,
            model=model,
            timeout_seconds=_parse_float("GROQ_TIMEOUT_SECONDS", 30.0, minimum=1.0, maximum=300.0),
            max_retries=_parse_int("GROQ_MAX_RETRIES", 2, minimum=0),
            retry_backoff_seconds=_parse_float("GROQ_RETRY_BACKOFF_SECONDS", 1.0, minimum=0.0, maximum=60.0),
            temperature=_parse_float("GROQ_TEMPERATURE", 0.1, minimum=0.0, maximum=2.0),
            max_tokens=_parse_int("GROQ_MAX_TOKENS", 1500, minimum=128),
            response_format_mode=response_mode,
            reasoning_effort=reasoning_effort,
            base_url=base_url,
            allow_fallback=allow_fallback,
        )

    def safe_summary(self) -> dict[str, object]:
        """Return non-secret configuration metadata safe for logs and reports."""
        return {
            "provider": "groq",
            "api_key_configured": self.is_configured,
            "model": self.model,
            "timeout_seconds": self.timeout_seconds,
            "max_retries": self.max_retries,
            "retry_backoff_seconds": self.retry_backoff_seconds,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "response_format_mode": self.response_format_mode,
            "reasoning_effort": self.reasoning_effort,
            "allow_fallback": self.allow_fallback,
            "prompt_version": PROMPT_VERSION,
        }


@dataclass(frozen=True)
class OpenRouterExplanationConfig:
    """Configuration for OpenRouter OpenAI-compatible API calls and fallback behavior.

    No free model is hardcoded as permanently available; configure OPENROUTER_MODEL explicitly.
    """

    api_key: str | None = field(default=None, repr=False)
    model: str | None = None
    base_url: str = DEFAULT_OPENROUTER_BASE_URL
    timeout_seconds: float = 30.0
    max_retries: int = 2
    retry_backoff_seconds: float = 1.0
    max_retry_wait_seconds: float = 60.0
    temperature: float = 0.1
    max_tokens: int = 1500
    response_format_mode: str = "json_object"
    allow_fallback: bool = True
    http_referer: str | None = None
    app_title: str | None = None

    def __post_init__(self) -> None:
        if not self.base_url or not self.base_url.strip():
            raise ValueError("base_url must be a non-empty URL.")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be > 0.")
        if self.max_retries < 0:
            raise ValueError("max_retries must be >= 0.")
        if self.retry_backoff_seconds < 0:
            raise ValueError("retry_backoff_seconds must be >= 0.")
        if self.max_retry_wait_seconds < 0:
            raise ValueError("max_retry_wait_seconds must be >= 0.")
        if not (0.0 <= self.temperature <= 2.0):
            raise ValueError("temperature must be between 0.0 and 2.0.")
        if self.max_tokens <= 0:
            raise ValueError("max_tokens must be > 0.")
        if self.response_format_mode not in {"json_object", "json_schema"}:
            raise ValueError("response_format_mode must be 'json_object' or 'json_schema'.")

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key and self.api_key.strip() and self.model and self.model.strip())

    @classmethod
    def from_env(
        cls,
        load_dotenv_files: bool = True,
        env_paths: tuple[Path, ...] = DEFAULT_DOTENV_PATHS,
    ) -> OpenRouterExplanationConfig:
        """Load OpenRouter settings from .env (if present) and OS env vars without exposing secrets."""
        if load_dotenv_files:
            load_project_env(env_paths=env_paths)
        raw_key = os.environ.get("OPENROUTER_API_KEY")
        api_key = raw_key.strip() if raw_key and raw_key.strip() else None
        raw_model = os.environ.get("OPENROUTER_MODEL")
        model = raw_model.strip() if raw_model and raw_model.strip() else None
        base_url = (os.environ.get("OPENROUTER_BASE_URL") or DEFAULT_OPENROUTER_BASE_URL).strip()
        response_mode = (os.environ.get("OPENROUTER_RESPONSE_FORMAT_MODE") or "json_object").strip()
        raw_referer = os.environ.get("OPENROUTER_HTTP_REFERER") or os.environ.get("HTTP_REFERER")
        http_referer = raw_referer.strip() if raw_referer and raw_referer.strip() else None
        raw_title = os.environ.get("OPENROUTER_APP_TITLE") or os.environ.get("X_OPENROUTER_TITLE")
        app_title = raw_title.strip() if raw_title and raw_title.strip() else None
        allow_fb_raw = (os.environ.get("OPENROUTER_ALLOW_FALLBACK") or "true").strip().lower()
        allow_fallback = allow_fb_raw not in {"0", "false", "no"}

        return cls(
            api_key=api_key,
            model=model,
            base_url=base_url,
            timeout_seconds=_parse_float("OPENROUTER_TIMEOUT", 30.0, minimum=1.0, maximum=300.0),
            max_retries=_parse_int("OPENROUTER_MAX_RETRIES", 2, minimum=0),
            retry_backoff_seconds=_parse_float("OPENROUTER_RETRY_BACKOFF_SECONDS", 1.0, minimum=0.0, maximum=60.0),
            max_retry_wait_seconds=_parse_float("OPENROUTER_MAX_RETRY_WAIT_SECONDS", 60.0, minimum=0.0, maximum=300.0),
            temperature=_parse_float("OPENROUTER_TEMPERATURE", 0.1, minimum=0.0, maximum=2.0),
            max_tokens=_parse_int("OPENROUTER_MAX_TOKENS", 1500, minimum=128),
            response_format_mode=response_mode,
            allow_fallback=allow_fallback,
            http_referer=http_referer,
            app_title=app_title,
        )

    def safe_summary(self) -> dict[str, object]:
        """Return non-secret configuration metadata safe for logs and reports."""
        return {
            "provider": "openrouter",
            "api_key_configured": bool(self.api_key and self.api_key.strip()),
            "model": self.model,
            "model_configured": bool(self.model and self.model.strip()),
            "base_url": self.base_url,
            "timeout_seconds": self.timeout_seconds,
            "max_retries": self.max_retries,
            "retry_backoff_seconds": self.retry_backoff_seconds,
            "max_retry_wait_seconds": self.max_retry_wait_seconds,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "response_format_mode": self.response_format_mode,
            "allow_fallback": self.allow_fallback,
            "http_referer_configured": bool(self.http_referer),
            "app_title_configured": bool(self.app_title),
            "prompt_version": PROMPT_VERSION,
        }


def resolve_provider_name(
    provider_override: str | None = None,
    *,
    load_dotenv_files: bool = True,
    env_paths: tuple[Path, ...] = DEFAULT_DOTENV_PATHS,
) -> str:
    """Resolve active LLM provider ('groq' or 'openrouter') from override or LLM_PROVIDER env var."""
    if load_dotenv_files:
        load_project_env(env_paths=env_paths)
    raw = provider_override if provider_override is not None else os.environ.get("LLM_PROVIDER")
    name = (raw or DEFAULT_LLM_PROVIDER).strip().lower()
    if name not in SUPPORTED_PROVIDERS:
        raise ValueError(
            f"Unsupported LLM_PROVIDER {name!r}. Supported values: {', '.join(SUPPORTED_PROVIDERS)}."
        )
    return name


def load_provider_config(
    provider_override: str | None = None,
    *,
    load_dotenv_files: bool = True,
    env_paths: tuple[Path, ...] = DEFAULT_DOTENV_PATHS,
) -> GroqExplanationConfig | OpenRouterExplanationConfig:
    """Load the config object for the selected LLM provider."""
    provider = resolve_provider_name(
        provider_override,
        load_dotenv_files=load_dotenv_files,
        env_paths=env_paths,
    )
    if provider == "groq":
        return GroqExplanationConfig.from_env(load_dotenv_files=False)
    return OpenRouterExplanationConfig.from_env(load_dotenv_files=False)

