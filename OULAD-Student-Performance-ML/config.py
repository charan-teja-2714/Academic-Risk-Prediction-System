"""Centralized configuration and schema constants for OULAD-Student-Performance-ML.

All paths are resolved relative to this project root so the folder remains
portable and completely independent from the parent repository.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

BASE_DIR = Path(__file__).resolve().parent

DATASETS_DIR = BASE_DIR / "datasets"
RAW_DATA_DIR = DATASETS_DIR / "raw"
PROCESSED_DATA_DIR = DATASETS_DIR / "processed"
STUDENT_REGISTRATION_PATH = RAW_DATA_DIR / "studentRegistration.csv"

MODELS_DIR = BASE_DIR / "models"
SAVED_MODELS_DIR = MODELS_DIR / "saved_models"

OUTPUTS_DIR = BASE_DIR / "outputs"
METRICS_DIR = OUTPUTS_DIR / "metrics"
CONFUSION_MATRICES_DIR = OUTPUTS_DIR / "confusion_matrices"
CLASSIFICATION_REPORTS_DIR = OUTPUTS_DIR / "classification_reports"
PLOTS_DIR = OUTPUTS_DIR / "plots"

RANDOM_SEED: int = 42
CUTOFF_DAYS: tuple[int, ...] = (28, 60, 90, 120)
DEFAULT_CUTOFF_DAY: int = 120
DEFAULT_COHORT: Literal["active_at_cutoff", "all_enrollments"] = "active_at_cutoff"
N_CV_FOLDS: int = 5
TEST_SIZE: float = 0.2

EXPECTED_OULAD_FILES: tuple[str, ...] = (
    "courses.csv",
    "assessments.csv",
    "vle.csv",
    "studentInfo.csv",
    "studentRegistration.csv",
    "studentAssessment.csv",
    "studentVle.csv",
)

REQUIRED_COLUMNS: dict[str, tuple[str, ...]] = {
    "courses.csv": ("code_module", "code_presentation", "module_presentation_length"),
    "assessments.csv": (
        "code_module",
        "code_presentation",
        "id_assessment",
        "assessment_type",
        "date",
        "weight",
    ),
    "vle.csv": (
        "id_site",
        "code_module",
        "code_presentation",
        "activity_type",
        "week_from",
        "week_to",
    ),
    "studentInfo.csv": (
        "code_module",
        "code_presentation",
        "id_student",
        "gender",
        "region",
        "highest_education",
        "imd_band",
        "age_band",
        "num_of_prev_attempts",
        "studied_credits",
        "disability",
        "final_result",
    ),
    "studentRegistration.csv": (
        "code_module",
        "code_presentation",
        "id_student",
        "date_registration",
        "date_unregistration",
    ),
    "studentAssessment.csv": ("id_assessment", "id_student", "date_submitted", "is_banked", "score"),
    "studentVle.csv": (
        "code_module",
        "code_presentation",
        "id_student",
        "id_site",
        "date",
        "sum_click",
    ),
}

ENROLLMENT_KEY: tuple[str, ...] = ("code_module", "code_presentation", "id_student")

VALID_FINAL_RESULTS: frozenset[str] = frozenset({"Distinction", "Pass", "Fail", "Withdrawn"})
AT_RISK_RESULTS: frozenset[str] = frozenset({"Fail", "Withdrawn"})
VALID_ASSESSMENT_TYPES: frozenset[str] = frozenset({"TMA", "CMA", "Exam"})
VALID_GENDERS: frozenset[str] = frozenset({"M", "F"})
VALID_DISABILITY: frozenset[str] = frozenset({"Y", "N"})
VALID_AGE_BANDS: frozenset[str] = frozenset({"0-35", "35-55", "55<="})
VALID_IMD_BANDS: frozenset[str] = frozenset(
    {
        "0-10%",
        "10-20%",
        "20-30%",
        "30-40%",
        "40-50%",
        "50-60%",
        "60-70%",
        "70-80%",
        "80-90%",
        "90-100%",
    }
)

# Label encodings verified against saved models and model_config.json
MULTICLASS_LABELS: tuple[str, ...] = ("Distinction", "Pass", "Fail", "Withdrawn")
MULTICLASS_LABEL_TO_INT: dict[str, int] = {name: idx for idx, name in enumerate(MULTICLASS_LABELS)}
MULTICLASS_INT_TO_LABEL: dict[int, str] = {idx: name for idx, name in enumerate(MULTICLASS_LABELS)}

BINARY_LABELS: tuple[int, ...] = (0, 1)
BINARY_LABEL_NAMES: tuple[str, ...] = ("Not At Risk (Pass/Distinction)", "At Risk (Fail/Withdrawn)")
BINARY_LABEL_SHORT_NAMES: tuple[str, ...] = ("not_at_risk_0", "at_risk_1")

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

# Audited 57-feature positive allowlist (51 numeric + 6 categorical)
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

CLICK_FEATURE_PREFIXES: tuple[str, ...] = (
    "vle_total_clicks",
    "vle_pre_course_clicks",
    "vle_recent_clicks_14d",
    "vle_clicks_",
)

CohortMode = Literal["all_enrollments", "active_at_cutoff"]
TaskMode = Literal["binary", "multiclass"]
ClickTransformMode = Literal["none", "log1p", "clip_p99"]


@dataclass(frozen=True)
class OuladPipelineConfig:
    """Immutable configuration controlling preprocessing paths, cutoffs, and splits."""

    raw_dir: Path = RAW_DATA_DIR
    output_dir: Path = PROCESSED_DATA_DIR
    cutoff_days: tuple[int, ...] = CUTOFF_DAYS
    recent_window_days: int = 14
    chunk_size: int = 250_000
    duplicate_policy: Literal["preserve", "drop_exact"] = "preserve"
    include_banked_assessments: bool = True
    exclude_exam_assessments: bool = True
    random_seed: int = RANDOM_SEED
    test_size: float = TEST_SIZE
    n_group_folds: int = N_CV_FOLDS
    temporal_train_presentations: tuple[str, ...] = ("2013B", "2013J")
    temporal_test_presentations: tuple[str, ...] = ("2014B", "2014J")
    na_tokens: tuple[str, ...] = field(default_factory=lambda: ("?", ""))

    def to_serializable_dict(self) -> dict:
        return {
            "raw_dir": str(self.raw_dir),
            "output_dir": str(self.output_dir),
            "cutoff_days": list(self.cutoff_days),
            "recent_window_days": self.recent_window_days,
            "chunk_size": self.chunk_size,
            "duplicate_policy": self.duplicate_policy,
            "include_banked_assessments": self.include_banked_assessments,
            "exclude_exam_assessments": self.exclude_exam_assessments,
            "random_seed": self.random_seed,
            "test_size": self.test_size,
            "n_group_folds": self.n_group_folds,
            "temporal_train_presentations": list(self.temporal_train_presentations),
            "temporal_test_presentations": list(self.temporal_test_presentations),
            "na_tokens": list(self.na_tokens),
        }


def get_binary_model_path(cutoff_day: int, models_dir: Path = SAVED_MODELS_DIR) -> Path:
    return models_dir / f"binary_day_{cutoff_day}_xgboost.joblib"


def get_multiclass_model_path(cutoff_day: int, models_dir: Path = SAVED_MODELS_DIR) -> Path:
    return models_dir / f"multiclass_day_{cutoff_day}_random_forest_balanced.joblib"


def ensure_output_dirs() -> None:
    """Create all output directories if they do not already exist."""
    for directory in (
        METRICS_DIR,
        CONFUSION_MATRICES_DIR,
        CLASSIFICATION_REPORTS_DIR,
        PLOTS_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)

