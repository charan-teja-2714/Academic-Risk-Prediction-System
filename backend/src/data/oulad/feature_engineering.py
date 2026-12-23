"""Leakage-free, cutoff-scoped feature engineering for OULAD enrollments."""

from __future__ import annotations

import logging
import re
from collections import defaultdict
from typing import Any

import numpy as np
import pandas as pd

from .config import ENROLLMENT_KEY, OuladPipelineConfig
from .loader import iter_student_vle_chunks

logger = logging.getLogger(__name__)


def _safe_activity_col(activity_type: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", activity_type.strip().lower()).strip("_")
    return f"vle_clicks_{slug}"


def aggregate_vle_for_cutoffs(
    vle_df: pd.DataFrame,
    config: OuladPipelineConfig,
) -> dict[int, pd.DataFrame]:
    """Single-pass chunked streaming aggregation of studentVle.csv across all cutoffs.

    Respects config.duplicate_policy ('preserve' default, or 'drop_exact').
    Strictly filters date <= cutoff for each cutoff day T.
    """
    cutoffs = sorted(set(config.cutoff_days))
    max_cutoff = max(cutoffs)
    site_to_activity = dict(
        zip(vle_df["id_site"].astype(int).tolist(), vle_df["activity_type"].astype(str).tolist())
    )
    all_activities = sorted(vle_df["activity_type"].astype(str).unique().tolist())

    # Lightweight per-cutoff accumulators keyed by (code_module, code_presentation, id_student)
    # Using dicts of primitives/sets avoids keeping 10.6M rows in RAM.
    states: dict[int, dict[str, Any]] = {}
    for t in cutoffs:
        states[t] = {
            "total_clicks": defaultdict(int),
            "pre_course_clicks": defaultdict(int),
            "recent_clicks": defaultdict(int),
            "recent_days": defaultdict(set),
            "active_days": defaultdict(set),
            "resources": defaultdict(set),
            "activity_types_seen": defaultdict(set),
            "min_day": {},
            "max_day": {},
            "by_activity": {act: defaultdict(int) for act in all_activities},
        }

    # Optional cross-chunk exact duplicate tracker only when duplicate_policy == 'drop_exact'
    seen_exact_rows: set[tuple] = set() if config.duplicate_policy == "drop_exact" else set()
    rows_read = 0
    rows_dropped_dup = 0
    rows_used_up_to_max = 0

    for chunk in iter_student_vle_chunks(config):
        rows_read += len(chunk)
        # Skip events strictly beyond the largest cutoff immediately for efficiency
        chunk = chunk[chunk["date"] <= max_cutoff]
        if chunk.empty:
            continue

        if config.duplicate_policy == "drop_exact":
            keep_mask = []
            for tup in chunk.itertuples(index=False, name=None):
                if tup in seen_exact_rows:
                    keep_mask.append(False)
                    rows_dropped_dup += 1
                else:
                    seen_exact_rows.add(tup)
                    keep_mask.append(True)
            chunk = chunk.loc[keep_mask]
            if chunk.empty:
                continue

        rows_used_up_to_max += len(chunk)
        chunk = chunk.assign(activity_type=chunk["id_site"].astype(int).map(site_to_activity).fillna("unknown"))

        # Aggregate within chunk per (module, pres, student, date, activity_type) before updating states
        for t in cutoffs:
            sub = chunk[chunk["date"] <= t]
            if sub.empty:
                continue
            st = states[t]
            win_start = t - config.recent_window_days + 1

            # Group at enrollment+day level for fast primitive accumulation
            day_grp = (
                sub.groupby(["code_module", "code_presentation", "id_student", "date"], observed=True)["sum_click"]
                .sum()
                .reset_index()
            )
            for mod, pres, stu, dt, clk in day_grp.itertuples(index=False, name=None):
                key = (str(mod), str(pres), int(stu))
                d_int = int(dt)
                c_int = int(clk)
                st["total_clicks"][key] += c_int
                st["active_days"][key].add(d_int)
                if d_int < 0:
                    st["pre_course_clicks"][key] += c_int
                if d_int >= win_start:
                    st["recent_clicks"][key] += c_int
                    st["recent_days"][key].add(d_int)
                prev_min = st["min_day"].get(key)
                if prev_min is None or d_int < prev_min:
                    st["min_day"][key] = d_int
                prev_max = st["max_day"].get(key)
                if prev_max is None or d_int > prev_max:
                    st["max_day"][key] = d_int

            # Distinct resources & activity_type clicks
            site_grp = sub[["code_module", "code_presentation", "id_student", "id_site"]].drop_duplicates()
            for mod, pres, stu, site in site_grp.itertuples(index=False, name=None):
                st["resources"][(str(mod), str(pres), int(stu))].add(int(site))

            act_grp = (
                sub.groupby(["code_module", "code_presentation", "id_student", "activity_type"], observed=True)["sum_click"]
                .sum()
                .reset_index()
            )
            for mod, pres, stu, act, clk in act_grp.itertuples(index=False, name=None):
                key = (str(mod), str(pres), int(stu))
                act_str = str(act)
                st["activity_types_seen"][key].add(act_str)
                if act_str not in st["by_activity"]:
                    st["by_activity"][act_str] = defaultdict(int)
                st["by_activity"][act_str][key] += int(clk)

    logger.info(
        "Streamed studentVle.csv: read=%d, used_le_day_%d=%d, dropped_exact_dups=%d (policy=%s)",
        rows_read,
        max_cutoff,
        rows_used_up_to_max,
        rows_dropped_dup,
        config.duplicate_policy,
    )

    result_frames: dict[int, pd.DataFrame] = {}
    for t in cutoffs:
        st = states[t]
        keys = sorted(st["total_clicks"].keys())
        rows = []
        extra_acts = sorted(set(st["by_activity"].keys()))
        for key in keys:
            mod, pres, stu = key
            last_day = st["max_day"][key]
            row: dict[str, Any] = {
                "code_module": mod,
                "code_presentation": pres,
                "id_student": stu,
                "vle_total_clicks": int(st["total_clicks"][key]),
                "vle_active_days": len(st["active_days"][key]),
                "vle_distinct_resources": len(st["resources"][key]),
                "vle_distinct_activity_types": len(st["activity_types_seen"][key]),
                "vle_pre_course_clicks": int(st["pre_course_clicks"].get(key, 0)),
                "vle_recent_clicks_14d": int(st["recent_clicks"].get(key, 0)),
                "vle_recent_active_days_14d": len(st["recent_days"].get(key, set())),
                "vle_first_click_day": float(st["min_day"][key]),
                "vle_last_click_day": float(last_day),
                "vle_days_since_last_click": float(t - last_day),
                "has_vle_activity": 1,
            }
            for act in extra_acts:
                row[_safe_activity_col(act)] = int(st["by_activity"][act].get(key, 0))
            rows.append(row)

        if rows:
            df_t = pd.DataFrame(rows)
        else:
            cols = [
                *ENROLLMENT_KEY,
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
                *[_safe_activity_col(a) for a in all_activities],
            ]
            df_t = pd.DataFrame(columns=cols)
        result_frames[t] = df_t

    return result_frames


def aggregate_assessments_for_cutoff(
    asmt_defs: pd.DataFrame,
    submissions: pd.DataFrame,
    cutoff_day: int,
) -> pd.DataFrame:
    """Compute strictly cutoff-scoped non-exam assessment features per enrollment."""
    # Denominator strictly known from calendar: non-exam assessments due on or before cutoff_day
    due_by_t = asmt_defs[asmt_defs["date"].notna() & (asmt_defs["date"] <= cutoff_day)]
    due_counts = (
        due_by_t.groupby(["code_module", "code_presentation"])["id_assessment"]
        .nunique()
        .reset_index(name="assess_due_count_by_cutoff")
    )
    due_ids = set(due_by_t["id_assessment"].tolist())

    # Strictly filter submissions submitted on or before cutoff_day
    sub = submissions[submissions["date_submitted"] <= cutoff_day].copy()
    if sub.empty:
        return pd.DataFrame(
            columns=[
                *ENROLLMENT_KEY,
                "assess_submitted_count",
                "assess_scored_count",
                "assess_banked_count",
                "assess_mean_score",
                "assess_min_score",
                "assess_max_score",
                "assess_score_std",
                "assess_latest_score",
                "assess_latest_submit_day",
                "assess_weighted_score_pct",
                "assess_due_submitted_count",
                "assess_late_submitted_count",
                "assess_avg_days_early_or_late",
                "has_assessment_submission",
            ]
        )

    sub = sub.sort_values(["code_module", "code_presentation", "id_student", "date_submitted", "id_assessment"])
    sub["is_due_by_cutoff"] = sub["id_assessment"].isin(due_ids).astype(int)
    sub["has_due_date"] = sub["due_date"].notna()
    sub["days_offset"] = np.where(sub["has_due_date"], sub["date_submitted"] - sub["due_date"], np.nan)
    sub["is_late"] = np.where(
        sub["has_due_date"] & (sub["due_date"] <= cutoff_day) & (sub["date_submitted"] > sub["due_date"]),
        1,
        0,
    )
    sub["scored_weight"] = np.where(sub["score"].notna() & (sub["weight"] > 0), sub["weight"], 0.0)
    sub["weighted_score_num"] = np.where(sub["score"].notna() & (sub["weight"] > 0), sub["score"] * sub["weight"], 0.0)

    grp = sub.groupby(list(ENROLLMENT_KEY), as_index=False)
    agg = grp.agg(
        assess_submitted_count=("id_assessment", "count"),
        assess_scored_count=("score", "count"),
        assess_banked_count=("is_banked", "sum"),
        assess_mean_score=("score", "mean"),
        assess_min_score=("score", "min"),
        assess_max_score=("score", "max"),
        assess_score_std=("score", "std"),
        assess_latest_score=("score", "last"),
        assess_latest_submit_day=("date_submitted", "max"),
        _w_num=("weighted_score_num", "sum"),
        _w_den=("scored_weight", "sum"),
        assess_due_submitted_count=("is_due_by_cutoff", "sum"),
        assess_late_submitted_count=("is_late", "sum"),
        assess_avg_days_early_or_late=("days_offset", "mean"),
    )
    # Explicitly NaN when denominator weight == 0 (e.g., GGG presentations!)
    agg["assess_weighted_score_pct"] = np.where(agg["_w_den"] > 0, agg["_w_num"] / agg["_w_den"], np.nan)
    agg = agg.drop(columns=["_w_num", "_w_den"])
    agg["has_assessment_submission"] = 1

    # Merge calendar due count for reference if needed later (actual ratio computed on full enrollment frame)
    agg = agg.merge(due_counts, on=["code_module", "code_presentation"], how="left")
    return agg.drop(columns=["assess_due_count_by_cutoff"])


def build_cutoff_feature_tables(
    base_enrollments: pd.DataFrame,
    vle_df: pd.DataFrame,
    asmt_defs: pd.DataFrame,
    submissions: pd.DataFrame,
    split_meta_df: pd.DataFrame,
    config: OuladPipelineConfig,
) -> tuple[dict[int, pd.DataFrame], list[str]]:
    """Assemble leakage-free enrollment feature DataFrames for every configured cutoff day."""
    vle_by_cutoff = aggregate_vle_for_cutoffs(vle_df, config)
    all_vle_act_cols = sorted(_safe_activity_col(a) for a in vle_df["activity_type"].astype(str).unique())

    zero_fill_vle_cols = [
        "vle_total_clicks",
        "vle_active_days",
        "vle_distinct_resources",
        "vle_distinct_activity_types",
        "vle_pre_course_clicks",
        "vle_recent_clicks_14d",
        "vle_recent_active_days_14d",
        "has_vle_activity",
        *all_vle_act_cols,
    ]
    zero_fill_assess_cols = [
        "assess_submitted_count",
        "assess_scored_count",
        "assess_banked_count",
        "assess_due_submitted_count",
        "assess_late_submitted_count",
        "has_assessment_submission",
    ]

    metadata_cols = [
        "gender",
        "region",
        "highest_education",
        "imd_band",
        "age_band",
        "num_of_prev_attempts",
        "studied_credits",
        "disability",
        "module_presentation_length",
        "date_registration",
    ]
    target_cols = ["final_result", "target_binary_at_risk"]
    split_cols = ["split_group_holdout", "split_group_kfold_5", "split_temporal_strict"]

    outputs: dict[int, pd.DataFrame] = {}
    predictor_cols_ref: list[str] = []

    for t in sorted(set(config.cutoff_days)):
        df = base_enrollments[[*ENROLLMENT_KEY, *metadata_cols, *target_cols]].copy()
        # Prevent future date_registration leak if a student registered after cutoff T
        future_reg_mask = df["date_registration"].notna() & (df["date_registration"] > t)
        if future_reg_mask.any():
            df.loc[future_reg_mask, "date_registration"] = np.nan

        # Merge VLE features (left join preserves ALL 32,593 enrollments!)
        vle_t = vle_by_cutoff[t]
        df = df.merge(vle_t, on=list(ENROLLMENT_KEY), how="left", validate="one_to_one")
        for col in zero_fill_vle_cols:
            if col not in df.columns:
                df[col] = 0
            df[col] = df[col].fillna(0).astype(int)

        # Merge assessment features (left join preserves ALL 32,593 enrollments!)
        asmt_t = aggregate_assessments_for_cutoff(asmt_defs, submissions, cutoff_day=t)
        df = df.merge(asmt_t, on=list(ENROLLMENT_KEY), how="left", validate="one_to_one")
        for col in zero_fill_assess_cols:
            if col not in df.columns:
                df[col] = 0
            df[col] = df[col].fillna(0).astype(int)

        # Calendar count of non-exam assessments due on or before cutoff T (known pre-term)
        due_by_t = asmt_defs[asmt_defs["date"].notna() & (asmt_defs["date"] <= t)]
        due_counts = (
            due_by_t.groupby(["code_module", "code_presentation"])["id_assessment"]
            .nunique()
            .reset_index(name="assess_due_count_by_cutoff")
        )
        df = df.merge(due_counts, on=["code_module", "code_presentation"], how="left", validate="many_to_one")
        df["assess_due_count_by_cutoff"] = df["assess_due_count_by_cutoff"].fillna(0).astype(int)

        # Completion ratio ONLY when valid calendar denominator > 0
        df["assess_completion_ratio"] = np.where(
            df["assess_due_count_by_cutoff"] > 0,
            df["assess_due_submitted_count"] / df["assess_due_count_by_cutoff"],
            np.nan,
        )

        # Attach reproducible student-group split columns (excluded from predictor_feature_columns!)
        df = df.merge(split_meta_df, on=list(ENROLLMENT_KEY), how="inner", validate="one_to_one")

        if not predictor_cols_ref:
            non_feature = set(ENROLLMENT_KEY) | set(target_cols) | set(split_cols)
            predictor_cols_ref = [c for c in df.columns if c not in non_feature]

        # Canonical column order: keys -> targets -> splits -> predictor features
        ordered_cols = [*ENROLLMENT_KEY, *target_cols, *split_cols, *predictor_cols_ref]
        df = df[ordered_cols]
        outputs[t] = df
        logger.info("Built cutoff Day %d feature table: %d rows x %d cols (%d predictor cols)", t, len(df), df.shape[1], len(predictor_cols_ref))

    return outputs, predictor_cols_ref

