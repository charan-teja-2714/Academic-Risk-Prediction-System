"""Configurable academic data schema management backed by SQLite."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import DEFAULT_SCHEMA_PATH
from app.database import get_conn
from app.models.schemas import AcademicSchemaConfig


def _load_default_schema_dict() -> dict[str, Any]:
    with DEFAULT_SCHEMA_PATH.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def ensure_schema_seeded(db_path: Path | None = None) -> dict[str, Any]:
    """Ensure SQLite holds a schema configuration, seeding from default JSON if empty."""
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT schema_json FROM schema_configs WHERE id = 1").fetchone()
        if row:
            return json.loads(row["schema_json"])
        default_schema = _load_default_schema_dict()
        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            "INSERT INTO schema_configs (id, schema_version, schema_json, updated_at) VALUES (1, ?, ?, ?)",
            (default_schema.get("schema_version", "1.0.0"), json.dumps(default_schema), now),
        )
        return default_schema


def get_active_schema(db_path: Path | None = None) -> dict[str, Any]:
    return ensure_schema_seeded(db_path)


def update_active_schema(payload: AcademicSchemaConfig, db_path: Path | None = None) -> dict[str, Any]:
    """Validate required structural invariants and persist updated schema config."""
    names = [col.name for col in payload.columns]
    if len(names) != len(set(names)):
        raise ValueError("Duplicate column names found in schema configuration.")
    if "student_id" not in names:
        raise ValueError("Schema configuration must retain the 'student_id' identifier column.")

    # Bump patch version string cleanly if unchanged to reflect modification auditability
    data = payload.model_dump()
    now = datetime.now(timezone.utc).isoformat()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO schema_configs (id, schema_version, schema_json, updated_at)
            VALUES (1, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                schema_version = excluded.schema_version,
                schema_json = excluded.schema_json,
                updated_at = excluded.updated_at
            """,
            (data["schema_version"], json.dumps(data), now),
        )
    return data


def reset_schema_to_default(db_path: Path | None = None) -> dict[str, Any]:
    default_schema = _load_default_schema_dict()
    now = datetime.now(timezone.utc).isoformat()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO schema_configs (id, schema_version, schema_json, updated_at)
            VALUES (1, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                schema_version = excluded.schema_version,
                schema_json = excluded.schema_json,
                updated_at = excluded.updated_at
            """,
            (default_schema.get("schema_version", "1.0.0"), json.dumps(default_schema), now),
        )
    return default_schema

