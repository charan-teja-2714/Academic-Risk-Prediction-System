"""Versioned, transactional SQLite migration runner for the Engineering College domain.

Design notes:
- Tracks applied migrations in `schema_migrations` with lowercase SHA-256 checksums.
- Splits SQL statements explicitly (avoiding sqlite3.executescript()'s implicit COMMIT) so
  every migration runs atomically inside `BEGIN IMMEDIATE ... COMMIT` / `ROLLBACK`.
- Refuses to alter already-applied migrations whose checksum no longer matches.
- Refuses to run against the protected OULAD/legacy database (`academic_risk.db`).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from .db import get_engineering_connection, resolve_engineering_db_path

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
MIGRATION_FILE_RE = re.compile(r"^(\d{4})_([a-z0-9_]+)\.sql$")

SCHEMA_MIGRATIONS_DDL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version         TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    checksum_sha256 TEXT NOT NULL CHECK (length(checksum_sha256) = 64 AND checksum_sha256 NOT GLOB '*[^a-f0-9]*'),
    applied_at      TEXT NOT NULL
)
"""


@dataclass(frozen=True)
class MigrationFile:
    version: str
    name: str
    path: Path
    sql: str
    checksum_sha256: str


@dataclass(frozen=True)
class MigrationResult:
    db_path: Path
    applied_now: list[str] = field(default_factory=list)
    already_applied: list[str] = field(default_factory=list)
    current_version: str | None = None


def _utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def split_sql_statements(sql: str) -> list[str]:
    """Split SQL text into individual executable statements while honoring quotes & line comments."""
    # Strip `-- ...` line comments outside quoted strings safely.
    cleaned_lines: list[str] = []
    for line in sql.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("--"):
            continue
        cleaned_lines.append(line)
    cleaned = "\n".join(cleaned_lines)

    statements: list[str] = []
    buf: list[str] = []
    for ch in cleaned:
        buf.append(ch)
        if ch == ";":
            candidate = "".join(buf)
            if sqlite3.complete_statement(candidate):
                stmt = candidate.strip()
                if stmt and stmt != ";":
                    statements.append(stmt)
                buf.clear()
    trailing = "".join(buf).strip()
    if trailing:
        statements.append(trailing)
    return statements


def discover_migrations(migrations_dir: Path | None = None) -> list[MigrationFile]:
    """Discover and validate ordered NNNN_name.sql migration files."""
    target_dir = migrations_dir or MIGRATIONS_DIR
    if not target_dir.is_dir():
        raise FileNotFoundError(f"Migrations directory not found: {target_dir}")

    found: dict[str, MigrationFile] = {}
    for p in sorted(target_dir.glob("*.sql")):
        match = MIGRATION_FILE_RE.match(p.name)
        if not match:
            raise ValueError(f"Invalid migration filename format '{p.name}'; expected NNNN_name.sql")
        version, name = match.group(1), match.group(2)
        if version in found:
            raise ValueError(f"Duplicate migration version '{version}' in {target_dir}")
        sql = p.read_text(encoding="utf-8")
        found[version] = MigrationFile(
            version=version,
            name=name,
            path=p,
            sql=sql,
            checksum_sha256=_sha256_text(sql),
        )
    return [found[v] for v in sorted(found)]


def get_applied_migrations(conn: sqlite3.Connection) -> dict[str, tuple[str, str, str]]:
    """Return {version: (name, checksum_sha256, applied_at)} from schema_migrations."""
    conn.execute(SCHEMA_MIGRATIONS_DDL)
    rows = conn.execute(
        "SELECT version, name, checksum_sha256, applied_at FROM schema_migrations ORDER BY version"
    ).fetchall()
    return {r["version"]: (r["name"], r["checksum_sha256"], r["applied_at"]) for r in rows}


def run_migrations(
    db_path: Path | str | None = None,
    *,
    migrations_dir: Path | None = None,
) -> MigrationResult:
    """Apply all pending migrations atomically to the isolated engineering SQLite database."""
    target = resolve_engineering_db_path(db_path)
    migrations = discover_migrations(migrations_dir)

    conn = get_engineering_connection(target)
    applied_now: list[str] = []
    already_applied: list[str] = []
    try:
        applied = get_applied_migrations(conn)
        for mig in migrations:
            if mig.version in applied:
                existing_name, existing_checksum, _ = applied[mig.version]
                if existing_checksum != mig.checksum_sha256:
                    raise RuntimeError(
                        f"Migration checksum mismatch for version '{mig.version}' ({existing_name}): "
                        f"applied={existing_checksum}, disk={mig.checksum_sha256}. "
                        "Never modify already-applied migrations; create a new migration version instead."
                    )
                already_applied.append(mig.version)
                continue

            statements = split_sql_statements(mig.sql)
            try:
                conn.execute("BEGIN IMMEDIATE")
                for stmt in statements:
                    conn.execute(stmt)
                conn.execute(
                    "INSERT INTO schema_migrations (version, name, checksum_sha256, applied_at) "
                    "VALUES (?, ?, ?, ?)",
                    (mig.version, mig.name, mig.checksum_sha256, _utc_now_iso()),
                )
                conn.execute("COMMIT")
                applied_now.append(mig.version)
            except Exception as exc:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise RuntimeError(
                    f"Migration '{mig.version}_{mig.name}' failed and was rolled back cleanly: {exc}"
                ) from exc

        final_versions = sorted(set(already_applied) | set(applied_now))
        return MigrationResult(
            db_path=target,
            applied_now=applied_now,
            already_applied=already_applied,
            current_version=final_versions[-1] if final_versions else None,
        )
    finally:
        conn.close()


if __name__ == "__main__":
    result = run_migrations()
    print(
        f"Engineering DB migrated: {result.db_path} | "
        f"applied_now={result.applied_now} | "
        f"already_applied={result.already_applied} | "
        f"current_version={result.current_version}"
    )

