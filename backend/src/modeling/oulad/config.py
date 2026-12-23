"""Configuration constants for OULAD leakage-safe baseline experiments."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

PROJECT_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_PROCESSED_DIR = PROJECT_ROOT / "backend" / "data" / "processed" / "oulad"
DEFAULT_DEDUP_DIR = PROJECT_ROOT / "backend" / "data" / "processed" / "oulad_dedup_exact"
DEFAULT_NO_BANKED_DIR = PROJECT_ROOT / "backend" / "data" / "processed" / "oulad_no_banked"
DEFAULT_RAW_REG_PATH = PROJECT_ROOT / "backend" / "data" / "raw" / "oulad" / "studentRegistration.csv"
DEFAULT_MODEL_DIR = PROJECT_ROOT / "backend" / "models" / "oulad"
DEFAULT_REPORT_DIR = PROJECT_ROOT / "reports" / "oulad_modeling"

CUTOFF_DAYS: tuple[int, ...] = (28, 60, 90, 120)
MULTICLASS_LABELS: tuple[str, ...] = ("Distinction", "Pass", "Fail", "Withdrawn")
BINARY_LABELS: tuple[int, ...] = (0, 1)  # 0=Not At Risk (Pass/Distinction), 1=At Risk (Fail/Withdrawn)

IDENTIFIER_COLUMNS: frozenset[str] = frozenset({"id_student", "code_module", "code_presentation"})
TARGET_COLUMNS: frozenset[str] = frozenset({"final_result", "target_binary_at_risk"})
SPLIT_COLUMNS: frozenset[str] = frozenset(
    {"split_group_holdout", "split_group_kfold_5", "split_temporal_strict"}
)
PROHIBITED_COLUMNS: frozenset[str] = (
    IDENTIFIER_COLUMNS
    | TARGET_COLUMNS
    | SPLIT_COLUMNS
    | frozenset({"date_unregistration", "attendance", "attendance_pct"})
)

# Explicit positive allowlist reviewed from actual processed CSV schema (57 features)
REVIEWED_CATEGORICAL_FEATURES: tuple[str, ...] = (
    "gender",
    "region",
    "highest_education",
    "imd_band",
    "age_band",
    "disability",
)

REVIEWED_NUMERIC_FEATURES: tuple[str, ...] = (
    "num_of_prev_attempts",
    "studied_credits",
    "module_presentation_length",
    "date_registration",
    "vle_total_clicks",
    "vle_active_days",
    "vle_distinct_resources",
    "vle_distinct_activity_types",
    "vle_pre_course_clicks",
    "vle_recent_clicks_14d",
    "vle_recent_active_days_14d",
    "vle_first_click_day",
    "vle_last_click_day",
    "vle_days_since_last_click",
    "has_vle_activity",
    "vle_clicks_dataplus",
    "vle_clicks_dualpane",
    "vle_clicks_externalquiz",
    "vle_clicks_folder",
    "vle_clicks_forumng",
    "vle_clicks_glossary",
    "vle_clicks_homepage",
    "vle_clicks_htmlactivity",
    "vle_clicks_oucollaborate",
    "vle_clicks_oucontent",
    "vle_clicks_ouelluminate",
    "vle_clicks_ouwiki",
    "vle_clicks_page",
    "vle_clicks_questionnaire",
    "vle_clicks_quiz",
    "vle_clicks_repeatactivity",
    "vle_clicks_resource",
    "vle_clicks_sharedsubpage",
    "vle_clicks_subpage",
    "vle_clicks_url",
    "assess_submitted_count",
    "assess_scored_count",
    "assess_banked_count",
    "assess_mean_score",
    "assess_min_score",
    "assess_max_score",
    "assess_score_std",
    "assess_latest_score",
    "assess_latest_submit_day",
    "assess_due_submitted_count",
    "assess_late_submitted_count",
    "assess_avg_days_early_or_late",
    "assess_weighted_score_pct",
    "has_assessment_submission",
    "assess_due_count_by_cutoff",
    "assess_completion_ratio",
)

CLICK_FEATURE_PREFIXES: tuple[str, ...] = ("vle_total_clicks", "vle_pre_course_clicks", "vle_recent_clicks_14d", "vle_clicks_")

MODEL_NAMES: tuple[str, ...] = (
    "dummy_stratified",
    "logistic_regression",
    "logistic_regression_balanced",
    "random_forest",
    "random_forest_balanced",
    "hist_gradient_boosting",
    "xgboost",
)

ClickTransformMode = Literal["none", "log1p", "clip_p99"]
CohortMode = Literal["all_enrollments", "active_at_cutoff"]
TaskMode = Literal["multiclass", "binary"]


@dataclass(frozen=True)
class ModelingConfig:
    processed_dir: Path = DEFAULT_PROCESSED_DIR
    dedup_dir: Path = DEFAULT_DEDUP_DIR
    no_banked_dir: Path = DEFAULT_NO_BANKED_DIR
    raw_registration_path: Path = DEFAULT_RAW_REG_PATH
    model_dir: Path = DEFAULT_MODEL_DIR
    report_dir: Path = DEFAULT_REPORT_DIR
    cutoff_days: tuple[int, ...] = CUTOFF_DAYS
    random_seed: int = 42
    n_cv_folds: int = 5
    model_names: tuple[str, ...] = MODEL_NAMES

