"""Tests for OULAD validator and duplicate row investigation."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from src.data.oulad.config import OuladPipelineConfig  # noqa: E402
from src.data.oulad.duplicate_investigation import investigate_vle_duplicates  # noqa: E402
from src.data.oulad.loader import load_core_tables  # noqa: E402
from src.data.oulad.validator import validate_oulad_tables  # noqa: E402
from tests.data.fixtures import write_mini_oulad  # noqa: E402


def test_validator_flags_imd_warning_and_ggg_zero_weight_without_failing(tmp_path: Path):
    raw_dir = write_mini_oulad(tmp_path / "raw")
    cfg = OuladPipelineConfig(raw_dir=raw_dir, output_dir=tmp_path / "out", report_path=tmp_path / "rep.md")
    tables = load_core_tables(cfg)
    report = validate_oulad_tables(tables, cfg, scan_student_vle=True)

    assert report["status"] == "passed_with_warnings"
    assert report["hard_failures"] == []
    assert any("10-20" in w for w in report["warnings"])
    assert "GGG_2014J" in report["assessment_weight_anomalies_non_exam"]
    assert report["missing_value_summary"]["studentRegistration.csv"]["date_unregistration"]["classification"] == "expected_structural"


def test_validator_detects_duplicate_pk_and_referential_error(tmp_path: Path):
    raw_dir = write_mini_oulad(tmp_path / "raw")
    si = pd.read_csv(raw_dir / "studentInfo.csv")
    pd.concat([si, si.iloc[[0]]], ignore_index=True).to_csv(raw_dir / "studentInfo.csv", index=False)

    cfg = OuladPipelineConfig(raw_dir=raw_dir, output_dir=tmp_path / "out", report_path=tmp_path / "rep.md")
    tables = load_core_tables(cfg)
    report = validate_oulad_tables(tables, cfg, scan_student_vle=False)

    assert report["status"] == "failed"
    assert any("Duplicate primary keys in studentInfo.csv" in e for e in report["hard_failures"])


def test_duplicate_investigation_distinguishes_exact_vs_different_clicks(tmp_path: Path):
    raw_dir = write_mini_oulad(tmp_path / "raw")
    cfg = OuladPipelineConfig(raw_dir=raw_dir, output_dir=tmp_path / "out", report_path=tmp_path / "rep.md", chunk_size=3)
    dup = investigate_vle_duplicates(cfg)

    assert dup["total_rows"] == 7
    assert dup["exact_full_row_duplicate_excess_rows"] == 1
    assert dup["distinct_candidate_keys_with_exact_duplicates"] == 1
    assert dup["distinct_candidate_keys_with_different_sum_click"] == 1
    assert dup["total_clicks_sensitivity"]["preserved_total_clicks"] == 33
    assert dup["total_clicks_sensitivity"]["deduplicated_exact_total_clicks"] == 32
    assert dup["chosen_policy"] == "preserve"

