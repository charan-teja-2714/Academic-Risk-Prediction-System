"""Configuration and schema constants for the OULAD preprocessing pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

PROJECT_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_RAW_DIR = PROJECT_ROOT / "backend" / "data" / "raw" / "oulad"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "backend" / "data" / "processed" / "oulad"
DEFAULT_REPORT_PATH = PROJECT_ROOT / "reports" / "oulad_preprocessing_report.md"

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
    "vle.csv": ("id_site", "code_module", "code_presentation", "activity_type", "week_from", "week_to"),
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
    "studentVle.csv": ("code_module", "code_presentation", "id_student", "id_site", "date", "sum_click"),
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

PROHIBITED_FEATURE_COLUMNS: frozenset[str] = frozenset(
    {
        "final_result",
        "target_binary_at_risk",
        "date_unregistration",
        "id_student",
        "attendance_pct",
        "attendance",
        "split_group_holdout",
        "split_group_kfold_5",
        "split_temporal_strict",
    }
)


@dataclass(frozen=True)
class OuladPipelineConfig:
    """Immutable configuration controlling paths, cutoffs, policies, and splits."""

    raw_dir: Path = DEFAULT_RAW_DIR
    output_dir: Path = DEFAULT_OUTPUT_DIR
    report_path: Path = DEFAULT_REPORT_PATH
    cutoff_days: tuple[int, ...] = (28, 60, 90, 120)
    recent_window_days: int = 14
    chunk_size: int = 250_000
    duplicate_policy: Literal["preserve", "drop_exact"] = "preserve"
    include_banked_assessments: bool = True
    exclude_exam_assessments: bool = True
    random_seed: int = 42
    test_size: float = 0.2
    n_group_folds: int = 5
    temporal_train_presentations: tuple[str, ...] = ("2013B", "2013J")
    temporal_test_presentations: tuple[str, ...] = ("2014B", "2014J")
    na_tokens: tuple[str, ...] = field(default_factory=lambda: ("?", ""))

    def to_serializable_dict(self) -> dict:
        return {
            "raw_dir": str(self.raw_dir),
            "output_dir": str(self.output_dir),
            "report_path": str(self.report_path),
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

