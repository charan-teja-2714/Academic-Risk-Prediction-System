"""Comprehensive, non-destructive validation for OULAD relational tables."""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd

from .config import (
    ENROLLMENT_KEY,
    REQUIRED_COLUMNS,
    VALID_AGE_BANDS,
    VALID_ASSESSMENT_TYPES,
    VALID_DISABILITY,
    VALID_FINAL_RESULTS,
    VALID_GENDERS,
    VALID_IMD_BANDS,
    OuladPipelineConfig,
)
from .loader import iter_student_vle_chunks

logger = logging.getLogger(__name__)


def _check_primary_key(df: pd.DataFrame, key_cols: tuple[str, ...], table_name: str) -> dict[str, Any]:
    dup_count = int(df.duplicated(subset=list(key_cols)).sum())
    return {
        "table": table_name,
        "key_columns": list(key_cols),
        "total_rows": int(len(df)),
        "duplicate_key_rows": dup_count,
        "passed": dup_count == 0,
    }


def _check_categorical(
    series: pd.Series, valid_values: frozenset[str], field: str
) -> dict[str, Any]:
    non_null = series.dropna().astype(str).str.strip()
    invalid_vc = non_null[~non_null.isin(valid_values)].value_counts()
    return {
        "field": field,
        "invalid_count": int(invalid_vc.sum()),
        "invalid_values": {str(k): int(v) for k, v in invalid_vc.to_dict().items()},
        "passed": int(invalid_vc.sum()) == 0,
    }


def _check_numeric_range(
    series: pd.Series,
    field: str,
    min_val: float | None = None,
    max_val: float | None = None,
) -> dict[str, Any]:
    coerced = pd.to_numeric(series, errors="coerce")
    non_null_raw = series.notna()
    unparseable = int((non_null_raw & coerced.isna()).sum())
    valid = coerced.dropna()
    below = int((valid < min_val).sum()) if min_val is not None else 0
    above = int((valid > max_val).sum()) if max_val is not None else 0
    return {
        "field": field,
        "unparseable_count": unparseable,
        "below_min_count": below,
        "above_max_count": above,
        "min_observed": float(valid.min()) if len(valid) else None,
        "max_observed": float(valid.max()) if len(valid) else None,
        "passed": (unparseable == 0 and below == 0 and above == 0),
    }


def validate_oulad_tables(
    tables: dict[str, pd.DataFrame],
    config: OuladPipelineConfig,
    scan_student_vle: bool = True,
) -> dict[str, Any]:
    """Validate schemas, types, nulls, PKs, FK integrity, categories, and ranges.

    Distinguishes expected missing values (e.g., date_unregistration for active/passing
    students, Exam dates, VLE week metadata) from notable/problematic nulls.
    """
    courses = tables["courses.csv"]
    assessments = tables["assessments.csv"]
    vle = tables["vle.csv"]
    student_info = tables["studentInfo.csv"]
    student_reg = tables["studentRegistration.csv"]
    student_asmt = tables["studentAssessment.csv"]

    # 1. Schema presence checks
    schema_checks = {
        name: {
            "required_columns": list(REQUIRED_COLUMNS[name]),
            "missing_columns": [c for c in REQUIRED_COLUMNS[name] if c not in df.columns],
            "passed": all(c in df.columns for c in REQUIRED_COLUMNS[name]),
        }
        for name, df in tables.items()
    }

    # 2. Primary key checks
    pk_checks = [
        _check_primary_key(courses, ("code_module", "code_presentation"), "courses.csv"),
        _check_primary_key(assessments, ("id_assessment",), "assessments.csv"),
        _check_primary_key(vle, ("id_site",), "vle.csv"),
        _check_primary_key(student_info, ENROLLMENT_KEY, "studentInfo.csv"),
        _check_primary_key(student_reg, ENROLLMENT_KEY, "studentRegistration.csv"),
        _check_primary_key(student_asmt, ("id_student", "id_assessment"), "studentAssessment.csv"),
    ]

    # 3. Expected vs notable missing value classification
    missing_summary: dict[str, dict[str, Any]] = {}
    for name, df in tables.items():
        cols_missing = {}
        for col in df.columns:
            cnt = int(df[col].isna().sum())
            if cnt == 0:
                continue
            classification = "problematic_or_review"
            reason = "Unexpected missing value; verify handling."
            if name == "studentRegistration.csv" and col == "date_unregistration":
                classification = "expected_structural"
                reason = "Null for students who did not withdraw."
            elif name == "vle.csv" and col in {"week_from", "week_to"}:
                classification = "known_metadata_gap"
                reason = "Documented 82.4% missing in OULAD; not used for cutoff filtering."
            elif name == "assessments.csv" and col == "date":
                classification = "known_exam_gap"
                reason = "Final Exam rows in OULAD omit fixed due dates."
            elif name == "studentAssessment.csv" and col == "score":
                classification = "notable_missing"
                reason = "Submission exists without recorded score; excluded from score averages, retained in submission counts."
            elif name == "studentInfo.csv" and col == "imd_band":
                classification = "notable_missing"
                reason = "Missing demographic deprivation band ('?'); preserved as NaN."
            elif name == "studentRegistration.csv" and col == "date_registration":
                classification = "notable_missing"
                reason = "Missing enrollment registration date ('?'); preserved as NaN."
            cols_missing[col] = {
                "count": cnt,
                "pct": round(cnt / len(df) * 100.0, 4) if len(df) else 0.0,
                "classification": classification,
                "reason": reason,
            }
        missing_summary[name] = cols_missing

    # 4. Categorical validity (checked on raw values prior to normalization!)
    categorical_checks = [
        _check_categorical(student_info["gender"], VALID_GENDERS, "studentInfo.gender"),
        _check_categorical(student_info["disability"], VALID_DISABILITY, "studentInfo.disability"),
        _check_categorical(student_info["age_band"], VALID_AGE_BANDS, "studentInfo.age_band"),
        _check_categorical(student_info["final_result"], VALID_FINAL_RESULTS, "studentInfo.final_result"),
        _check_categorical(student_info["imd_band"], VALID_IMD_BANDS, "studentInfo.imd_band"),
        _check_categorical(assessments["assessment_type"], VALID_ASSESSMENT_TYPES, "assessments.assessment_type"),
    ]

    # 5. Numeric & date validity
    numeric_checks = [
        _check_numeric_range(courses["module_presentation_length"], "courses.module_presentation_length", min_val=1),
        _check_numeric_range(student_info["num_of_prev_attempts"], "studentInfo.num_of_prev_attempts", min_val=0),
        _check_numeric_range(student_info["studied_credits"], "studentInfo.studied_credits", min_val=1),
        _check_numeric_range(student_asmt["score"], "studentAssessment.score", min_val=0, max_val=100),
        _check_numeric_range(student_asmt["is_banked"], "studentAssessment.is_banked", min_val=0, max_val=1),
        _check_numeric_range(student_asmt["date_submitted"], "studentAssessment.date_submitted"),
        _check_numeric_range(assessments["weight"], "assessments.weight", min_val=0, max_val=100),
        _check_numeric_range(student_reg["date_registration"], "studentRegistration.date_registration"),
        _check_numeric_range(student_reg["date_unregistration"], "studentRegistration.date_unregistration"),
    ]

    bad_reg_order = int((student_reg["date_unregistration"] < student_reg["date_registration"]).sum())
    bad_vle_weeks = int((vle["week_from"] > vle["week_to"]).sum())

    # 6. Referential integrity across core tables
    course_keys = set(zip(courses["code_module"].astype(str), courses["code_presentation"].astype(str)))
    si_keys = set(zip(student_info["code_module"].astype(str), student_info["code_presentation"].astype(str), student_info["id_student"].astype(str)))
    sr_keys = set(zip(student_reg["code_module"].astype(str), student_reg["code_presentation"].astype(str), student_reg["id_student"].astype(str)))
    asmt_ids = set(assessments["id_assessment"].astype(str))
    vle_keys = set(zip(vle["code_module"].astype(str), vle["code_presentation"].astype(str), vle["id_site"].astype(str)))

    asmt_courses_missing = sum(
        1
        for k in zip(assessments["code_module"].astype(str), assessments["code_presentation"].astype(str))
        if k not in course_keys
    )
    si_courses_missing = sum(
        1
        for k in zip(student_info["code_module"].astype(str), student_info["code_presentation"].astype(str))
        if k not in course_keys
    )
    sa_orphan_assessment = int((~student_asmt["id_assessment"].astype(str).isin(asmt_ids)).sum())

    # Verify assessment -> enrollment match via id_assessment (never bare id_student!)
    sa_with_mod = student_asmt[["id_student", "id_assessment"]].merge(
        assessments[["id_assessment", "code_module", "code_presentation"]],
        on="id_assessment",
        how="left",
    )
    sa_enrollment_keys = set(
        zip(
            sa_with_mod["code_module"].astype(str),
            sa_with_mod["code_presentation"].astype(str),
            sa_with_mod["id_student"].astype(str),
        )
    )
    sa_orphan_enrollments = len(sa_enrollment_keys - si_keys)

    # Check non-exam assessment weight anomalies (e.g., GGG == 0.0%)
    non_exam_weights = (
        assessments[assessments["assessment_type"] != "Exam"]
        .groupby(["code_module", "code_presentation"])["weight"]
        .sum()
    )
    non_exam_weight_not_100 = {
        f"{m}_{p}": float(w) for (m, p), w in non_exam_weights.items() if abs(float(w) - 100.0) > 1e-6
    }

    # 7. Streaming validation of studentVle.csv
    vle_stream_stats: dict[str, Any] = {"scanned": False}
    if scan_student_vle:
        vle_rows = 0
        vle_nulls: dict[str, int] = {}
        vle_bad_click = 0
        vle_neg_date = 0
        vle_orphan_enr = 0
        vle_orphan_site = 0
        vle_seen_enr: set[tuple[str, str, str]] = set()
        vle_seen_site: set[tuple[str, str, str]] = set()
        vle_min_date: int | None = None
        vle_max_date: int | None = None
        vle_min_click: int | None = None
        vle_max_click: int | None = None

        for chunk in iter_student_vle_chunks(config):
            vle_rows += len(chunk)
            for col in REQUIRED_COLUMNS["studentVle.csv"]:
                vle_nulls[col] = vle_nulls.get(col, 0) + int(chunk[col].isna().sum())

            dates = pd.to_numeric(chunk["date"], errors="coerce")
            clicks = pd.to_numeric(chunk["sum_click"], errors="coerce")
            vle_neg_date += int((dates < 0).sum())
            vle_bad_click += int((clicks <= 0).sum() + (chunk["sum_click"].notna() & clicks.isna()).sum())

            valid_dates = dates.dropna()
            if len(valid_dates):
                cmin, cmax = int(valid_dates.min()), int(valid_dates.max())
                vle_min_date = cmin if vle_min_date is None else min(vle_min_date, cmin)
                vle_max_date = cmax if vle_max_date is None else max(vle_max_date, cmax)

            valid_clicks = clicks.dropna()
            if len(valid_clicks):
                kmin, kmax = int(valid_clicks.min()), int(valid_clicks.max())
                vle_min_click = kmin if vle_min_click is None else min(vle_min_click, kmin)
                vle_max_click = kmax if vle_max_click is None else max(vle_max_click, kmax)

            mods = chunk["code_module"].astype(str)
            press = chunk["code_presentation"].astype(str)
            stus = chunk["id_student"].astype(str)
            sites = chunk["id_site"].astype(str)
            vle_seen_enr.update(zip(mods, press, stus))
            vle_seen_site.update(zip(mods, press, sites))

        vle_orphan_enr = len(vle_seen_enr - si_keys)
        vle_orphan_site = len(vle_seen_site - vle_keys)
        vle_stream_stats = {
            "scanned": True,
            "total_rows": vle_rows,
            "null_counts": vle_nulls,
            "negative_date_rows": vle_neg_date,
            "invalid_sum_click_le_zero_or_non_numeric": vle_bad_click,
            "min_date": vle_min_date,
            "max_date": vle_max_date,
            "min_sum_click": vle_min_click,
            "max_sum_click": vle_max_click,
            "orphan_enrollment_keys": vle_orphan_enr,
            "orphan_site_keys": vle_orphan_site,
            "enrollments_with_zero_vle_rows": len(si_keys - vle_seen_enr),
            "passed": (
                sum(vle_nulls.values()) == 0
                and vle_bad_click == 0
                and vle_orphan_enr == 0
                and vle_orphan_site == 0
            ),
        }

    # Aggregate status: hard failures vs documented warnings
    hard_failures: list[str] = []
    warnings: list[str] = []

    for tbl, sc in schema_checks.items():
        if not sc["passed"]:
            hard_failures.append(f"Schema failure in {tbl}: missing {sc['missing_columns']}")
    for pk in pk_checks:
        if not pk["passed"]:
            hard_failures.append(f"Duplicate primary keys in {pk['table']}: {pk['duplicate_key_rows']}")
    for nc in numeric_checks:
        if not nc["passed"]:
            hard_failures.append(f"Numeric range/type failure in {nc['field']}")
    if bad_reg_order > 0:
        hard_failures.append(f"{bad_reg_order} rows have date_unregistration < date_registration")
    if bad_vle_weeks > 0:
        hard_failures.append(f"{bad_vle_weeks} rows in vle.csv have week_from > week_to")
    if asmt_courses_missing or si_courses_missing or sa_orphan_assessment or sa_orphan_enrollments:
        hard_failures.append("Referential integrity violation across core tables")
    if len(si_keys - sr_keys) or len(sr_keys - si_keys):
        hard_failures.append("studentInfo and studentRegistration enrollment keys do not match 1:1")
    if scan_student_vle and not vle_stream_stats["passed"]:
        hard_failures.append("studentVle.csv validation failed (nulls, invalid clicks, or orphan keys)")

    for cc in categorical_checks:
        if not cc["passed"]:
            if cc["field"] == "studentInfo.imd_band" and set(cc["invalid_values"].keys()) == {"10-20"}:
                warnings.append(
                    f"imd_band formatting inconsistency: '10-20' missing '%' suffix ({cc['invalid_count']} rows); normalized to '10-20%' during preprocessing."
                )
            else:
                hard_failures.append(f"Invalid categorical values in {cc['field']}: {cc['invalid_values']}")
    if non_exam_weight_not_100:
        warnings.append(
            f"Non-exam assessment weights do not sum to 100% for presentations: {non_exam_weight_not_100}"
        )
    if scan_student_vle and vle_stream_stats.get("negative_date_rows", 0) > 0:
        warnings.append(
            f"studentVle.csv contains {vle_stream_stats['negative_date_rows']} pre-course rows (date < 0, min={vle_stream_stats['min_date']}); retained as valid pre-course engagement."
        )

    status = "failed" if hard_failures else ("passed_with_warnings" if warnings else "passed")
    logger.info("Validation finished with status=%s (%d errors, %d warnings)", status, len(hard_failures), len(warnings))

    return {
        "status": status,
        "hard_failures": hard_failures,
        "warnings": warnings,
        "schema_checks": schema_checks,
        "primary_key_checks": pk_checks,
        "missing_value_summary": missing_summary,
        "categorical_checks": categorical_checks,
        "numeric_checks": numeric_checks,
        "date_logic_checks": {
            "date_unregistration_lt_date_registration": bad_reg_order,
            "vle_week_from_gt_week_to": bad_vle_weeks,
        },
        "referential_integrity": {
            "studentInfo_minus_studentRegistration": len(si_keys - sr_keys),
            "studentRegistration_minus_studentInfo": len(sr_keys - si_keys),
            "assessments_orphan_courses": asmt_courses_missing,
            "studentInfo_orphan_courses": si_courses_missing,
            "studentAssessment_orphan_assessments": sa_orphan_assessment,
            "studentAssessment_orphan_enrollments_via_id_assessment": sa_orphan_enrollments,
        },
        "assessment_weight_anomalies_non_exam": non_exam_weight_not_100,
        "student_vle_checks": vle_stream_stats,
    }

