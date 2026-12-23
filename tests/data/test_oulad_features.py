"""Tests for enrollment keys, relational joins, cutoff filtering, target mapping, and duplicate policy."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from src.data.oulad.config import ENROLLMENT_KEY, OuladPipelineConfig  # noqa: E402
from src.data.oulad.feature_engineering import build_cutoff_feature_tables  # noqa: E402
from src.data.oulad.loader import load_core_tables  # noqa: E402
from src.data.oulad.preprocessing import build_base_enrollments, prepare_scoped_assessments  # noqa: E402
from tests.data.fixtures import write_mini_oulad  # noqa: E402


def _build(raw_dir: Path, tmp_path: Path, duplicate_policy: str = "preserve", include_banked: bool = True):
    cfg = OuladPipelineConfig(
        raw_dir=raw_dir,
        output_dir=tmp_path / "out",
        report_path=tmp_path / "rep.md",
        cutoff_days=(28, 60, 120),
        chunk_size=3,
        duplicate_policy=duplicate_policy,  # type: ignore[arg-type]
        include_banked_assessments=include_banked,
        n_group_folds=2,
    )
    tables = load_core_tables(cfg)
    base, stats = build_base_enrollments(tables, config=cfg)
    asmt_defs, submissions = prepare_scoped_assessments(tables, cfg)
    cutoff_dfs, pred_cols = build_cutoff_feature_tables(
        base, tables["vle.csv"], asmt_defs, submissions, stats["split_meta_df"], cfg
    )
    return cutoff_dfs, pred_cols, tables, submissions


def test_enrollment_key_uniqueness_and_target_mapping(tmp_path: Path):
    raw_dir = write_mini_oulad(tmp_path / "raw")
    cutoff_dfs, _, _, _ = _build(raw_dir, tmp_path)
    df28 = cutoff_dfs[28]

    assert len(df28) == 5
    assert df28.duplicated(subset=list(ENROLLMENT_KEY)).sum() == 0

    # Original final_result preserved including Withdrawn
    assert set(df28["final_result"].unique()) == {"Distinction", "Pass", "Fail", "Withdrawn"}
    row_w = df28[df28["final_result"] == "Withdrawn"].iloc[0]
    row_f = df28[df28["final_result"] == "Fail"].iloc[0]
    row_p = df28[(df28["final_result"] == "Pass") & (df28["id_student"] == 10)].iloc[0]
    row_d = df28[df28["final_result"] == "Distinction"].iloc[0]

    assert row_w["target_binary_at_risk"] == 1
    assert row_f["target_binary_at_risk"] == 1
    assert row_p["target_binary_at_risk"] == 0
    assert row_d["target_binary_at_risk"] == 0
    # imd_band '10-20' normalized to '10-20%'
    assert row_p["imd_band"] == "10-20%"


def test_assessment_join_scoped_by_module_presentation_and_ggg_zero_weight(tmp_path: Path):
    raw_dir = write_mini_oulad(tmp_path / "raw")
    cutoff_dfs, _, _, _ = _build(raw_dir, tmp_path)
    df28 = cutoff_dfs[28]

    aaa_10 = df28[(df28["code_module"] == "AAA") & (df28["id_student"] == 10)].iloc[0]
    ggg_10 = df28[(df28["code_module"] == "GGG") & (df28["id_student"] == 10)].iloc[0]

    # AAA student 10 sees ONLY assessment 101 (score 80, NOT GGG 40, NOT future 90, NOT Exam 99!)
    assert aaa_10["assess_submitted_count"] == 1
    assert aaa_10["assess_mean_score"] == 80.0
    assert aaa_10["assess_weighted_score_pct"] == 80.0

    # GGG student 10 sees ONLY assessment 201 (score 40, weight 0 -> weighted_score_pct is NaN!)
    assert ggg_10["assess_submitted_count"] == 1
    assert ggg_10["assess_mean_score"] == 40.0
    assert math.isnan(ggg_10["assess_weighted_score_pct"])

    # Student 11 submitted with '?' score -> submitted_count=1, scored_count=0, mean=NaN (NOT 0!)
    aaa_11 = df28[(df28["code_module"] == "AAA") & (df28["id_student"] == 11)].iloc[0]
    assert aaa_11["assess_submitted_count"] == 1
    assert aaa_11["assess_scored_count"] == 0
    assert math.isnan(aaa_11["assess_mean_score"])


def test_cutoff_filtering_and_duplicate_policy(tmp_path: Path):
    raw_dir = write_mini_oulad(tmp_path / "raw")
    dfs_preserve, _, _, _ = _build(raw_dir, tmp_path, duplicate_policy="preserve")
    dfs_drop, _, _, _ = _build(raw_dir, tmp_path, duplicate_policy="drop_exact")

    s10_28 = dfs_preserve[28][(dfs_preserve[28]["code_module"] == "AAA") & (dfs_preserve[28]["id_student"] == 10)].iloc[0]
    s10_60 = dfs_preserve[60][(dfs_preserve[60]["code_module"] == "AAA") & (dfs_preserve[60]["id_student"] == 10)].iloc[0]

    # Preserved: 4 + 1 + 1 (day -2) + 5 (day 20) = 11 clicks by day 28; +12 (day 45) = 23 by day 60
    assert s10_28["vle_total_clicks"] == 11
    assert s10_28["vle_pre_course_clicks"] == 6
    assert s10_60["vle_total_clicks"] == 23

    # Dropped exact dup: 4 + 1 (day -2) + 5 (day 20) = 10 clicks by day 28
    s10_28_drop = dfs_drop[28][(dfs_drop[28]["code_module"] == "AAA") & (dfs_drop[28]["id_student"] == 10)].iloc[0]
    assert s10_28_drop["vle_total_clicks"] == 10

    # Student 10 day 28 vs day 60 assessments (day 55 score=90 only visible at day 60!)
    assert s10_28["assess_submitted_count"] == 1
    assert s10_60["assess_submitted_count"] == 2
    assert s10_60["assess_latest_score"] == 90.0

    # Future date_registration (45) masked to NaN at day 28, visible at day 60!
    s12_28 = dfs_preserve[28][dfs_preserve[28]["id_student"] == 12].iloc[0]
    s12_60 = dfs_preserve[60][dfs_preserve[60]["id_student"] == 12].iloc[0]
    assert math.isnan(s12_28["date_registration"])
    assert s12_60["date_registration"] == 45

