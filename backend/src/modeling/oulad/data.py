"""Dataset loading, strict Cohort A/B filtering, and audited predictor selection."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pandas as pd

from .config import (
    PROHIBITED_COLUMNS,
    REVIEWED_CATEGORICAL_FEATURES,
    REVIEWED_NUMERIC_FEATURES,
    CohortMode,
)

logger = logging.getLogger(__name__)

ENROLLMENT_KEY = ("code_module", "code_presentation", "id_student")


def load_registration_eligibility(raw_registration_path: Path) -> pd.DataFrame:
    """Load ONLY enrollment keys and date_unregistration for Cohort B eligibility filtering.

    date_unregistration is NEVER exposed as a model predictor.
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
    path = processed_dir / f"features_day_{cutoff_day}.csv"
    if not path.is_file():
        raise FileNotFoundError(f"Processed OULAD cutoff file not found: {path}")
    df = pd.read_csv(path, low_memory=False)
    if df.duplicated(subset=list(ENROLLMENT_KEY)).any():
        raise ValueError(f"Duplicate enrollment keys in {path}")
    return df


def select_verified_features(df: pd.DataFrame) -> tuple[list[str], list[str], list[str]]:
    """Apply positive allowlist review + prohibited column assertions.

    Returns (all_features, numeric_features, categorical_features).
    """
    missing_num = [c for c in REVIEWED_NUMERIC_FEATURES if c not in df.columns]
    missing_cat = [c for c in REVIEWED_CATEGORICAL_FEATURES if c not in df.columns]
    if missing_num or missing_cat:
        raise ValueError(
            f"Dataset missing expected reviewed features: numeric={missing_num}, categorical={missing_cat}"
        )

    num_cols = list(REVIEWED_NUMERIC_FEATURES)
    cat_cols = list(REVIEWED_CATEGORICAL_FEATURES)
    all_cols = num_cols + cat_cols

    # Defensive double-check against prohibited set
    overlap = sorted(set(all_cols) & PROHIBITED_COLUMNS)
    if overlap:
        raise ValueError(f"Prohibited column(s) leaked into predictor allowlist: {overlap}")

    # Confirm no attendance-like or unregistration-like column sneaks in
    suspect = [
        c for c in all_cols if ("unreg" in c.lower() or "attend" in c.lower() or "final_result" in c.lower())
    ]
    if suspect:
        raise ValueError(f"Suspicious leaky column name(s) detected: {suspect}")

    return all_cols, num_cols, cat_cols


def filter_cohort(
    df: pd.DataFrame,
    reg_eligibility: pd.DataFrame,
    cutoff_day: int,
    cohort: CohortMode,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Filter Cohort A (all_enrollments) or Cohort B (active_at_cutoff).

    Eligibility rule for Cohort B:
        include row iff date_unregistration is NaN OR date_unregistration > cutoff_day.

    NOTE: Students with missing date_unregistration (incl. 93 Withdrawn enrollments
    whose withdrawal date is unrecorded in raw data) are kept in Cohort B rather
    than using the future target label final_result to filter them (which would leak).
    date_unregistration is dropped immediately after filtering and never returned.
    """
    merged = df.merge(
        reg_eligibility,
        on=list(ENROLLMENT_KEY),
        how="left",
        validate="one_to_one",
    )
    if len(merged) != len(df):
        raise ValueError("Eligibility merge altered enrollment count.")

    already_unreg = merged["date_unregistration"].notna() & (merged["date_unregistration"] <= cutoff_day)
    null_unreg_withdrawn = int((merged["date_unregistration"].isna() & (merged["final_result"] == "Withdrawn")).sum())

    if cohort == "all_enrollments":
        out = merged.drop(columns=["date_unregistration"]).copy()
        rule_desc = "All enrollments retained (reference cohort)."
        excluded_count = 0
    elif cohort == "active_at_cutoff":
        out = merged.loc[~already_unreg].drop(columns=["date_unregistration"]).reset_index(drop=True)
        rule_desc = (
            f"Retain enrollments where date_unregistration is NaN OR date_unregistration > {cutoff_day}. "
            "Excludes students known to have withdrawn on or before cutoff; keeps subsequent withdrawals as valid at-risk outcomes."
        )
        excluded_count = int(already_unreg.sum())
    else:
        raise ValueError(f"Unknown cohort mode: {cohort}")

    # Verify date_unregistration is completely absent from output frame
    assert "date_unregistration" not in out.columns

    # Verify binary target consistency against final_result
    expected_bin = out["final_result"].isin({"Fail", "Withdrawn"}).astype(int)
    if not (out["target_binary_at_risk"].astype(int) == expected_bin).all():
        raise ValueError("Inconsistent target_binary_at_risk mapping relative to final_result!")

    summary = {
        "cutoff_day": cutoff_day,
        "cohort": cohort,
        "eligibility_rule": rule_desc,
        "total_source_rows": int(len(df)),
        "cohort_rows": int(len(out)),
        "excluded_already_unregistered": excluded_count,
        "null_unregistration_withdrawn_retained": null_unreg_withdrawn,
        "unique_students": int(out["id_student"].nunique()),
        "final_result_distribution": {
            str(k): int(v) for k, v in out["final_result"].value_counts().sort_index().items()
        },
        "binary_risk_distribution": {
            "0_not_at_risk": int((out["target_binary_at_risk"] == 0).sum()),
            "1_at_risk": int((out["target_binary_at_risk"] == 1).sum()),
        },
        "binary_at_risk_rate": round(float(out["target_binary_at_risk"].mean()), 4),
    }
    return out, summary


def verify_no_student_overlap(
    train_df: pd.DataFrame, test_df: pd.DataFrame, split_label: str
) -> dict[str, Any]:
    tr_ids = set(train_df["id_student"].unique().tolist())
    te_ids = set(test_df["id_student"].unique().tolist())
    overlap = len(tr_ids & te_ids)
    if overlap > 0:
        raise RuntimeError(f"Student-group leakage detected in '{split_label}': {overlap} overlapping students!")
    return {
        "split_label": split_label,
        "train_rows": int(len(train_df)),
        "test_rows": int(len(test_df)),
        "train_unique_students": len(tr_ids),
        "test_unique_students": len(te_ids),
        "overlap_students": overlap,
    }

