"""Backend runtime configuration."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"

# Load project-level .env (and optional backend/.env) without overriding existing OS env vars.
load_dotenv(PROJECT_ROOT / ".env", override=False)
load_dotenv(BACKEND_DIR / ".env", override=False)
DATA_DIR = Path(os.getenv("ACADEMIC_DATA_DIR", str(BACKEND_DIR / "data")))
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = Path(os.getenv("ACADEMIC_DB_PATH", str(DATA_DIR / "academic_risk.db")))
ENGINEERING_DB_PATH = Path(os.getenv("ENGINEERING_DB_PATH", str(DATA_DIR / "engineering_college.db")))
DEFAULT_SCHEMA_PATH = PROJECT_ROOT / "config" / "academic_schema.json"
ARTIFACTS_DIR = Path(os.getenv("ACADEMIC_ARTIFACTS_DIR", str(PROJECT_ROOT / "ml_pipeline" / "artifacts")))
SAMPLE_DATA_DIR = PROJECT_ROOT / "sample_data"

CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "ACADEMIC_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173",
    ).split(",")
    if origin.strip()
]

def _parse_bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


# Domain-separation feature flags
ENABLE_OULAD_RESEARCH_API = _parse_bool_env("ENABLE_OULAD_RESEARCH_API", True)
ENABLE_LEGACY_OULAD_ROOT_ALIASES = _parse_bool_env("ENABLE_LEGACY_OULAD_ROOT_ALIASES", True)
ENABLE_LEGACY_DEMO_API = _parse_bool_env("ENABLE_LEGACY_DEMO_API", False)

MAX_UPLOAD_BYTES_FALLBACK = 10 * 1024 * 1024  # 10 MB

# Ensure runtime directories exist
DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

