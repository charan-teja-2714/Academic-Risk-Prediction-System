"""Automated leakage prevention and split-isolation verification checks."""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from .config import ENROLLMENT_KEY, PROHIBITED_FEATURE_COLUMNS

logger = logging.getLogger(__name__)


class LeakageCheckError(RuntimeError):
    """Raised when a strict data leakage or split-isolation invariant fails."""


def run_leakage_checks(
    cutoff_tables: dict[int, pd.DataFrame],
    predictor_columns: list[str],
    raw_student_info: pd.DataFrame,
    submissions_used: pd.DataFrame,
    exclude_exam_assessments: bool = True,
) -> dict[str, Any]:
    """Run exhaustive post-build checks across every cutoff feature table."""
    checks: list[dict[str, Any]] = []

    def record(name: str, passed: bool, detail: str) -> None:
        checks.append({"check": name, "passed": bool(passed), "detail": detail})
        if not passed:
            logger.error("LEAKAGE CHECK FAILED [%s]: %s", name, detail)

    # 1. Prohibited columns absent from predictor_columns
    bad_preds = sorted(set(predictor_columns) & PROHIBITED_FEATURE_COLUMNS)
    record(
        "prohibited_columns_excluded",
        len(bad_preds) == 0,
        "No prohibited columns in predictor list." if not bad_preds else f"Found prohibited: {bad_preds}",
    )

    # 2. date_unregistration absent from all output tables
    unreg_present = [t for t, df in cutoff_tables.items() if "date_unregistration" in df.columns]
    record(
        "date_unregistration_excluded",
        len(unreg_present) == 0,
        "date_unregistration absent from all cutoff CSVs." if not unreg_present else f"Present in cutoffs: {unreg_present}",
    )

    # 3. No Exam submissions present in submissions_used
    if exclude_exam_assessments and "assessment_type" in submissions_used.columns:
        exam_cnt = int((submissions_used["assessment_type"] == "Exam").sum())
        record(
            "exam_scores_excluded",
            exam_cnt == 0,
            "0 Exam rows included in eligible assessment submissions." if exam_cnt == 0 else f"Found {exam_cnt} Exam rows!",
        )

    # 4. No fabricated attendance columns
    att_cols = [c for c in predictor_columns if "attend" in c.lower()]
    record(
        "no_fabricated_attendance_features",
        len(att_cols) == 0,
        "No attendance columns invented (VLE clicks labeled honestly)." if not att_cols else f"Found: {att_cols}",
    )

    raw_row_count = len(raw_student_info)
    raw_final_dist = raw_student_info["final_result"].value_counts().sort_index().to_dict()

    sorted_cutoffs = sorted(cutoff_tables.keys())
    for t in sorted_cutoffs:
        df = cutoff_tables[t]
        dup_keys = int(df.duplicated(subset=list(ENROLLMENT_KEY)).sum())
        record(
            f"day_{t}_unique_enrollment_keys",
            dup_keys == 0 and len(df) == raw_row_count,
            f"rows={len(df)} (expected {raw_row_count}), duplicate_keys={dup_keys}",
        )

        # Target distribution preserved (no Withdrawn silently dropped!)
        cur_dist = df["final_result"].value_counts().sort_index().to_dict()
        record(
            f"day_{t}_target_distribution_preserved",
            cur_dist == raw_final_dist,
            f"final_result counts match raw studentInfo.csv exactly: {cur_dist}",
        )

        # No future VLE clicks
        last_click = df["vle_last_click_day"].dropna()
        vle_future = int((last_click > t).sum())
        neg_since = int((df["vle_days_since_last_click"].dropna() < 0).sum())
        record(
            f"day_{t}_no_future_vle_activity",
            vle_future == 0 and neg_since == 0,
            f"rows_with_vle_last_click_gt_{t}={vle_future}, negative_days_since_last_click={neg_since}",
        )

        # No future assessment submissions
        latest_sub = df["assess_latest_submit_day"].dropna()
        asmt_future = int((latest_sub > t).sum())
        record(
            f"day_{t}_no_future_assessments",
            asmt_future == 0,
            f"rows_with_assess_latest_submit_day_gt_{t}={asmt_future}",
        )

        # No future registration date
        reg_future = int((df["date_registration"].dropna() > t).sum())
        record(
            f"day_{t}_no_future_registration_date",
            reg_future == 0,
            f"rows_with_date_registration_gt_{t}={reg_future}",
        )

        # Completion ratio bounded [0, 1]
        comp_ratio = df["assess_completion_ratio"].dropna()
        bad_ratio = int(((comp_ratio < 0.0) | (comp_ratio > 1.0001)).sum())
        record(
            f"day_{t}_completion_ratio_bounded",
            bad_ratio == 0,
            f"out_of_bounds_completion_ratio_rows={bad_ratio}",
        )

    # 5. Monotonicity across cutoffs (cumulative counts must never decrease!)
    for i in range(len(sorted_cutoffs) - 1):
        t1, t2 = sorted_cutoffs[i], sorted_cutoffs[i + 1]
        df1 = cutoff_tables[t1].sort_values(list(ENROLLMENT_KEY)).reset_index(drop=True)
        df2 = cutoff_tables[t2].sort_values(list(ENROLLMENT_KEY)).reset_index(drop=True)
        vle_mono = bool((df2["vle_total_clicks"] >= df1["vle_total_clicks"]).all())
        asmt_mono = bool((df2["assess_submitted_count"] >= df1["assess_submitted_count"]).all())
        record(
            f"monotonic_vle_clicks_day_{t1}_to_{t2}",
            vle_mono,
            f"All enrollments satisfy vle_total_clicks(day {t2}) >= vle_total_clicks(day {t1}).",
        )
        record(
            f"monotonic_assess_count_day_{t1}_to_{t2}",
            asmt_mono,
            f"All enrollments satisfy assess_submitted_count(day {t2}) >= assess_submitted_count(day {t1}).",
        )

    # 6. Student-group split isolation checks (use first cutoff frame — identical splits across all cutoffs)
    ref_df = cutoff_tables[sorted_cutoffs[0]]
    tr_students = set(ref_df.loc[ref_df["split_group_holdout"] == "train", "id_student"])
    te_students = set(ref_df.loc[ref_df["split_group_holdout"] == "test", "id_student"])
    record(
        "group_holdout_student_isolation",
        len(tr_students & te_students) == 0,
        f"train/test student overlap={len(tr_students & te_students)}",
    )

    fold_overlap = 0
    folds = sorted(ref_df["split_group_kfold_5"].unique().tolist())
    fold_sets = [set(ref_df.loc[ref_df["split_group_kfold_5"] == f, "id_student"]) for f in folds]
    for i in range(len(fold_sets)):
        for j in range(i + 1, len(fold_sets)):
            fold_overlap += len(fold_sets[i] & fold_sets[j])
    record(
        "group_kfold_student_isolation",
        fold_overlap == 0,
        f"cross-fold student overlap={fold_overlap} across {len(folds)} folds",
    )

    temp_tr = set(ref_df.loc[ref_df["split_temporal_strict"] == "train", "id_student"])
    temp_te = set(ref_df.loc[ref_df["split_temporal_strict"] == "test", "id_student"])
    record(
        "temporal_strict_student_isolation",
        len(temp_tr & temp_te) == 0,
        f"temporal train/test unseen-student overlap={len(temp_tr & temp_te)}",
    )

    failed = [c for c in checks if not c["passed"]]
    all_passed = len(failed) == 0
    result = {
        "all_passed": all_passed,
        "total_checks": len(checks),
        "failed_count": len(failed),
        "checks": checks,
    }
    if not all_passed:
        raise LeakageCheckError(
            f"{len(failed)} leakage check(s) failed: {[c['check'] for c in failed]}"
        )
    logger.info("All %d leakage checks PASSED.", len(checks))
    return result

