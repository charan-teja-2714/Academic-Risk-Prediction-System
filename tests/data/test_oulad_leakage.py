"""Tests for leakage prevention: date_unregistration, Exam scores, future events, and group split isolation."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from src.data.oulad.config import OuladPipelineConfig  # noqa: E402
from src.data.oulad.feature_engineering import build_cutoff_feature_tables  # noqa: E402
from src.data.oulad.leakage_checks import LeakageCheckError, run_leakage_checks  # noqa: E402
from src.data.oulad.loader import load_core_tables  # noqa: E402
from src.data.oulad.preprocessing import build_base_enrollments, prepare_scoped_assessments  # noqa: E402
from tests.data.fixtures import write_mini_oulad  # noqa: E402


def test_leakage_checks_pass_and_enforce_split_isolation(tmp_path: Path):
    raw_dir = write_mini_oulad(tmp_path / "raw")
    cfg = OuladPipelineConfig(
        raw_dir=raw_dir,
        output_dir=tmp_path / "out",
        report_path=tmp_path / "rep.md",
        cutoff_days=(28, 60, 120),
        chunk_size=3,
        n_group_folds=2,
    )
    tables = load_core_tables(cfg)
    base, stats = build_base_enrollments(tables, config=cfg)
    asmt_defs, submissions = prepare_scoped_assessments(tables, cfg)
    cutoff_dfs, pred_cols = build_cutoff_feature_tables(
        base, tables["vle.csv"], asmt_defs, submissions, stats["split_meta_df"], cfg
    )

    result = run_leakage_checks(
        cutoff_tables=cutoff_dfs,
        predictor_columns=pred_cols,
        raw_student_info=tables["studentInfo.csv"],
        submissions_used=submissions,
        exclude_exam_assessments=True,
    )
    assert result["all_passed"] is True

    # Confirm date_unregistration, targets, id_student, and attendance are NOT predictors
    assert "date_unregistration" not in pred_cols
    assert "date_unregistration" not in cutoff_dfs[28].columns
    assert "final_result" not in pred_cols
    assert "target_binary_at_risk" not in pred_cols
    assert "id_student" not in pred_cols
    assert not any("attend" in c.lower() for c in pred_cols)

    # Confirm student 10 (enrolled in both AAA/2013J and GGG/2014J) is marked excluded_overlap in GGG/2014J
    ggg_10 = cutoff_dfs[28][(cutoff_dfs[28]["code_module"] == "GGG") & (cutoff_dfs[28]["id_student"] == 10)].iloc[0]
    assert ggg_10["split_temporal_strict"] == "excluded_overlap"


def test_leakage_checker_catches_injected_future_vle_and_unreg(tmp_path: Path):
    raw_dir = write_mini_oulad(tmp_path / "raw")
    cfg = OuladPipelineConfig(
        raw_dir=raw_dir,
        output_dir=tmp_path / "out",
        report_path=tmp_path / "rep.md",
        cutoff_days=(28, 60),
        chunk_size=3,
        n_group_folds=2,
    )
    tables = load_core_tables(cfg)
    base, stats = build_base_enrollments(tables, config=cfg)
    asmt_defs, submissions = prepare_scoped_assessments(tables, cfg)
    cutoff_dfs, pred_cols = build_cutoff_feature_tables(
        base, tables["vle.csv"], asmt_defs, submissions, stats["split_meta_df"], cfg
    )

    # Inject future VLE day (>28) into day-28 frame and ensure check raises!
    tampered = cutoff_dfs[28].copy()
    tampered.loc[0, "vle_last_click_day"] = 40.0
    tampered["date_unregistration"] = 10.0
    cutoff_dfs[28] = tampered

    with pytest.raises(LeakageCheckError):
        run_leakage_checks(
            cutoff_tables=cutoff_dfs,
            predictor_columns=[*pred_cols, "date_unregistration"],
            raw_student_info=tables["studentInfo.csv"],
            submissions_used=submissions,
            exclude_exam_assessments=True,
        )

