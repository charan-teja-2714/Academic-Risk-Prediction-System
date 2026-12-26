"""OULAD data loading, cleaning, leakage-safe feature engineering, and runner."""

from .data_cleaning import (
    assign_student_group_splits,
    build_base_enrollments,
    filter_cohort,
    prepare_scoped_assessments,
    select_verified_features,
    verify_no_student_overlap,
)
from .data_loader import (
    OuladDataError,
    inspect_raw_tables,
    iter_student_vle_chunks,
    load_core_tables,
    load_cutoff_dataset,
    load_registration_eligibility,
    validate_columns,
    validate_raw_files_exist,
)
from .feature_engineering import (
    aggregate_assessments_for_cutoff,
    aggregate_vle_for_cutoffs,
    build_cutoff_feature_tables,
)
from .preprocess import run_preprocessing

__all__ = [
    "OuladDataError",
    "aggregate_assessments_for_cutoff",
    "aggregate_vle_for_cutoffs",
    "assign_student_group_splits",
    "build_base_enrollments",
    "build_cutoff_feature_tables",
    "filter_cohort",
    "inspect_raw_tables",
    "iter_student_vle_chunks",
    "load_core_tables",
    "load_cutoff_dataset",
    "load_registration_eligibility",
    "prepare_scoped_assessments",
    "run_preprocessing",
    "select_verified_features",
    "validate_columns",
    "validate_raw_files_exist",
    "verify_no_student_overlap",
]

