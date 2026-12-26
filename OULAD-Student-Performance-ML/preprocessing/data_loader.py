"""Read-only, schema-validated CSV loaders for OULAD (chunked for studentVle.csv)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Iterator

import pandas as pd

from config import (
    ENROLLMENT_KEY,
    EXPECTED_OULAD_FILES,
    REQUIRED_COLUMNS,
    OuladPipelineConfig,
)

logger = logging.getLogger(__name__)


class OuladDataError(ValueError):
    """Raised when an expected OULAD file is missing or violates its column schema."""


def validate_raw_files_exist(
    raw_dir: Path,
    expected_files: tuple[str, ...] = EXPECTED_OULAD_FILES,
) -> None:
    """Verify the raw OULAD directory and every expected CSV exist."""
    if not raw_dir.exists() or not raw_dir.is_dir():
        raise OuladDataError(f"OULAD raw directory not found: {raw_dir}")

    missing = [name for name in expected_files if not (raw_dir / name).is_file()]
    if missing:
        raise OuladDataError(
            f"Missing expected OULAD CSV file(s) in {raw_dir}: {', '.join(missing)}"
        )


def validate_columns(actual_columns: list[str], table_name: str) -> None:
    """Ensure every required column is present in the given CSV table."""
    required = REQUIRED_COLUMNS.get(table_name)
    if not required:
        raise OuladDataError(f"No schema definition registered for table: {table_name}")

    actual_set = set(actual_columns)
    missing = [col for col in required if col not in actual_set]
    if missing:
        raise OuladDataError(
            f"Invalid schema in {table_name}: missing required column(s) {', '.join(missing)}. "
            f"Found: {', '.join(actual_columns)}"
        )


def _read_csv_checked(file_path: Path, table_name: str, na_tokens: tuple[str, ...]) -> pd.DataFrame:
    df = pd.read_csv(
        file_path,
        encoding="utf-8-sig",
        na_values=list(na_tokens),
        keep_default_na=True,
        low_memory=False,
    )
    validate_columns([str(c) for c in df.columns], table_name)
    if df.empty:
        raise OuladDataError(f"Table {table_name} loaded 0 rows from {file_path}")
    logger.info("Loaded %s: %d rows x %d cols", table_name, len(df), df.shape[1])
    return df


def load_core_tables(config: OuladPipelineConfig) -> dict[str, pd.DataFrame]:
    """Load and schema-check all 6 non-VLE-log OULAD CSV tables (read-only)."""
    validate_raw_files_exist(config.raw_dir)
    core_files = [name for name in EXPECTED_OULAD_FILES if name != "studentVle.csv"]
    tables: dict[str, pd.DataFrame] = {}
    for name in core_files:
        tables[name] = _read_csv_checked(config.raw_dir / name, name, config.na_tokens)

    # Validate studentVle.csv header immediately without loading rows into RAM
    vle_path = config.raw_dir / "studentVle.csv"
    header_df = pd.read_csv(vle_path, encoding="utf-8-sig", nrows=0)
    validate_columns([str(c) for c in header_df.columns], "studentVle.csv")
    logger.info(
        "Validated header of studentVle.csv (size=%.2f MB)",
        vle_path.stat().st_size / (1024 * 1024),
    )
    return tables


def iter_student_vle_chunks(
    config: OuladPipelineConfig,
    usecols: list[str] | None = None,
) -> Iterator[pd.DataFrame]:
    """Stream studentVle.csv in fixed-size chunks without reading the full file into memory."""
    vle_path = config.raw_dir / "studentVle.csv"
    if not vle_path.is_file():
        raise OuladDataError(f"Missing required file: {vle_path}")

    header_df = pd.read_csv(vle_path, encoding="utf-8-sig", nrows=0)
    validate_columns([str(c) for c in header_df.columns], "studentVle.csv")

    reader = pd.read_csv(
        vle_path,
        encoding="utf-8-sig",
        usecols=usecols,
        na_values=list(config.na_tokens),
        keep_default_na=True,
        dtype={
            "code_module": "object",
            "code_presentation": "object",
        }
        if usecols is None
        else None,
        chunksize=config.chunk_size,
        low_memory=False,
    )
    for chunk in reader:
        yield chunk


def load_registration_eligibility(raw_registration_path: Path) -> pd.DataFrame:
    """Load ONLY enrollment keys and date_unregistration for Cohort B eligibility filtering.

    date_unregistration is strictly dropped after filtering and never used as a feature.
    """
    reg = pd.read_csv(
        raw_registration_path,
        usecols=[*ENROLLMENT_KEY, "date_unregistration"],
        na_values=["?", ""],
        keep_default_na=True,
    )
    if reg.duplicated(subset=list(ENROLLMENT_KEY)).any():
        raise ValueError("Duplicate enrollment keys detected in studentRegistration.csv")
    return reg


def load_cutoff_dataset(processed_dir: Path, cutoff_day: int) -> pd.DataFrame:
    """Load a preprocessed OULAD cutoff feature CSV and verify unique enrollment keys."""
    path = processed_dir / f"features_day_{cutoff_day}.csv"
    if not path.is_file():
        raise FileNotFoundError(f"Processed OULAD cutoff file not found: {path}")
    df = pd.read_csv(path, low_memory=False)
    if df.duplicated(subset=list(ENROLLMENT_KEY)).any():
        raise ValueError(f"Duplicate enrollment keys in {path}")
    return df


def inspect_raw_tables(config: OuladPipelineConfig) -> dict[str, Any]:
    """Inspect core OULAD tables and studentVle.csv header (rows, columns, missing values)."""
    tables = load_core_tables(config)
    summary: dict[str, Any] = {}
    for name, df in tables.items():
        missing_by_col = {col: int(cnt) for col, cnt in df.isna().sum().items() if cnt > 0}
        summary[name] = {
            "rows": int(len(df)),
            "columns": list(df.columns),
            "column_count": int(df.shape[1]),
            "missing_values": missing_by_col,
        }
    vle_path = config.raw_dir / "studentVle.csv"
    header_cols = [str(c) for c in pd.read_csv(vle_path, encoding="utf-8-sig", nrows=0).columns]
    summary["studentVle.csv"] = {
        "file_size_mb": round(vle_path.stat().st_size / (1024 * 1024), 2),
        "columns": header_cols,
        "column_count": len(header_cols),
        "note": "Streamed in chunks during preprocessing; not loaded into RAM during inspection.",
    }
    return summary

