"""Engineering-college data utilities (strictly isolated from OULAD)."""

from .config_validator import (
    DEFAULT_SCHEMA_PATH,
    ConfigValidationResult,
    ValidationIssue,
    compute_canonical_config_checksum,
    load_config_schema,
    validate_assignment_ranges_non_overlapping,
    validate_config_file,
    validate_institution_config,
    validate_typed_json_payload,
)
from .db import (
    DEFAULT_ENGINEERING_DB_PATH,
    engineering_db_session,
    get_engineering_connection,
    resolve_engineering_db_path,
)
from .migrator import MigrationResult, discover_migrations, run_migrations

__all__ = [
    "DEFAULT_ENGINEERING_DB_PATH",
    "DEFAULT_SCHEMA_PATH",
    "ConfigValidationResult",
    "MigrationResult",
    "ValidationIssue",
    "compute_canonical_config_checksum",
    "discover_migrations",
    "engineering_db_session",
    "get_engineering_connection",
    "load_config_schema",
    "resolve_engineering_db_path",
    "run_migrations",
    "validate_assignment_ranges_non_overlapping",
    "validate_config_file",
    "validate_institution_config",
    "validate_typed_json_payload",
]

