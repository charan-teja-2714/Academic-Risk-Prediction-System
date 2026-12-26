"""Non-destructive preprocessing, target derivation, cohort filtering, and student-group splits."""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd
from sklearn.model_selection import GroupKFold, GroupShuffleSplit

from config import (
    AT_RISK_RESULTS,
    ENROLLMENT_KEY,
    PROHIBITED_COLUMNS,
    REVIEWED_CATEGORICAL_FEATURES,
    REVIEWED_NUMERIC_FEATURES,
    CohortMode,
    OuladPipelineConfig,
)

logger = logging.getLogger(__name__)


def build_base_enrollments(
    tables: dict[str, pd.DataFrame],
    config: OuladPipelineConfig | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Create the clean enrollment-level base table keyed by (code_module, code_presentation, id_student).

    Normalizes imd_band '10-20' -> '10-20%' in memory only and separates
    date_unregistration out of the base feature table to prevent leakage.
    """
    student_info = tables["studentInfo.csv"].copy()
    student_reg = tables["studentRegistration.csv"].copy()
    courses = tables["courses.csv"].copy()

    # Normalize documented formatting quirk imd_band '10-20' -> '10-20%' without modifying raw CSV
    imd_fix_mask = student_info["imd_band"].astype(str).str.strip() == "10-20"
    imd_fixed_count = int(imd_fix_mask.sum())
    if imd_fixed_count > 0:
        student_info.loc[imd_fix_mask, "imd_band"] = "10-20%"
        logger.info(
            "Normalized %d studentInfo.imd_band values from '10-20' to '10-20%%'",
            imd_fixed_count,
        )

    # Strict 1:1 enrollment merge on composite key (never bare id_student)
    base = student_info.merge(
        student_reg[list(ENROLLMENT_KEY) + ["date_registration", "date_unregistration"]],
        on=list(ENROLLMENT_KEY),
        how="inner",
        validate="one_to_one",
    )
    if len(base) != len(student_info):
        raise ValueError(
            f"Enrollment merge altered row count: studentInfo={len(student_info)} vs merged={len(base)}"
        )

    # Attach module_presentation_length via (code_module, code_presentation)
    base = base.merge(
        courses[["code_module", "code_presentation", "module_presentation_length"]],
        on=["code_module", "code_presentation"],
        how="left",
        validate="many_to_one",
    )

    # Preserve original 4-class final_result & derive documented binary risk target
    base["target_binary_at_risk"] = base["final_result"].isin(AT_RISK_RESULTS).astype(int)

    # Separate date_unregistration strictly out of base table (audit/eligibility only)
    unreg_audit = base[list(ENROLLMENT_KEY) + ["date_unregistration", "final_result"]].copy()
    base = base.drop(columns=["date_unregistration"])

    # Compute reproducible student-group-aware split metadata (NEVER used as features)
    split_meta = assign_student_group_splits(base, config=config)

    prep_stats = {
        "enrollment_rows": int(len(base)),
        "unique_students": int(base["id_student"].nunique()),
        "imd_band_10_20_normalized_count": imd_fixed_count,
        "final_result_distribution": {
            str(k): int(v) for k, v in base["final_result"].value_counts().sort_index().items()
        },
        "binary_risk_distribution": {
            "0_not_at_risk_pass_or_distinction": int((base["target_binary_at_risk"] == 0).sum()),
            "1_at_risk_fail_or_withdrawn": int((base["target_binary_at_risk"] == 1).sum()),
        },
        "unreg_audit_df": unreg_audit,
        "split_meta_df": split_meta["df"],
        "split_summary": split_meta["summary"],
    }
    return base, prep_stats


def prepare_scoped_assessments(
    tables: dict[str, pd.DataFrame],
    config: OuladPipelineConfig,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Join studentAssessment -> assessments strictly on id_assessment.

    Returns (eligible_assessment_defs, scoped_student_submissions), preserving
    (code_module, code_presentation) context and excluding Exams when configured.
    """
    assessments = tables["assessments.csv"].copy()
    student_asmt = tables["studentAssessment.csv"].copy()

    if config.exclude_exam_assessments:
        asmt_defs = assessments[assessments["assessment_type"] != "Exam"].copy()
    else:
        asmt_defs = assessments.copy()

    submissions = student_asmt.merge(
        asmt_defs[
            ["id_assessment", "code_module", "code_presentation", "assessment_type", "date", "weight"]
        ],
        on="id_assessment",
        how="inner",
        validate="many_to_one",
    )

    if not config.include_banked_assessments:
        before = len(submissions)
        submissions = submissions[submissions["is_banked"] == 0].copy()
        logger.info("Excluded %d banked assessment submission(s) per config", before - len(submissions))

    submissions = submissions.rename(columns={"date": "due_date"})
    return asmt_defs, submissions


def assign_student_group_splits(
    base_df: pd.DataFrame,
    config: OuladPipelineConfig | None = None,
) -> dict[str, Any]:
    """Assign reproducible student-group-aware splits (zero student leakage)."""
    cfg = config or OuladPipelineConfig()
    out = base_df[list(ENROLLMENT_KEY)].copy()
    groups = base_df["id_student"].to_numpy()

    # 1. GroupShuffleSplit holdout
    gss = GroupShuffleSplit(n_splits=1, test_size=cfg.test_size, random_state=cfg.random_seed)
    _, test_idx = next(gss.split(base_df, groups=groups))
    holdout = pd.Series("train", index=base_df.index, dtype="object")
    holdout.iloc[test_idx] = "test"
    out["split_group_holdout"] = holdout.values

    # 2. GroupKFold (deterministic given row order)
    n_unique_groups = int(base_df["id_student"].nunique())
    n_splits = min(cfg.n_group_folds, n_unique_groups)
    gkf = GroupKFold(n_splits=n_splits)
    folds = pd.Series(-1, index=base_df.index, dtype="int64")
    for fold_id, (_, val_idx) in enumerate(gkf.split(base_df, groups=groups)):
        folds.iloc[val_idx] = fold_id
    out["split_group_kfold_5"] = folds.values

    # 3. Temporal split with strict student-overlap exclusion
    pres = base_df["code_presentation"].astype(str)
    train_mask = pres.isin(cfg.temporal_train_presentations)
    test_mask = pres.isin(cfg.temporal_test_presentations)
    train_students = set(base_df.loc[train_mask, "id_student"].unique().tolist())
    overlap_mask = test_mask & base_df["id_student"].isin(train_students)

    temporal = pd.Series("other", index=base_df.index, dtype="object")
    temporal.loc[train_mask] = "train"
    temporal.loc[test_mask & ~overlap_mask] = "test"
    temporal.loc[overlap_mask] = "excluded_overlap"
    out["split_temporal_strict"] = temporal.values

    summary = {
        "random_seed": cfg.random_seed,
        "test_size": cfg.test_size,
        "group_holdout_counts": {str(k): int(v) for k, v in out["split_group_holdout"].value_counts().items()},
        "group_holdout_unique_students": {
            "train": int(out.loc[out["split_group_holdout"] == "train", "id_student"].nunique()),
            "test": int(out.loc[out["split_group_holdout"] == "test", "id_student"].nunique()),
        },
        "group_kfold_n_splits": n_splits,
        "group_kfold_row_counts": {
            str(k): int(v) for k, v in out["split_group_kfold_5"].value_counts().sort_index().items()
        },
        "temporal_train_presentations": list(cfg.temporal_train_presentations),
        "temporal_test_presentations": list(cfg.temporal_test_presentations),
        "temporal_counts": {str(k): int(v) for k, v in out["split_temporal_strict"].value_counts().items()},
    }
    return {"df": out, "summary": summary}


def select_verified_features(df: pd.DataFrame) -> tuple[list[str], list[str], list[str]]:
    """Apply positive allowlist review and prohibited-column leakage assertions.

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

    overlap = sorted(set(all_cols) & PROHIBITED_COLUMNS)
    if overlap:
        raise ValueError(f"Prohibited column(s) leaked into predictor allowlist: {overlap}")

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
    null_unreg_withdrawn = int(
        (merged["date_unregistration"].isna() & (merged["final_result"] == "Withdrawn")).sum()
    )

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

    assert "date_unregistration" not in out.columns

    expected_bin = out["final_result"].isin(AT_RISK_RESULTS).astype(int)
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
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    split_label: str,
) -> dict[str, Any]:
    """Assert zero student overlap between train and test partitions."""
    tr_ids = set(train_df["id_student"].unique().tolist())
    te_ids = set(test_df["id_student"].unique().tolist())
    overlap = len(tr_ids & te_ids)
    if overlap > 0:
        raise RuntimeError(
            f"Student-group leakage detected in '{split_label}': {overlap} overlapping students!"
        )
    return {
        "split_label": split_label,
        "train_rows": int(len(train_df)),
        "test_rows": int(len(test_df)),
        "train_unique_students": len(tr_ids),
        "test_unique_students": len(te_ids),
        "overlap_students": overlap,
    }

