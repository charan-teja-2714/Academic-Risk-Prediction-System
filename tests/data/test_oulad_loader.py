"""Tests for OULAD loader: missing files and invalid schemas."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from src.data.oulad.config import OuladPipelineConfig  # noqa: E402
from src.data.oulad.loader import OuladDataError, iter_student_vle_chunks, load_core_tables  # noqa: E402
from tests.data.fixtures import write_mini_oulad  # noqa: E402


def test_missing_csv_file_raises_clear_error(tmp_path: Path):
    raw_dir = write_mini_oulad(tmp_path / "raw")
    (raw_dir / "courses.csv").unlink()
    cfg = OuladPipelineConfig(raw_dir=raw_dir, output_dir=tmp_path / "out", report_path=tmp_path / "rep.md")

    with pytest.raises(OuladDataError, match="courses.csv"):
        load_core_tables(cfg)


def test_invalid_schema_missing_required_column_raises(tmp_path: Path):
    raw_dir = write_mini_oulad(tmp_path / "raw")
    bad_info = pd.read_csv(raw_dir / "studentInfo.csv").drop(columns=["final_result"])
    bad_info.to_csv(raw_dir / "studentInfo.csv", index=False)
    cfg = OuladPipelineConfig(raw_dir=raw_dir, output_dir=tmp_path / "out", report_path=tmp_path / "rep.md")

    with pytest.raises(OuladDataError, match="final_result"):
        load_core_tables(cfg)


def test_chunked_student_vle_reader_validates_schema(tmp_path: Path):
    raw_dir = write_mini_oulad(tmp_path / "raw")
    bad_vle = pd.read_csv(raw_dir / "studentVle.csv").drop(columns=["sum_click"])
    bad_vle.to_csv(raw_dir / "studentVle.csv", index=False)
    cfg = OuladPipelineConfig(raw_dir=raw_dir, output_dir=tmp_path / "out", report_path=tmp_path / "rep.md", chunk_size=2)

    with pytest.raises(OuladDataError, match="sum_click"):
        list(iter_student_vle_chunks(cfg))

