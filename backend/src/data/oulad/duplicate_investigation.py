"""Collision-free duplicate row investigation for OULAD studentVle.csv.

Does NOT modify raw data. Quantifies:
  1. Repeated candidate keys: (code_module, code_presentation, id_student, id_site, date)
  2. Exact full-row duplicates: identical across all 6 columns incl. sum_click
  3. Conflicting-click repeated candidate keys (distinct sub-day activity magnitudes)
  4. Breakdown by sum_click magnitude, code_module, and pre-course vs in-course date
  5. Total-click sensitivity between preserving vs dropping exact duplicates
"""

from __future__ import annotations

import logging
from collections import Counter
from typing import Any

import numpy as np
import pandas as pd

from .config import OuladPipelineConfig
from .loader import iter_student_vle_chunks

logger = logging.getLogger(__name__)


def _can_use_exact_bitpack(df_sample: pd.DataFrame, modules: list[str], presentations: list[str]) -> bool:
    """Verify values fit strictly in bit-packed uint64 encoding (3+2+22+21+9 = 57 bits)."""
    if len(modules) > 8 or len(presentations) > 4:
        return False
    if df_sample.empty:
        return True
    s_max = int(df_sample["id_student"].max())
    site_max = int(df_sample["id_site"].max())
    d_min = int(df_sample["date"].min())
    d_max = int(df_sample["date"].max())
    c_max = int(df_sample["sum_click"].max())
    return (
        s_max < (1 << 22)
        and site_max < (1 << 21)
        and d_min >= -100
        and d_max < 412
        and c_max < (1 << 16)
    )


def investigate_vle_duplicates(config: OuladPipelineConfig) -> dict[str, Any]:
    """Run exact duplicate investigation across studentVle.csv without modifying raw files."""
    logger.info("Investigating studentVle.csv duplicates (chunk_size=%d)...", config.chunk_size)

    # First collect module/presentation domain from courses.csv (tiny file) or fallback dynamically
    courses_df = pd.read_csv(config.raw_dir / "courses.csv", encoding="utf-8-sig")
    modules = sorted(courses_df["code_module"].astype(str).unique().tolist())
    presentations = sorted(courses_df["code_presentation"].astype(str).unique().tolist())
    mod_to_idx = {m: i for i, m in enumerate(modules)}
    pres_to_idx = {p: i for i, p in enumerate(presentations)}

    # Bit layout for exact 57-bit candidate key:
    # [module:3][pres:2][id_student:22][id_site:21][date+100:9]
    cand_chunks: list[np.ndarray] = []
    click_chunks: list[np.ndarray] = []
    total_rows = 0
    total_clicks_preserved = 0
    use_bitpack = True
    fallback_rows: list[tuple] = []
    sample_exact_dups: list[dict[str, Any]] = []
    sample_diff_click_dups: list[dict[str, Any]] = []

    for chunk in iter_student_vle_chunks(config):
        total_rows += len(chunk)
        total_clicks_preserved += int(chunk["sum_click"].sum())

        if not sample_exact_dups:
            exact_dup_mask = chunk.duplicated(keep=False)
            if exact_dup_mask.any():
                grp = chunk[exact_dup_mask].sort_values(
                    ["code_module", "code_presentation", "id_student", "id_site", "date", "sum_click"]
                )
                sample_exact_dups = grp.head(6).to_dict(orient="records")

        if not sample_diff_click_dups:
            ck = ["code_module", "code_presentation", "id_student", "id_site", "date"]
            ck_dup = chunk.duplicated(subset=ck, keep=False)
            if ck_dup.any():
                sub = chunk[ck_dup]
                nclicks = sub.groupby(ck, observed=True)["sum_click"].transform("nunique")
                diff_sub = sub[nclicks > 1].sort_values(ck + ["sum_click"])
                if not diff_sub.empty:
                    sample_diff_click_dups = diff_sub.head(6).to_dict(orient="records")

        if use_bitpack:
            m_series = chunk["code_module"].astype(str)
            p_series = chunk["code_presentation"].astype(str)
            if (
                not set(m_series.unique()).issubset(mod_to_idx)
                or not set(p_series.unique()).issubset(pres_to_idx)
                or not _can_use_exact_bitpack(chunk, modules, presentations)
            ):
                use_bitpack = False
            else:
                m_arr = m_series.map(mod_to_idx).to_numpy(dtype=np.uint64)
                p_arr = p_series.map(pres_to_idx).to_numpy(dtype=np.uint64)
                stu_arr = chunk["id_student"].to_numpy(dtype=np.uint64)
                site_arr = chunk["id_site"].to_numpy(dtype=np.uint64)
                date_arr = (chunk["date"].to_numpy(dtype=np.int64) + 100).astype(np.uint64)
                click_arr = chunk["sum_click"].to_numpy(dtype=np.uint16)

                packed = (
                    (m_arr << np.uint64(54))
                    | (p_arr << np.uint64(52))
                    | (stu_arr << np.uint64(30))
                    | (site_arr << np.uint64(9))
                    | date_arr
                )
                cand_chunks.append(packed)
                click_chunks.append(click_arr)
                continue

        # Safe exact tuple fallback for small arbitrary test fixtures
        for row in chunk.itertuples(index=False, name=None):
            fallback_rows.append(row)

    if use_bitpack and cand_chunks:
        cand_all = np.concatenate(cand_chunks)
        click_all = np.concatenate(click_chunks)
        del cand_chunks, click_chunks

        # Lexicographic sort by (candidate_key, sum_click) -> exact collision-free grouping!
        order = np.lexsort((click_all, cand_all))
        cand_sorted = cand_all[order]
        click_sorted = click_all[order]
        del cand_all, click_all, order

        same_cand = cand_sorted[1:] == cand_sorted[:-1]
        same_click = click_sorted[1:] == click_sorted[:-1]
        exact_dup_mask = same_cand & same_click
        diff_click_adj = same_cand & (~same_click)

        exact_dup_excess = int(np.sum(exact_dup_mask))
        unique_full_rows = total_rows - exact_dup_excess
        unique_cand_keys = total_rows - int(np.sum(same_cand))
        repeated_cand_excess = total_rows - unique_cand_keys
        cand_keys_with_diff_clicks = int(np.sum(diff_click_adj))  # count of distinct click transitions within repeated keys

        # Compute exact unique candidate keys that have >1 distinct sum_click value
        # A candidate key has >1 click value iff at least one adjacent transition has diff_click_adj == True
        # Since sorted by cand_key, count distinct cand_keys appearing in diff_click_adj positions
        diff_cands = cand_sorted[1:][diff_click_adj]
        distinct_cand_keys_diff_clicks = (
            int(1 + np.sum(diff_cands[1:] != diff_cands[:-1])) if diff_cands.size else 0
        )
        exact_cands = cand_sorted[1:][exact_dup_mask]
        distinct_cand_keys_exact_dups = (
            int(1 + np.sum(exact_cands[1:] != exact_cands[:-1])) if exact_cands.size else 0
        )

        # Breakdown of exact duplicate excess rows by sum_click bucket, module, and date < 0
        dup_clicks = click_sorted[1:][exact_dup_mask]
        dup_cands = cand_sorted[1:][exact_dup_mask]
        dedup_total_clicks = total_clicks_preserved - int(np.sum(dup_clicks, dtype=np.int64))

        click_bucket_counts = {
            "sum_click_eq_1": int(np.sum(dup_clicks == 1)),
            "sum_click_eq_2": int(np.sum(dup_clicks == 2)),
            "sum_click_3_to_5": int(np.sum((dup_clicks >= 3) & (dup_clicks <= 5))),
            "sum_click_gt_5": int(np.sum(dup_clicks > 5)),
        }
        dup_mod_idx = (dup_cands >> np.uint64(54)).astype(np.int64)
        by_module = {
            modules[i]: int(np.sum(dup_mod_idx == i)) for i in range(len(modules))
        }
        dup_dates = (dup_cands & np.uint64(0x1FF)).astype(np.int64) - 100
        pre_course_dups = int(np.sum(dup_dates < 0))
        in_course_dups = int(np.sum(dup_dates >= 0))

        # Group multiplicity distribution for exact duplicates
        method = "exact_collision_free_57bit_candidate_key_plus_uint16_click"
        del cand_sorted, click_sorted, dup_clicks, dup_cands, diff_cands, exact_cands
    else:
        # Exact Python Counter fallback (used only when test fixtures have arbitrary IDs/modules)
        if not fallback_rows and cand_chunks:
            # Should not happen unless mid-stream overflowed; reload cleanly
            fallback_rows = []
            for chunk in iter_student_vle_chunks(config):
                fallback_rows.extend(chunk.itertuples(index=False, name=None))
        full_counts = Counter(fallback_rows)
        unique_full_rows = len(full_counts)
        exact_dup_excess = total_rows - unique_full_rows
        cand_to_clicks: dict[tuple, set[int]] = {}
        by_mod_counter: Counter[str] = Counter()
        pre_course_dups = 0
        in_course_dups = 0
        click_bucket_counts = {"sum_click_eq_1": 0, "sum_click_eq_2": 0, "sum_click_3_to_5": 0, "sum_click_gt_5": 0}
        dedup_total_clicks = 0
        distinct_cand_keys_exact_dups = 0
        for (mod, pres, stu, site, dt, clk), cnt in full_counts.items():
            cand_to_clicks.setdefault((mod, pres, stu, site, dt), set()).add(int(clk))
            dedup_total_clicks += int(clk)
            if cnt > 1:
                excess = cnt - 1
                distinct_cand_keys_exact_dups += 1
                by_mod_counter[str(mod)] += excess
                if int(dt) < 0:
                    pre_course_dups += excess
                else:
                    in_course_dups += excess
                if clk == 1:
                    click_bucket_counts["sum_click_eq_1"] += excess
                elif clk == 2:
                    click_bucket_counts["sum_click_eq_2"] += excess
                elif 3 <= clk <= 5:
                    click_bucket_counts["sum_click_3_to_5"] += excess
                else:
                    click_bucket_counts["sum_click_gt_5"] += excess
        unique_cand_keys = len(cand_to_clicks)
        repeated_cand_excess = total_rows - unique_cand_keys
        distinct_cand_keys_diff_clicks = sum(1 for s in cand_to_clicks.values() if len(s) > 1)
        by_module = dict(by_mod_counter)
        method = "exact_tuple_counter_fallback"

    click_diff = total_clicks_preserved - dedup_total_clicks
    click_diff_pct = (click_diff / total_clicks_preserved * 100.0) if total_clicks_preserved else 0.0

    # Safe JSON conversion for sample records
    def _clean_samples(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [{k: (int(v) if isinstance(v, (np.integer,)) else str(v)) for k, v in row.items()} for row in items]

    result = {
        "method": method,
        "candidate_key": ["code_module", "code_presentation", "id_student", "id_site", "date"],
        "total_rows": total_rows,
        "unique_candidate_keys": unique_cand_keys,
        "repeated_candidate_key_excess_rows": repeated_cand_excess,
        "unique_full_rows": unique_full_rows,
        "exact_full_row_duplicate_excess_rows": exact_dup_excess,
        "exact_full_row_duplicate_pct": round(exact_dup_excess / total_rows * 100.0, 4) if total_rows else 0.0,
        "distinct_candidate_keys_with_exact_duplicates": distinct_cand_keys_exact_dups,
        "distinct_candidate_keys_with_different_sum_click": distinct_cand_keys_diff_clicks,
        "exact_duplicate_breakdown_by_sum_click": click_bucket_counts,
        "exact_duplicate_breakdown_by_module": by_module,
        "exact_duplicate_breakdown_by_timing": {
            "pre_course_date_lt_0": pre_course_dups,
            "in_course_date_gte_0": in_course_dups,
        },
        "total_clicks_sensitivity": {
            "preserved_total_clicks": total_clicks_preserved,
            "deduplicated_exact_total_clicks": dedup_total_clicks,
            "difference_clicks": click_diff,
            "difference_pct": round(click_diff_pct, 4),
        },
        "sample_exact_duplicate_rows": _clean_samples(sample_exact_dups),
        "sample_same_key_different_click_rows": _clean_samples(sample_diff_click_dups),
        "semantics_conclusion": (
            "AMBIGUOUS / UNRESOLVABLE FROM DATASET ALONE: studentVle.csv has no session_id or "
            "intraday timestamp. Many (student, site, date) keys legitimately appear multiple times "
            "with DIFFERENT sum_click values (e.g., 4 and 1), proving the table logs sub-day "
            "interaction events rather than strictly one daily aggregate row per key. Consequently, "
            "identical (student, site, date, sum_click) rows—predominantly small click bursts such "
            "as sum_click=1—cannot be proven to be ETL duplicate bugs rather than two genuine "
            "separate visits of equal click count on the same day."
        ),
        "chosen_policy": config.duplicate_policy,
        "policy_rationale": (
            "Default policy is 'preserve' (retain all rows in studentVle.csv) until stronger "
            "provenance proves logging duplication. 'drop_exact' remains configurable for future "
            "sensitivity experiments."
            if config.duplicate_policy == "preserve"
            else "Configured override 'drop_exact' removes exact full-row duplicates during aggregation."
        ),
    }

    logger.info(
        "Duplicate investigation complete: total=%d, exact_dup_excess=%d (%.2f%%), "
        "diff_click_keys=%d, click_diff=%.2f%%, policy=%s",
        total_rows,
        exact_dup_excess,
        result["exact_full_row_duplicate_pct"],
        distinct_cand_keys_diff_clicks,
        click_diff_pct,
        config.duplicate_policy,
    )
    return result

