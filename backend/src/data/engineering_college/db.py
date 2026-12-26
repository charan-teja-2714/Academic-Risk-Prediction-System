"""Centralized SQLite connection management for the Engineering College domain.

Strict isolation guarantees:
- Defaults exclusively to ENGINEERING_DB_PATH (backend/data/engineering_college.db).
- Refuses to open, initialize, or migrate the existing OULAD/legacy database (academic_risk.db).
- Enables PRAGMA foreign_keys = ON, WAL mode, and busy_timeout on EVERY connection.
- Uses isolation_level=None for explicit BEGIN / BEGIN IMMEDIATE / COMMIT / ROLLBACK control.
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

PROJECT_ROOT = Path(__file__).resolve().parents[4]
BACKEND_DIR = PROJECT_ROOT / "backend"
DEFAULT_DATA_DIR = Path(os.getenv("ACADEMIC_DATA_DIR", str(BACKEND_DIR / "data")))
DEFAULT_OULAD_DB_PATH = Path(os.getenv("ACADEMIC_DB_PATH", str(DEFAULT_DATA_DIR / "academic_risk.db")))
DEFAULT_ENGINEERING_DB_PATH = Path(
    os.getenv("ENGINEERING_DB_PATH", str(DEFAULT_DATA_DIR / "engineering_college.db"))
)
DEFAULT_BUSY_TIMEOUT_MS = 5000


def resolve_engineering_db_path(db_path: Path | str | None = None) -> Path:
    """Resolve the target engineering SQLite path and reject OULAD/legacy database paths."""
    target = Path(db_path) if db_path is not None else DEFAULT_ENGINEERING_DB_PATH
    resolved_target = target.resolve()
    resolved_oulad = DEFAULT_OULAD_DB_PATH.resolve()
    if resolved_target == resolved_oulad or resolved_target.name.lower() == "academic_risk.db":
        raise ValueError(
            f"Refusing to access protected OULAD/legacy database path: {resolved_target}. "
            "Engineering college operations must use a separate database file (engineering_college.db)."
        )
    return resolved_target


def get_engineering_connection(
    db_path: Path | str | None = None,
    *,
    busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
) -> sqlite3.Connection:
    """Open a configured SQLite connection with mandatory FK enforcement and explicit transactions."""
    target = resolve_engineering_db_path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), isolation_level=None, timeout=busy_timeout_ms / 1000.0)
    conn.row_factory = sqlite3.Row
    conn.execute(f"PRAGMA busy_timeout = {int(busy_timeout_ms)};")
    conn.execute("PRAGMA foreign_keys = ON;")
    # Configure WAL mode (safe no-op if already WAL; skipped only on in-memory DBs).
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


@contextmanager
def engineering_db_session(
    db_path: Path | str | None = None,
    *,
    immediate: bool = False,
    busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
) -> Iterator[sqlite3.Connection]:
    """Manage an explicit atomic transaction (BEGIN or BEGIN IMMEDIATE)."""
    conn = get_engineering_connection(db_path, busy_timeout_ms=busy_timeout_ms)
    begin_stmt = "BEGIN IMMEDIATE" if immediate else "BEGIN"
    try:
        conn.execute(begin_stmt)
        yield conn
        conn.execute("COMMIT")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()

