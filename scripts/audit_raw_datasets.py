"""Read-only, chunk-safe, reproducible raw dataset audit script.

Inspects all files inside backend/data/raw/ (never modifies, deletes, renames,
merges, or synthesizes any records) and writes machine-readable artifacts to
reports/dataset_audit/:
  - dataset_summary.json
  - data_quality_report.csv

Usage:
    python scripts/audit_raw_datasets.py
"""

from __future__ import annotations

import csv
import json
import math
import os
from collections import Counter, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "backend" / "data" / "raw"
REPORT_DIR = PROJECT_ROOT / "reports" / "dataset_audit"
LARGE_FILE_THRESHOLD_BYTES = 20 * 1024 * 1024  # 20 MB -> chunked processing
CHUNK_SIZE = 250_000

EXPECTED_FILES = {
    "oulad": [
        "studentInfo.csv",
        "studentAssessment.csv",
        "assessments.csv",
        "studentVle.csv",
        "vle.csv",
        "courses.csv",
        "studentRegistration.csv",
    ],
    "uci_student": [
        "student-mat.csv",
        "student-por.csv",
    ],
    "assistments": [],  # No assumed fixed filenames
}

SENTINEL_TOKENS = {"?", "NA", "N/A", "na", "n/a", "NULL", "null", "None", "none", "NaN", "nan", "-", ""}


def human_size(num_bytes: int) -> str:
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024.0 or unit == "GB":
            return f"{value:.2f} {unit}"
        value /= 1024.0
    return f"{num_bytes} B"


def detect_encoding_and_delimiter(file_path: Path) -> tuple[str, str]:
    """Sniff encoding (utf-8 -> utf-8-sig -> cp1252 -> latin-1) and delimiter from first 8 KB."""
    raw_bytes = file_path.read_bytes()[:16384] if file_path.stat().st_size < 16384 else _read_head_bytes(file_path, 16384)
    encoding = "latin-1"
    sample_text = ""
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            sample_text = raw_bytes.decode(enc)
            encoding = enc
            break
        except UnicodeDecodeError:
            continue

    first_line = sample_text.splitlines()[0] if sample_text.splitlines() else ""
    candidates = {",": first_line.count(","), ";": first_line.count(";"), "\t": first_line.count("\t")}
    delimiter = max(candidates, key=candidates.get)
    if candidates[delimiter] == 0:
        delimiter = ","
    return encoding, delimiter


def _read_head_bytes(file_path: Path, n: int) -> bytes:
    with file_path.open("rb") as f:
        return f.read(n)


def _verify_full_encoding(file_path: Path, candidate: str) -> str:
    """Confirm candidate encoding decodes the entire file (sample up to full file for <= 150 MB)."""
    for enc in [candidate, "utf-8-sig", "utf-8", "cp1252", "latin-1"]:
        try:
            with file_path.open("r", encoding=enc, errors="strict") as f:
                while f.read(1024 * 1024):
                    pass
            return enc
        except UnicodeDecodeError:
            continue
    return "latin-1"


def _json_safe(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, (np.integer,)):
        return int(val)
    if isinstance(val, (np.floating, float)):
        if math.isnan(val) or math.isinf(val):
            return None
        return round(float(val), 6)
    if isinstance(val, (np.bool_, bool)):
        return bool(val)
    return val


def _df_records_safe(df: pd.DataFrame) -> list[dict[str, Any]]:
    records = []
    for row in df.to_dict(orient="records"):
        records.append({str(k): _json_safe(v) for k, v in row.items()})
    return records


def _classify_format(path: Path) -> str:
    ext = path.suffix.lower()
    mapping = {
        ".csv": "CSV",
        ".txt": "TXT",
        ".names": "TXT/Metadata (.names)",
        ".r": "R Script",
        ".xlsx": "Excel (.xlsx)",
        ".xls": "Excel (.xls)",
        ".zip": "ZIP Archive",
    }
    return mapping.get(ext, ext.upper().lstrip(".") or "Unknown")


def _check_numeric_string_column(series: pd.Series) -> dict[str, Any]:
    non_null = series.dropna().astype(str).str.strip()
    sentinel_counts = {tok: int((non_null == tok).sum()) for tok in SENTINEL_TOKENS if (non_null == tok).any()}
    non_sentinel = non_null[~non_null.isin(SENTINEL_TOKENS)]
    coerced = pd.to_numeric(non_sentinel, errors="coerce")
    bad_mask = coerced.isna()
    bad_examples = non_sentinel[bad_mask].value_counts().head(5).to_dict()
    return {
        "sentinel_counts": sentinel_counts,
        "non_numeric_count": int(bad_mask.sum()),
        "non_numeric_examples": {str(k): int(v) for k, v in bad_examples.items()},
    }


def _numeric_summary(series: pd.Series) -> dict[str, Any]:
    s = pd.to_numeric(series, errors="coerce").dropna()
    if s.empty:
        return {}
    q1, med, q3 = np.percentile(s, [25, 50, 75])
    iqr = q3 - q1
    lo_fence = q1 - 1.5 * iqr
    hi_fence = q3 + 1.5 * iqr
    iqr_outliers = int(((s < lo_fence) | (s > hi_fence)).sum()) if iqr > 0 else 0
    return {
        "count_valid_numeric": int(len(s)),
        "min": _json_safe(s.min()),
        "p1": _json_safe(np.percentile(s, 1)),
        "p25": _json_safe(q1),
        "median": _json_safe(med),
        "mean": _json_safe(s.mean()),
        "p75": _json_safe(q3),
        "p99": _json_safe(np.percentile(s, 99)),
        "max": _json_safe(s.max()),
        "std": _json_safe(s.std(ddof=1)) if len(s) > 1 else 0.0,
        "negative_count": int((s < 0).sum()),
        "zero_count": int((s == 0).sum()),
        "iqr_outlier_count": iqr_outliers,
        "iqr_lower_fence": _json_safe(lo_fence),
        "iqr_upper_fence": _json_safe(hi_fence),
    }


def audit_standard_csv(file_path: Path, dataset_group: str) -> dict[str, Any]:
    """Full exact inspection for small/medium CSV files (< 20 MB)."""
    size_bytes = file_path.stat().st_size
    enc_guess, delim = detect_encoding_and_delimiter(file_path)
    encoding = _verify_full_encoding(file_path, enc_guess)

    # Read raw strings first to detect sentinel values like '?' accurately without silent coercion
    df_raw = pd.read_csv(
        file_path,
        sep=delim,
        encoding=encoding,
        dtype=str,
        keep_default_na=False,
        low_memory=False,
    )
    # Standard pandas inferred read for dtypes & memory usage
    df = pd.read_csv(
        file_path,
        sep=delim,
        encoding=encoding,
        na_values=["", "NA", "N/A", "null", "NULL", "None", "NaN", "?"],
        keep_default_na=True,
        low_memory=False,
    )

    n_rows, n_cols = df.shape
    mem_bytes = int(df.memory_usage(deep=True).sum())
    dup_rows = int(df.duplicated().sum())
    dup_raw_rows = int(df_raw.duplicated().sum())

    # Detect whitespace issues in string columns
    columns_info: list[dict[str, Any]] = []
    quality_rows: list[dict[str, Any]] = []

    for col in df.columns:
        raw_col = df_raw[col]
        parsed_col = df[col]
        blank_count = int((raw_col.str.strip() == "").sum())
        qmark_count = int((raw_col.str.strip() == "?").sum())
        other_sentinel = {
            tok: int((raw_col.str.strip() == tok).sum())
            for tok in SENTINEL_TOKENS
            if tok not in ("", "?") and int((raw_col.str.strip() == tok).sum()) > 0
        }
        missing_count = int(parsed_col.isna().sum())
        missing_pct = (missing_count / n_rows * 100.0) if n_rows else 0.0
        nunique = int(parsed_col.nunique(dropna=True))
        dtype_str = str(parsed_col.dtype)
        is_numeric = pd.api.types.is_numeric_dtype(parsed_col)
        leading_trailing_ws = int((raw_col != raw_col.str.strip()).sum())

        col_entry: dict[str, Any] = {
            "name": str(col),
            "dtype": dtype_str,
            "unique_values": nunique,
            "missing_count": missing_count,
            "missing_pct": round(missing_pct, 4),
            "raw_empty_string_count": blank_count,
            "raw_question_mark_count": qmark_count,
            "other_sentinel_counts": other_sentinel,
            "leading_trailing_whitespace_count": leading_trailing_ws,
        }

        num_stats = {}
        top_cats = {}
        non_num_cnt = 0
        if is_numeric:
            num_stats = _numeric_summary(parsed_col)
            col_entry["numeric_stats"] = num_stats
            # Check raw non-numeric tokens aside from sentinels
            chk = _check_numeric_string_column(raw_col)
            non_num_cnt = chk["non_numeric_count"]
            if non_num_cnt:
                col_entry["raw_non_numeric_count"] = non_num_cnt
                col_entry["raw_non_numeric_examples"] = chk["non_numeric_examples"]
        else:
            vc = parsed_col.dropna().astype(str).value_counts()
            top_cats = {str(k): int(v) for k, v in vc.head(15).items()}
            col_entry["top_values"] = top_cats
            # Check if an object column actually contains numeric-like strings + stray text
            chk = _check_numeric_string_column(raw_col)
            non_num_cnt = chk["non_numeric_count"]
            if nunique <= 25:
                col_entry["all_values"] = {str(k): int(v) for k, v in vc.items()}

        columns_info.append(col_entry)
        quality_rows.append(
            {
                "dataset_group": dataset_group,
                "filename": file_path.name,
                "read_mode": "full",
                "total_rows": n_rows,
                "duplicate_rows": dup_rows,
                "column_name": str(col),
                "dtype": dtype_str,
                "missing_count": missing_count,
                "missing_pct": round(missing_pct, 4),
                "raw_empty_or_qmark_count": blank_count + qmark_count,
                "unique_values": nunique,
                "min_value": num_stats.get("min", ""),
                "max_value": num_stats.get("max", ""),
                "mean_value": num_stats.get("mean", ""),
                "negative_count": num_stats.get("negative_count", ""),
                "zero_count": num_stats.get("zero_count", ""),
                "iqr_outlier_count": num_stats.get("iqr_outlier_count", ""),
                "notes": (
                    f"qmark={qmark_count}; " if qmark_count else ""
                ) + (
                    f"whitespace={leading_trailing_ws}; " if leading_trailing_ws else ""
                ) + (
                    f"non_numeric={non_num_cnt}" if (is_numeric and non_num_cnt) else ""
                ),
            }
        )

    return {
        "dataset_group": dataset_group,
        "filename": file_path.name,
        "relative_path": str(file_path.relative_to(PROJECT_ROOT)).replace("\\", "/"),
        "file_size_bytes": size_bytes,
        "file_size_human": human_size(size_bytes),
        "read_mode": "full_exact",
        "encoding": encoding,
        "delimiter": delim,
        "total_rows": n_rows,
        "total_columns": n_cols,
        "column_names": [str(c) for c in df.columns],
        "memory_usage_bytes": mem_bytes,
        "memory_usage_human": human_size(mem_bytes),
        "duplicate_rows_parsed": dup_rows,
        "duplicate_rows_raw_strings": dup_raw_rows,
        "head_5": _df_records_safe(df.head(5)),
        "tail_5": _df_records_safe(df.tail(5)),
        "columns": columns_info,
        "_quality_rows": quality_rows,
        "_df": df,
        "_df_raw": df_raw,
    }


def audit_large_csv_chunked(file_path: Path, dataset_group: str) -> dict[str, Any]:
    """Chunk-based exact inspection for large CSV files (>= 20 MB)."""
    size_bytes = file_path.stat().st_size
    enc_guess, delim = detect_encoding_and_delimiter(file_path)
    encoding = _verify_full_encoding(file_path, enc_guess)

    total_rows = 0
    col_names: list[str] = []
    head_records: list[dict[str, Any]] = []
    tail_deque: deque[dict[str, Any]] = deque(maxlen=5)
    mem_estimate_bytes = 0

    missing_counts: Counter[str] = Counter()
    empty_counts: Counter[str] = Counter()
    qmark_counts: Counter[str] = Counter()
    ws_counts: Counter[str] = Counter()
    non_num_counts: Counter[str] = Counter()
    non_num_examples: dict[str, Counter[str]] = {}

    # Exact unique tracking for every column (if cardinality stays reasonable; fallback note if capped)
    unique_sets: dict[str, set[str]] = {}
    unique_capped: set[str] = set()
    UNIQUE_CAP = 1_500_000

    # Streaming numeric accumulators
    num_count: Counter[str] = Counter()
    num_sum: dict[str, float] = {}
    num_sumsq: dict[str, float] = {}
    num_min: dict[str, float] = {}
    num_max: dict[str, float] = {}
    num_neg: Counter[str] = Counter()
    num_zero: Counter[str] = Counter()

    # Exact sample values for categorical distribution (only tracked up to 40 distinct values)
    small_cat_counters: dict[str, Counter[str]] = {}
    small_cat_overflow: set[str] = set()

    # Duplicate row detection using 64-bit pandas row hash arrays (low RAM: ~8 bytes/row)
    hash_arrays: list[np.ndarray] = []

    # Sample first chunk for dtype inference
    first_chunk_dtypes: dict[str, str] = {}

    # Special accumulators for dataset-specific checks
    assist_order_ids: set[str] = set()
    assist_dup_order_id_rows = 0
    assist_pair_user_skill: set[tuple[str, str]] = set()
    assist_correct_vals: Counter[str] = Counter()
    assist_hint_gt_total = 0
    assist_attempt_zero = 0
    assist_ms_neg = 0
    assist_overlap_neg = 0
    assist_user_counts: Counter[str] = Counter()
    assist_skill_missing_both = 0
    assist_skill_id_missing = 0
    assist_skill_name_missing = 0
    assist_correct_bad = 0
    assist_seq_nonempty = 0

    oulad_vle_student_modules: set[tuple[str, str, str]] = set()
    oulad_vle_sites: set[tuple[str, str, str]] = set()
    oulad_vle_date_neg = 0
    oulad_vle_click_le_zero = 0
    oulad_vle_sum_click_total = 0
    oulad_vle_click_samples: list[float] = []

    reader = pd.read_csv(
        file_path,
        sep=delim,
        encoding=encoding,
        dtype=str,
        keep_default_na=False,
        chunksize=CHUNK_SIZE,
        low_memory=False,
    )

    sample_for_types: pd.DataFrame | None = None
    chunk_idx = 0
    for chunk in reader:
        if chunk_idx == 0:
            col_names = [str(c) for c in chunk.columns]
            for c in col_names:
                unique_sets[c] = set()
                small_cat_counters[c] = Counter()
                non_num_examples[c] = Counter()
                num_sum[c] = 0.0
                num_sumsq[c] = 0.0
            # Parse first chunk normally to infer dtypes and estimate full memory
            sample_for_types = pd.read_csv(
                file_path,
                sep=delim,
                encoding=encoding,
                na_values=["", "NA", "N/A", "null", "NULL", "None", "NaN", "?"],
                keep_default_na=True,
                nrows=min(len(chunk), 50_000),
                low_memory=False,
            )
            first_chunk_dtypes = {str(c): str(sample_for_types[c].dtype) for c in col_names}
            head_records = _df_records_safe(sample_for_types.head(5))

        n = len(chunk)
        total_rows += n
        mem_estimate_bytes += int(chunk.memory_usage(deep=True).sum())

        # Keep last 5 rows
        for row in chunk.tail(5).to_dict(orient="records"):
            tail_deque.append({str(k): (v if v != "" else None) for k, v in row.items()})

        # Hash rows for duplicate detection (64-bit hash; note method clearly)
        h = pd.util.hash_pandas_object(chunk, index=False).to_numpy(dtype=np.uint64)
        hash_arrays.append(h)

        for c in col_names:
            raw_s = chunk[c]
            stripped = raw_s.str.strip()
            ws_counts[c] += int((raw_s != stripped).sum())
            emp_mask = stripped == ""
            qm_mask = stripped == "?"
            miss_mask = stripped.isin(SENTINEL_TOKENS)

            empty_counts[c] += int(emp_mask.sum())
            qmark_counts[c] += int(qm_mask.sum())
            missing_counts[c] += int(miss_mask.sum())

            non_miss = stripped[~miss_mask]

            # Track uniques up to cap
            if c not in unique_capped:
                unique_sets[c].update(non_miss.unique().tolist())
                if len(unique_sets[c]) > UNIQUE_CAP:
                    unique_capped.add(c)
                    unique_sets[c].clear()

            # Track small categorical counts
            if c not in small_cat_overflow:
                vc = non_miss.value_counts()
                for k, v in vc.items():
                    small_cat_counters[c][str(k)] += int(v)
                if len(small_cat_counters[c]) > 40:
                    small_cat_overflow.add(c)
                    small_cat_counters[c].clear()

            # Numeric accumulators for columns detected as numeric in sample
            dt = first_chunk_dtypes.get(c, "object")
            if dt.startswith(("int", "float")):
                coerced = pd.to_numeric(non_miss, errors="coerce")
                bad = coerced.isna()
                if bad.any():
                    non_num_counts[c] += int(bad.sum())
                    for k, v in non_miss[bad].value_counts().head(5).items():
                        non_num_examples[c][str(k)] += int(v)
                valid = coerced.dropna().to_numpy(dtype=np.float64)
                if valid.size:
                    num_count[c] += int(valid.size)
                    num_sum[c] += float(np.sum(valid))
                    num_sumsq[c] += float(np.sum(valid * valid))
                    cmin = float(np.min(valid))
                    cmax = float(np.max(valid))
                    num_min[c] = cmin if c not in num_min else min(num_min[c], cmin)
                    num_max[c] = cmax if c not in num_max else max(num_max[c], cmax)
                    num_neg[c] += int(np.sum(valid < 0))
                    num_zero[c] += int(np.sum(valid == 0))

        # Dataset-specific streaming checks
        if dataset_group == "oulad" and file_path.name == "studentVle.csv":
            dates = pd.to_numeric(chunk["date"], errors="coerce")
            clicks = pd.to_numeric(chunk["sum_click"], errors="coerce")
            oulad_vle_date_neg += int((dates < 0).sum())
            oulad_vle_click_le_zero += int((clicks <= 0).sum())
            oulad_vle_sum_click_total += int(clicks.dropna().sum())
            if chunk_idx == 0:
                oulad_vle_click_samples = clicks.dropna().to_numpy(dtype=np.float64).tolist()
            # Track unique (module, pres, student) & (module, pres, site)
            mods = chunk["code_module"].tolist()
            press = chunk["code_presentation"].tolist()
            stus = chunk["id_student"].tolist()
            sites = chunk["id_site"].tolist()
            oulad_vle_student_modules.update(zip(mods, press, stus))
            oulad_vle_sites.update(zip(mods, press, sites))

        if dataset_group == "assistments":
            if "order_id" in chunk.columns:
                oids = chunk["order_id"].tolist()
                for oid in oids:
                    if oid in assist_order_ids:
                        assist_dup_order_id_rows += 1
                    else:
                        assist_order_ids.add(oid)
            if "user_id" in chunk.columns:
                assist_user_counts.update(chunk["user_id"].tolist())
            if "user_id" in chunk.columns and "skill_id" in chunk.columns:
                sid_list = chunk["skill_id"].tolist()
                uid_list = chunk["user_id"].tolist()
                for u, s in zip(uid_list, sid_list):
                    if s and s not in SENTINEL_TOKENS:
                        assist_pair_user_skill.add((u, s))
            if "skill_id" in chunk.columns:
                s_miss = chunk["skill_id"].str.strip().isin(SENTINEL_TOKENS)
                assist_skill_id_missing += int(s_miss.sum())
                if "skill_name" in chunk.columns:
                    sn_miss = chunk["skill_name"].str.strip().isin(SENTINEL_TOKENS)
                    assist_skill_name_missing += int(sn_miss.sum())
                    assist_skill_missing_both += int((s_miss & sn_miss).sum())
            if "correct" in chunk.columns:
                vc_corr = chunk["correct"].str.strip().value_counts()
                for k, v in vc_corr.items():
                    assist_correct_vals[str(k)] += int(v)
                    if str(k) not in {"0", "1", "0.0", "1.0"}:
                        assist_correct_bad += int(v)
            if "hint_count" in chunk.columns and "hint_total" in chunk.columns:
                hc = pd.to_numeric(chunk["hint_count"], errors="coerce")
                ht = pd.to_numeric(chunk["hint_total"], errors="coerce")
                assist_hint_gt_total += int((hc > ht).sum())
            if "attempt_count" in chunk.columns:
                ac = pd.to_numeric(chunk["attempt_count"], errors="coerce")
                assist_attempt_zero += int((ac == 0).sum())
            ms_col = "ms_first_response_time" if "ms_first_response_time" in chunk.columns else "ms_first_response"
            if ms_col in chunk.columns:
                ms = pd.to_numeric(chunk[ms_col], errors="coerce")
                assist_ms_neg += int((ms < 0).sum())
            if "overlap_time" in chunk.columns:
                ot = pd.to_numeric(chunk["overlap_time"], errors="coerce")
                assist_overlap_neg += int((ot < 0).sum())
            if "sequence_id" in chunk.columns:
                assist_seq_nonempty += int((~chunk["sequence_id"].str.strip().isin(SENTINEL_TOKENS)).sum())

        chunk_idx += 1

    all_hashes = np.concatenate(hash_arrays) if hash_arrays else np.array([], dtype=np.uint64)
    if all_hashes.size:
        all_hashes.sort()
        dup_rows_hash = int(np.sum(all_hashes[1:] == all_hashes[:-1]))
    else:
        dup_rows_hash = 0

    columns_info: list[dict[str, Any]] = []
    quality_rows: list[dict[str, Any]] = []
    for c in col_names:
        miss = missing_counts[c]
        miss_pct = (miss / total_rows * 100.0) if total_rows else 0.0
        dt = first_chunk_dtypes.get(c, "object")
        nunique_val: Any = f">{UNIQUE_CAP} (capped)" if c in unique_capped else len(unique_sets[c])
        col_entry: dict[str, Any] = {
            "name": c,
            "dtype": dt,
            "unique_values": nunique_val,
            "missing_count": int(miss),
            "missing_pct": round(miss_pct, 4),
            "raw_empty_string_count": int(empty_counts[c]),
            "raw_question_mark_count": int(qmark_counts[c]),
            "leading_trailing_whitespace_count": int(ws_counts[c]),
        }
        num_stats: dict[str, Any] = {}
        if num_count[c] > 0:
            cnt = num_count[c]
            mean = num_sum[c] / cnt
            var = max(0.0, (num_sumsq[c] / cnt) - mean * mean)
            num_stats = {
                "count_valid_numeric": int(cnt),
                "min": _json_safe(num_min[c]),
                "mean": _json_safe(mean),
                "max": _json_safe(num_max[c]),
                "std": _json_safe(math.sqrt(var)),
                "negative_count": int(num_neg[c]),
                "zero_count": int(num_zero[c]),
            }
            col_entry["numeric_stats"] = num_stats
            if non_num_counts[c]:
                col_entry["raw_non_numeric_count"] = int(non_num_counts[c])
                col_entry["raw_non_numeric_examples"] = dict(non_num_examples[c].most_common(5))
        if c not in small_cat_overflow and small_cat_counters[c]:
            col_entry["all_values"] = dict(small_cat_counters[c].most_common(40))
        columns_info.append(col_entry)

        quality_rows.append(
            {
                "dataset_group": dataset_group,
                "filename": file_path.name,
                "read_mode": "chunked",
                "total_rows": total_rows,
                "duplicate_rows": dup_rows_hash,
                "column_name": c,
                "dtype": dt,
                "missing_count": int(miss),
                "missing_pct": round(miss_pct, 4),
                "raw_empty_or_qmark_count": int(empty_counts[c] + qmark_counts[c]),
                "unique_values": nunique_val,
                "min_value": num_stats.get("min", ""),
                "max_value": num_stats.get("max", ""),
                "mean_value": num_stats.get("mean", ""),
                "negative_count": num_stats.get("negative_count", ""),
                "zero_count": num_stats.get("zero_count", ""),
                "iqr_outlier_count": "not_exact_chunked",
                "notes": (
                    f"dup_method=64bit_pandas_hash; "
                    + (f"whitespace={ws_counts[c]}; " if ws_counts[c] else "")
                    + (f"non_numeric={non_num_counts[c]}" if non_num_counts[c] else "")
                ),
            }
        )

    # Approximate parsed in-memory size based on sample chunk ratio
    est_parsed_mem = 0
    if sample_for_types is not None and len(sample_for_types) > 0:
        est_parsed_mem = int(sample_for_types.memory_usage(deep=True).sum() * (total_rows / len(sample_for_types)))

    result: dict[str, Any] = {
        "dataset_group": dataset_group,
        "filename": file_path.name,
        "relative_path": str(file_path.relative_to(PROJECT_ROOT)).replace("\\", "/"),
        "file_size_bytes": size_bytes,
        "file_size_human": human_size(size_bytes),
        "read_mode": f"chunked (chunk_size={CHUNK_SIZE})",
        "encoding": encoding,
        "delimiter": delim,
        "total_rows": total_rows,
        "total_columns": len(col_names),
        "column_names": col_names,
        "memory_usage_bytes": est_parsed_mem,
        "memory_usage_human": f"~{human_size(est_parsed_mem)} (estimated parsed DF; string chunks sum={human_size(mem_estimate_bytes)})",
        "duplicate_rows_hash_64bit": dup_rows_hash,
        "head_5": head_records,
        "tail_5": list(tail_deque),
        "columns": columns_info,
        "_quality_rows": quality_rows,
    }

    if dataset_group == "oulad" and file_path.name == "studentVle.csv":
        extra: dict[str, Any] = {
            "unique_student_module_pres": len(oulad_vle_student_modules),
            "unique_module_pres_sites": len(oulad_vle_sites),
            "negative_date_rows": oulad_vle_date_neg,
            "sum_click_le_zero_rows": oulad_vle_click_le_zero,
            "total_clicks_sum": oulad_vle_sum_click_total,
            "_student_modules": oulad_vle_student_modules,
            "_sites": oulad_vle_sites,
        }
        if oulad_vle_click_samples:
            extra["first_chunk_sum_click_p95"] = _json_safe(np.percentile(oulad_vle_click_samples, 95))
            extra["first_chunk_sum_click_p99"] = _json_safe(np.percentile(oulad_vle_click_samples, 99))
        result["dataset_specific"] = extra

    if dataset_group == "assistments":
        seq_lengths = list(assist_user_counts.values()) if assist_user_counts else []
        result["dataset_specific"] = {
            "unique_users": len(assist_user_counts),
            "unique_order_ids": len(assist_order_ids) if assist_order_ids else None,
            "duplicate_order_id_rows": assist_dup_order_id_rows,
            "unique_user_skill_pairs": len(assist_pair_user_skill),
            "skill_id_missing_rows": assist_skill_id_missing,
            "skill_name_missing_rows": assist_skill_name_missing,
            "both_skill_id_and_name_missing_rows": assist_skill_missing_both,
            "correct_value_counts": dict(assist_correct_vals.most_common(15)),
            "correct_non_binary_rows": assist_correct_bad,
            "hint_count_gt_hint_total_rows": assist_hint_gt_total,
            "attempt_count_zero_rows": assist_attempt_zero,
            "ms_first_response_negative_rows": assist_ms_neg,
            "overlap_time_negative_rows": assist_overlap_neg,
            "sequence_id_nonempty_rows": assist_seq_nonempty,
            "interactions_per_user_stats": (
                {
                    "min": int(min(seq_lengths)),
                    "median": _json_safe(np.median(seq_lengths)),
                    "mean": _json_safe(np.mean(seq_lengths)),
                    "p95": _json_safe(np.percentile(seq_lengths, 95)),
                    "max": int(max(seq_lengths)),
                }
                if seq_lengths
                else {}
            ),
        }

    return result


def inspect_oulad_relationships(oulad_results: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Compute exact relational integrity, target stats, and leakage diagnostics across OULAD tables."""
    si = oulad_results["studentInfo.csv"]["_df"]
    sr = oulad_results["studentRegistration.csv"]["_df"]
    sa = oulad_results["studentAssessment.csv"]["_df"]
    asmt = oulad_results["assessments.csv"]["_df"]
    vle = oulad_results["vle.csv"]["_df"]
    crs = oulad_results["courses.csv"]["_df"]
    svle_extra = oulad_results["studentVle.csv"].get("dataset_specific", {})

    # Primary key checks
    pk_checks = {
        "courses (code_module, code_presentation)": {
            "rows": int(len(crs)),
            "unique_keys": int(crs.drop_duplicates(["code_module", "code_presentation"]).shape[0]),
        },
        "assessments (id_assessment)": {
            "rows": int(len(asmt)),
            "unique_keys": int(asmt["id_assessment"].nunique()),
        },
        "vle (id_site)": {
            "rows": int(len(vle)),
            "unique_keys": int(vle["id_site"].nunique()),
        },
        "vle (code_module, code_presentation, id_site)": {
            "rows": int(len(vle)),
            "unique_keys": int(vle.drop_duplicates(["code_module", "code_presentation", "id_site"]).shape[0]),
        },
        "studentInfo (code_module, code_presentation, id_student)": {
            "rows": int(len(si)),
            "unique_keys": int(si.drop_duplicates(["code_module", "code_presentation", "id_student"]).shape[0]),
        },
        "studentRegistration (code_module, code_presentation, id_student)": {
            "rows": int(len(sr)),
            "unique_keys": int(sr.drop_duplicates(["code_module", "code_presentation", "id_student"]).shape[0]),
        },
        "studentAssessment (id_student, id_assessment)": {
            "rows": int(len(sa)),
            "unique_keys": int(sa.drop_duplicates(["id_student", "id_assessment"]).shape[0]),
        },
    }

    # Unique students & multi-module enrollment overlap (group leakage risk!)
    stu_enrolls = si.groupby("id_student").size()
    si_keys = set(zip(si["code_module"].astype(str), si["code_presentation"].astype(str), si["id_student"].astype(str)))
    sr_keys = set(zip(sr["code_module"].astype(str), sr["code_presentation"].astype(str), sr["id_student"].astype(str)))
    crs_keys = set(zip(crs["code_module"].astype(str), crs["code_presentation"].astype(str)))
    vle_keys = set(zip(vle["code_module"].astype(str), vle["code_presentation"].astype(str), vle["id_site"].astype(str)))

    svle_stu_keys = svle_extra.get("_student_modules", set())
    svle_site_keys = svle_extra.get("_sites", set())

    # Join studentInfo + studentRegistration for leakage verification
    merged_si_sr = si.merge(sr, on=["code_module", "code_presentation", "id_student"], how="inner")
    unreg_not_null = merged_si_sr["date_unregistration"].notna()
    unreg_vs_final = (
        merged_si_sr.assign(has_unreg=unreg_not_null)
        .groupby(["final_result", "has_unreg"])
        .size()
        .unstack(fill_value=0)
        .to_dict(orient="index")
    )

    # Check date_unregistration < date_registration
    bad_reg_order = int((merged_si_sr["date_unregistration"] < merged_si_sr["date_registration"]).sum())

    # Join studentAssessment + assessments for score/submission/weight checks
    sa_asmt = sa.merge(asmt, on="id_assessment", how="left")
    sa_orphan = int(sa_asmt["code_module"].isna().sum())
    score_series = pd.to_numeric(sa["score"], errors="coerce")
    score_out_of_range = int(((score_series < 0) | (score_series > 100)).sum())
    exam_rows_in_sa = sa_asmt[sa_asmt["assessment_type"] == "Exam"]
    late_submissions = int((sa_asmt["date_submitted"] > sa_asmt["date"]).sum())
    pre_start_submissions = int((sa_asmt["date_submitted"] < 0).sum())

    # Check assessment weights per course presentation
    weight_sums_all = asmt.groupby(["code_module", "code_presentation"])["weight"].sum()
    weight_sums_non_exam = (
        asmt[asmt["assessment_type"] != "Exam"].groupby(["code_module", "code_presentation"])["weight"].sum()
    )
    weight_anomalies_non_exam = {
        f"{k[0]}_{k[1]}": _json_safe(v) for k, v in weight_sums_non_exam.items() if abs(v - 100.0) > 1e-6
    }
    exam_counts = asmt[asmt["assessment_type"] == "Exam"].groupby(["code_module", "code_presentation"]).size()

    # Check assessments date > module length
    asmt_crs = asmt.merge(crs, on=["code_module", "code_presentation"], how="left")
    asmt_past_end = int((asmt_crs["date"] > asmt_crs["module_presentation_length"]).sum())
    asmt_missing_date_by_type = asmt[asmt["date"].isna()]["assessment_type"].value_counts().to_dict()

    # Check VLE week_from > week_to
    vle_bad_weeks = int((vle["week_from"] > vle["week_to"]).sum())

    # Check students with NO VLE or NO assessment records
    sa_students = set(sa["id_student"].astype(str))
    si_students = set(si["id_student"].astype(str))
    si_keys_no_vle = len(si_keys - svle_stu_keys)
    svle_orphan_stu = len(svle_stu_keys - si_keys)
    svle_orphan_site = len(svle_site_keys - vle_keys)

    return {
        "primary_key_checks": pk_checks,
        "unique_students_studentInfo": int(si["id_student"].nunique()),
        "students_enrolled_in_multiple_module_presentations": int((stu_enrolls > 1).sum()),
        "max_enrollments_per_student": int(stu_enrolls.max()),
        "studentInfo_vs_studentRegistration_exact_key_match": {
            "in_studentInfo_only": len(si_keys - sr_keys),
            "in_studentRegistration_only": len(sr_keys - si_keys),
        },
        "course_presentation_keys": {
            "total": len(crs_keys),
            "modules": sorted(crs["code_module"].unique().tolist()),
            "presentations": sorted(crs["code_presentation"].unique().tolist()),
        },
        "final_result_distribution": {str(k): int(v) for k, v in si["final_result"].value_counts().items()},
        "final_result_vs_has_unregistration": {
            str(k): {str(inner_k): int(inner_v) for inner_k, inner_v in v.items()}
            for k, v in unreg_vs_final.items()
        },
        "date_unregistration_before_registration_count": bad_reg_order,
        "studentAssessment_checks": {
            "orphan_id_assessment_rows": sa_orphan,
            "score_outside_0_100": score_out_of_range,
            "score_missing_count": int(sa["score"].isna().sum()),
            "is_banked_counts": {str(k): int(v) for k, v in sa["is_banked"].value_counts().items()},
            "assessment_type_counts_in_studentAssessment": {
                str(k): int(v) for k, v in sa_asmt["assessment_type"].value_counts().items()
            },
            "exam_rows_present_in_studentAssessment": int(len(exam_rows_in_sa)),
            "exam_modules_present_in_studentAssessment": sorted(exam_rows_in_sa["code_module"].dropna().unique().tolist()),
            "late_submissions_after_due_date": late_submissions,
            "pre_course_submissions_date_lt_0": pre_start_submissions,
            "students_in_info_with_zero_assessments": len(si_students - sa_students),
        },
        "assessments_checks": {
            "assessment_type_counts": {str(k): int(v) for k, v in asmt["assessment_type"].value_counts().items()},
            "missing_date_by_type": {str(k): int(v) for k, v in asmt_missing_date_by_type.items()},
            "date_past_module_length_count": asmt_past_end,
            "non_exam_weight_sum_not_100": weight_anomalies_non_exam,
            "all_weight_sums_summary": {
                "min": _json_safe(weight_sums_all.min()),
                "max": _json_safe(weight_sums_all.max()),
                "unique_sums": sorted({_json_safe(v) for v in weight_sums_all.tolist()}),
            },
            "presentations_with_exam": int(len(exam_counts)),
        },
        "vle_checks": {
            "activity_type_counts": {str(k): int(v) for k, v in vle["activity_type"].value_counts().items()},
            "week_from_gt_week_to_count": vle_bad_weeks,
            "studentInfo_enrollments_with_zero_vle_rows": si_keys_no_vle,
            "studentVle_orphan_enrollment_keys": svle_orphan_stu,
            "studentVle_orphan_site_keys": svle_orphan_site,
        },
    }


def inspect_uci_specific(uci_results: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Inspect G1/G2/G3 ranges, zeros, correlations, absences, and read-only cross-file overlap."""
    mat = uci_results["student-mat.csv"]["_df"]
    por = uci_results["student-por.csv"]["_df"]

    def grade_stats(df: pd.DataFrame) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for g in ("G1", "G2", "G3"):
            s = df[g]
            out[g] = {
                "min": _json_safe(s.min()),
                "max": _json_safe(s.max()),
                "mean": _json_safe(s.mean()),
                "median": _json_safe(s.median()),
                "zero_count": int((s == 0).sum()),
                "out_of_0_20": int(((s < 0) | (s > 20)).sum()),
                "pass_ge_10_count": int((s >= 10).sum()),
                "fail_lt_10_count": int((s < 10).sum()),
            }
        out["corr_G1_G3"] = _json_safe(df["G1"].corr(df["G3"]))
        out["corr_G2_G3"] = _json_safe(df["G2"].corr(df["G3"]))
        out["corr_G1_G2"] = _json_safe(df["G1"].corr(df["G2"]))
        out["G3_zero_with_G2_gt_0"] = int(((df["G3"] == 0) & (df["G2"] > 0)).sum())
        out["absences_range"] = {
            "min": _json_safe(df["absences"].min()),
            "max": _json_safe(df["absences"].max()),
            "median": _json_safe(df["absences"].median()),
            "zero_count": int((df["absences"] == 0).sum()),
            "gt_30_count": int((df["absences"] > 30).sum()),
        }
        return out

    # Read-only duplicate student overlap matching logic from student-merge.R (NOT merging!)
    join_cols = [
        "school", "sex", "age", "address", "famsize", "Pstatus",
        "Medu", "Fedu", "Mjob", "Fjob", "reason", "nursery", "internet",
    ]
    overlap_df = mat[join_cols].merge(por[join_cols], on=join_cols, how="inner")
    return {
        "has_explicit_student_id": False,
        "mat_columns": list(mat.columns),
        "por_columns": list(por.columns),
        "columns_identical": list(mat.columns) == list(por.columns),
        "mat_stats": grade_stats(mat),
        "por_stats": grade_stats(por),
        "cross_file_demographic_overlap_read_only": {
            "matching_keys": join_cols,
            "matched_rows_mirroring_student_merge_R": int(len(overlap_df)),
            "note": "Exact replication of UCI student-merge.R check (read-only; datasets are NOT merged).",
        },
    }


def main() -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    if not RAW_DIR.exists():
        raise FileNotFoundError(f"Raw data directory not found: {RAW_DIR}")

    # 1. File discovery (recursive)
    discovered_files: list[dict[str, Any]] = []
    files_by_group: dict[str, list[Path]] = {}
    for p in sorted(RAW_DIR.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(RAW_DIR)
        group = rel.parts[0] if len(rel.parts) > 1 else "(root)"
        files_by_group.setdefault(group, []).append(p)
        sz = p.stat().st_size
        discovered_files.append(
            {
                "dataset_group": group,
                "filename": p.name,
                "relative_path": str(p.relative_to(PROJECT_ROOT)).replace("\\", "/"),
                "extension": p.suffix.lower() or "(none)",
                "format": _classify_format(p),
                "size_bytes": sz,
                "size_human": human_size(sz),
                "is_expected_tabular": p.name in EXPECTED_FILES.get(group, []),
            }
        )

    missing_expected: dict[str, list[str]] = {}
    unexpected_files: dict[str, list[str]] = {}
    for group, exp_list in EXPECTED_FILES.items():
        actual_names = {p.name for p in files_by_group.get(group, [])}
        missing = [f for f in exp_list if f not in actual_names]
        if missing:
            missing_expected[group] = missing
        if exp_list:
            extras = sorted(actual_names - set(exp_list))
            if extras:
                unexpected_files[group] = extras

    # 2. Inspect every CSV tabular file
    datasets_by_group: dict[str, dict[str, dict[str, Any]]] = {}
    all_quality_rows: list[dict[str, Any]] = []

    for group, paths in sorted(files_by_group.items()):
        datasets_by_group.setdefault(group, {})
        for p in paths:
            if p.suffix.lower() != ".csv":
                continue
            sz = p.stat().st_size
            print(f"Auditing {group}/{p.name} ({human_size(sz)})...")
            if sz >= LARGE_FILE_THRESHOLD_BYTES:
                info = audit_large_csv_chunked(p, group)
            else:
                info = audit_standard_csv(p, group)
            datasets_by_group[group][p.name] = info
            all_quality_rows.extend(info.pop("_quality_rows", []))

    # 3. Dataset-specific relational & domain checks
    oulad_diag = {}
    if "oulad" in datasets_by_group and all(f in datasets_by_group["oulad"] for f in EXPECTED_FILES["oulad"]):
        print("Running OULAD cross-table relational & leakage diagnostics...")
        oulad_diag = inspect_oulad_relationships(datasets_by_group["oulad"])

    uci_diag = {}
    if "uci_student" in datasets_by_group and all(
        f in datasets_by_group["uci_student"] for f in EXPECTED_FILES["uci_student"]
    ):
        print("Running UCI Student Performance diagnostics...")
        uci_diag = inspect_uci_specific(datasets_by_group["uci_student"])

    assist_diag = {}
    target_assist_cols = [
        "user_id", "problem_id", "skill_id", "skill_name", "correct",
        "attempt_count", "hint_count", "first_action", "opportunity", "sequence_id",
    ]
    if "assistments" in datasets_by_group:
        for fname, info in datasets_by_group["assistments"].items():
            cols = info["column_names"]
            assist_diag[fname] = {
                "column_presence_check": {c: (c in cols) for c in target_assist_cols},
                "extra_columns": [c for c in cols if c not in target_assist_cols],
                "specific_metrics": info.get("dataset_specific", {}),
            }

    # Strip internal DataFrame / set objects before JSON serialization
    serializable_datasets: dict[str, dict[str, Any]] = {}
    for group, fdict in datasets_by_group.items():
        serializable_datasets[group] = {}
        for fname, info in fdict.items():
            clean = {k: v for k, v in info.items() if not k.startswith("_")}
            if "dataset_specific" in clean:
                clean["dataset_specific"] = {
                    k: v for k, v in clean["dataset_specific"].items() if not k.startswith("_")
                }
            serializable_datasets[group][fname] = clean

    summary_payload = {
        "audit_generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "raw_directory_scanned": str(RAW_DIR.relative_to(PROJECT_ROOT)).replace("\\", "/"),
        "expected_directory_note": (
            "Prompt referenced data/raw/, whereas datasets are located at backend/data/raw/. "
            "Neither data/processed/ nor data/external/ exists yet."
        ),
        "directory_check": {
            "backend_data_processed_exists": (PROJECT_ROOT / "backend" / "data" / "processed").exists(),
            "backend_data_external_exists": (PROJECT_ROOT / "backend" / "data" / "external").exists(),
            "root_data_exists": (PROJECT_ROOT / "data").exists(),
        },
        "file_discovery": discovered_files,
        "missing_expected_files": missing_expected,
        "auxiliary_or_unexpected_files": unexpected_files,
        "datasets": serializable_datasets,
        "dataset_specific_diagnostics": {
            "oulad": oulad_diag,
            "uci_student": uci_diag,
            "assistments": assist_diag,
        },
    }

    # Write JSON report
    json_path = REPORT_DIR / "dataset_summary.json"
    with json_path.open("w", encoding="utf-8") as f:
        json.dump(summary_payload, f, indent=2, default=_json_safe)

    # Write CSV data-quality report
    csv_path = REPORT_DIR / "data_quality_report.csv"
    fieldnames = [
        "dataset_group", "filename", "read_mode", "total_rows", "duplicate_rows",
        "column_name", "dtype", "missing_count", "missing_pct",
        "raw_empty_or_qmark_count", "unique_values", "min_value", "max_value",
        "mean_value", "negative_count", "zero_count", "iqr_outlier_count", "notes",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in all_quality_rows:
            writer.writerow(row)

    print(f"\nAudit complete!")
    print(f"  JSON: {json_path}")
    print(f"  CSV:  {csv_path}")
    print(f"  Files discovered: {len(discovered_files)}")
    print(f"  Missing expected: {missing_expected or 'None'}")
    print(f"  Auxiliary/unexpected: {unexpected_files or 'None'}")


if __name__ == "__main__":
    main()

