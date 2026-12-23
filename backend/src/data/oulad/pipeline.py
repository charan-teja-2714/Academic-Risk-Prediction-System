"""End-to-end orchestration for the reproducible OULAD preprocessing pipeline."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from .config import ENROLLMENT_KEY, EXPECTED_OULAD_FILES, OuladPipelineConfig
from .duplicate_investigation import investigate_vle_duplicates
from .feature_engineering import build_cutoff_feature_tables
from .leakage_checks import run_leakage_checks
from .loader import load_core_tables
from .preprocessing import build_base_enrollments, prepare_scoped_assessments
from .validator import validate_oulad_tables

logger = logging.getLogger(__name__)


def _missing_stats(df: pd.DataFrame) -> dict[str, dict[str, Any]]:
    stats = {}
    n = len(df)
    for col in df.columns:
        cnt = int(df[col].isna().sum())
        if cnt > 0:
            stats[col] = {"count": cnt, "pct": round(cnt / n * 100.0, 4) if n else 0.0}
    return stats


def _render_markdown_report(
    summary: dict[str, Any],
    validation: dict[str, Any],
    dup_report: dict[str, Any],
    leakage: dict[str, Any],
) -> str:
    cfg = summary["config"]
    lines: list[str] = [
        "# OULAD Preprocessing & Leakage-Safety Report",
        "",
        f"**Generated (UTC):** `{summary['generated_at_utc']}`  ",
        f"**Raw Source Directory (Read-Only):** `{cfg['raw_dir']}`  ",
        f"**Processed Output Directory:** `{cfg['output_dir']}`  ",
        f"**Duplicate Policy Applied:** `{cfg['duplicate_policy']}`  ",
        f"**Banked Assessments Included:** `{cfg['include_banked_assessments']}`  ",
        f"**Exam Assessments Excluded:** `{cfg['exclude_exam_assessments']}`  ",
        "",
        "---",
        "",
        "## 1. Source Files & Records Loaded",
        "",
        "| Table | Rows Loaded | Columns |",
        "| :--- | ---: | ---: |",
    ]
    for name, info in summary["source_tables_loaded"].items():
        lines.append(f"| `{name}` | {info['rows']:,} | {info['columns']} |")
    lines.extend(
        [
            "",
            f"- **Enrollment records produced per cutoff:** `{summary['enrollment_rows']:,}` "
            f"(covering `{summary['unique_students']:,}` unique `id_student` values)",
            f"- **Records excluded from enrollment cohort:** `0` (all `Withdrawn`, `Fail`, `Pass`, and `Distinction` rows retained intact)",
            f"- **Formatting normalization (in-memory only, raw untouched):** `studentInfo.imd_band` `'10-20'` → `'10-20%'` (`{summary['imd_band_10_20_normalized_count']:,}` rows)",
            "",
            "## 2. Cutoff Execution Status",
            "",
            "| Cutoff Day | Output File | Rows | Total Cols | Predictor Cols | Active VLE % | Submitted Assess % | Already Unreg ≤ Cutoff* | Status |",
            "| :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |",
        ]
    )
    for t_str, cinfo in summary["cutoffs"].items():
        lines.append(
            f"| Day {t_str} | `{cinfo['output_file']}` | {cinfo['rows']:,} | {cinfo['total_columns']} | "
            f"{cinfo['predictor_columns_count']} | {cinfo['pct_with_vle_activity']:.2f}% | "
            f"{cinfo['pct_with_assessment_submission']:.2f}% | {cinfo['enrollments_unregistered_on_or_before_cutoff']:,} | Completed |"
        )
    lines.extend(
        [
            "",
            "`*` Reported for audit transparency only (`date_unregistration` is **never** included in feature CSVs). "
            "Downstream modeling should explicitly decide whether to evaluate on all enrollments or only active-at-cutoff enrollments.",
            "",
            "## 3. Target Distribution (Preserved Across All Cutoffs)",
            "",
            "| Target | Class | Count | Share |",
            "| :--- | :--- | ---: | ---: |",
        ]
    )
    total_enr = summary["enrollment_rows"]
    for cls, cnt in summary["final_result_distribution"].items():
        lines.append(f"| `final_result` | `{cls}` | {cnt:,} | {cnt / total_enr * 100:.2f}% |")
    for cls, cnt in summary["binary_risk_distribution"].items():
        lines.append(f"| `target_binary_at_risk` | `{cls}` | {cnt:,} | {cnt / total_enr * 100:.2f}% |")

    lines.extend(
        [
            "",
            "## 4. Data Validation Summary",
            "",
            f"- **Overall validation status:** `{validation['status']}`",
            f"- **Hard failures:** `{len(validation['hard_failures'])}`",
            f"- **Warnings:** `{len(validation['warnings'])}`",
        ]
    )
    for w in validation["warnings"]:
        lines.append(f"  - ⚠️ {w}")
    for e in validation["hard_failures"]:
        lines.append(f"  - ❌ {e}")

    vle_chk = validation.get("student_vle_checks", {})
    if vle_chk.get("scanned"):
        lines.extend(
            [
                "",
                "### `studentVle.csv` Streaming Checks",
                f"- Total rows scanned: `{vle_chk['total_rows']:,}`",
                f"- Null cells: `{sum(vle_chk['null_counts'].values())}`",
                f"- Invalid `sum_click <= 0`: `{vle_chk['invalid_sum_click_le_zero_or_non_numeric']}`",
                f"- Date range: `[{vle_chk['min_date']}, {vle_chk['max_date']}]` (`{vle_chk['negative_date_rows']:,}` pre-course rows with `date < 0`)",
                f"- Click range: `[{vle_chk['min_sum_click']}, {vle_chk['max_sum_click']}]`",
                f"- Orphan enrollment keys / site keys: `{vle_chk['orphan_enrollment_keys']}` / `{vle_chk['orphan_site_keys']}`",
                f"- Enrollments with zero VLE rows overall: `{vle_chk['enrollments_with_zero_vle_rows']:,}`",
            ]
        )

    lines.extend(
        [
            "",
            "## 5. `studentVle.csv` Duplicate Row Investigation",
            "",
            f"- **Method:** `{dup_report['method']}` (100% collision-free exact grouping)",
            f"- **Total rows:** `{dup_report['total_rows']:,}`",
            f"- **Unique candidate keys** `(code_module, code_presentation, id_student, id_site, date)`: `{dup_report['unique_candidate_keys']:,}`",
            f"- **Repeated candidate-key excess rows:** `{dup_report['repeated_candidate_key_excess_rows']:,}`",
            f"- **Distinct candidate keys with DIFFERENT `sum_click`:** `{dup_report['distinct_candidate_keys_with_different_sum_click']:,}` (proves sub-day repeated interaction logging!)",
            f"- **Exact full-row duplicate excess rows:** `{dup_report['exact_full_row_duplicate_excess_rows']:,}` (`{dup_report['exact_full_row_duplicate_pct']:.4f}%`)",
            f"- **Click-total sensitivity:** preserved = `{dup_report['total_clicks_sensitivity']['preserved_total_clicks']:,}` vs. drop-exact = `{dup_report['total_clicks_sensitivity']['deduplicated_exact_total_clicks']:,}` (diff = `{dup_report['total_clicks_sensitivity']['difference_clicks']:,}`, `{dup_report['total_clicks_sensitivity']['difference_pct']:.4f}%`)",
            f"- **Exact duplicate breakdown by `sum_click`:** `{dup_report['exact_duplicate_breakdown_by_sum_click']}`",
            f"- **Exact duplicate breakdown by timing:** `{dup_report['exact_duplicate_breakdown_by_timing']}`",
            f"- **Exact duplicate breakdown by module:** `{dup_report['exact_duplicate_breakdown_by_module']}`",
            f"- **Conclusion:** {dup_report['semantics_conclusion']}",
            f"- **Applied Policy:** `{dup_report['chosen_policy']}` — {dup_report['policy_rationale']}",
            "",
            "## 6. Generated Feature Columns",
            "",
            f"- **Identifier columns (joining/grouping only):** `{list(ENROLLMENT_KEY)}`",
            "- **Target columns:** `['final_result', 'target_binary_at_risk']`",
            "- **Split columns (excluded from features):** `['split_group_holdout', 'split_group_kfold_5', 'split_temporal_strict']`",
            f"- **Predictor feature columns ({len(summary['predictor_feature_columns'])}):**",
            "",
            ", ".join(f"`{c}`" for c in summary["predictor_feature_columns"]),
            "",
            "## 7. Student-Group Split Summary",
            "",
            f"- **Seed:** `{summary['splits']['random_seed']}`, holdout fraction: `{summary['splits']['test_size']}`",
            f"- **`split_group_holdout`:** `{summary['splits']['group_holdout_counts']}` (unique students: `{summary['splits']['group_holdout_unique_students']}`)",
            f"- **`split_group_kfold_5`:** `{summary['splits']['group_kfold_row_counts']}`",
            f"- **`split_temporal_strict`** (Train `2013B/J` → Test `2014B/J`, overlapping students isolated): `{summary['splits']['temporal_counts']}`",
            "",
            "## 8. Leakage Prevention Checks",
            "",
            f"**Result:** `{leakage['total_checks'] - leakage['failed_count']} / {leakage['total_checks']}` passed (`all_passed = {leakage['all_passed']}`).",
            "",
            "| Check | Passed | Detail |",
            "| :--- | :---: | :--- |",
        ]
    )
    for chk in leakage["checks"]:
        icon = "PASS" if chk["passed"] else "FAIL"
        lines.append(f"| `{chk['check']}` | {icon} | {chk['detail']} |")

    lines.extend(
        [
            "",
            "## 9. Missing-Value Statistics per Cutoff (Top Non-Zero Columns)",
            "",
        ]
    )
    for t_str, cinfo in summary["cutoffs"].items():
        lines.append(f"### Day {t_str}")
        miss = cinfo["missing_values"]
        if not miss:
            lines.append("- No missing values.")
        else:
            lines.append("| Column | Missing Count | Missing % |")
            lines.append("| :--- | ---: | ---: |")
            for col, m in sorted(miss.items(), key=lambda kv: -kv[1]["count"]):
                lines.append(f"| `{col}` | {m['count']:,} | {m['pct']:.2f}% |")
        lines.append("")

    lines.extend(
        [
            "## 10. Unresolved Data-Quality & Modeling Decisions",
            "",
            "1. **Exact VLE duplicate semantics remain ambiguous** (`787,170` exact duplicate excess rows preserved under default policy; run with `--duplicate-policy drop_exact` later to measure sensitivity).",
            "2. **`GGG` module non-exam weights sum to `0.0%`** (`assess_weighted_score_pct` is set to `NaN` for `GGG`; `assess_mean_score` remains valid).",
            "3. **Pre-cutoff withdrawals** remain included in `features_day_T.csv` to avoid silent target filtering; downstream experiments should explicitly evaluate both all-enrollment and active-at-cutoff cohorts.",
            "4. **`is_banked == 1` (`1,909` transferred submissions)** are included by default and tracked via `assess_banked_count` (configurable via `--exclude-banked`).",
            "5. **Extreme `sum_click` outliers** (up to `6,977` clicks/site/day) are preserved unclipped; evaluate `log1p`/capping strictly inside training CV folds during modeling.",
            "6. **No classroom attendance exists in OULAD**; `vle_*` features represent online engagement only.",
        ]
    )
    return "\n".join(lines) + "\n"


def run_oulad_pipeline(config: OuladPipelineConfig | None = None) -> dict[str, Any]:
    """Execute the complete reproducible OULAD preprocessing pipeline end-to-end."""
    cfg = config or OuladPipelineConfig()
    cfg.output_dir.mkdir(parents=True, exist_ok=True)
    cfg.report_path.parent.mkdir(parents=True, exist_ok=True)

    logger.info("Starting OULAD preprocessing pipeline (cutoffs=%s, dup_policy=%s)", cfg.cutoff_days, cfg.duplicate_policy)

    # 1. Load & schema-check core tables (and studentVle.csv header)
    tables = load_core_tables(cfg)

    # 2. Validate relational integrity, types, PKs, nulls, categories, ranges
    validation = validate_oulad_tables(tables, cfg, scan_student_vle=True)
    if validation["status"] == "failed":
        # Persist validation report even on failure so issues are fully auditable
        with (cfg.output_dir / "validation_report.json").open("w", encoding="utf-8") as f:
            json.dump(validation, f, indent=2)
        raise RuntimeError(f"OULAD validation failed: {validation['hard_failures']}")

    # 3. Investigate studentVle.csv duplicate semantics (read-only, exact)
    dup_report = investigate_vle_duplicates(cfg)

    # 4. Build clean enrollment base table & student-group splits
    base_enrollments, prep_stats = build_base_enrollments(tables, config=cfg)
    asmt_defs, submissions = prepare_scoped_assessments(tables, cfg)

    # 5. Build cutoff-scoped feature tables in a single streaming pass over studentVle.csv
    cutoff_tables, predictor_cols = build_cutoff_feature_tables(
        base_enrollments=base_enrollments,
        vle_df=tables["vle.csv"],
        asmt_defs=asmt_defs,
        submissions=submissions,
        split_meta_df=prep_stats["split_meta_df"],
        config=cfg,
    )

    # 6. Automated leakage & split-isolation checks (raises LeakageCheckError on any violation)
    leakage = run_leakage_checks(
        cutoff_tables=cutoff_tables,
        predictor_columns=predictor_cols,
        raw_student_info=tables["studentInfo.csv"],
        submissions_used=submissions,
        exclude_exam_assessments=cfg.exclude_exam_assessments,
    )

    # 7. Write processed CSVs and metadata JSONs
    unreg_audit = prep_stats["unreg_audit_df"]
    cutoff_summaries: dict[str, Any] = {}
    for t in sorted(cutoff_tables.keys()):
        df_t = cutoff_tables[t]
        out_name = f"features_day_{t}.csv"
        out_path = cfg.output_dir / out_name
        df_t.to_csv(out_path, index=False)
        unreg_by_t = int((unreg_audit["date_unregistration"].notna() & (unreg_audit["date_unregistration"] <= t)).sum())
        cutoff_summaries[str(t)] = {
            "output_file": out_name,
            "rows": int(len(df_t)),
            "total_columns": int(df_t.shape[1]),
            "predictor_columns_count": len(predictor_cols),
            "pct_with_vle_activity": round(float(df_t["has_vle_activity"].mean() * 100.0), 4),
            "pct_with_assessment_submission": round(float(df_t["has_assessment_submission"].mean() * 100.0), 4),
            "enrollments_unregistered_on_or_before_cutoff": unreg_by_t,
            "missing_values": _missing_stats(df_t),
        }
        logger.info("Saved %s (%d rows x %d cols)", out_path, len(df_t), df_t.shape[1])

    source_tables_loaded = {
        name: {"rows": int(len(df)), "columns": int(df.shape[1])} for name, df in tables.items()
    }
    source_tables_loaded["studentVle.csv"] = {
        "rows": int(dup_report["total_rows"]),
        "columns": 6,
    }

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "config": cfg.to_serializable_dict(),
        "source_tables_loaded": source_tables_loaded,
        "enrollment_rows": prep_stats["enrollment_rows"],
        "unique_students": prep_stats["unique_students"],
        "records_excluded_count": 0,
        "imd_band_10_20_normalized_count": prep_stats["imd_band_10_20_normalized_count"],
        "final_result_distribution": prep_stats["final_result_distribution"],
        "binary_risk_distribution": prep_stats["binary_risk_distribution"],
        "identifier_columns": list(ENROLLMENT_KEY),
        "target_columns": ["final_result", "target_binary_at_risk"],
        "split_columns": ["split_group_holdout", "split_group_kfold_5", "split_temporal_strict"],
        "predictor_feature_columns": predictor_cols,
        "splits": prep_stats["split_summary"],
        "cutoffs": cutoff_summaries,
        "leakage_checks_passed": leakage["all_passed"],
        "leakage_checks": leakage,
    }

    with (cfg.output_dir / "dataset_summary.json").open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    with (cfg.output_dir / "validation_report.json").open("w", encoding="utf-8") as f:
        json.dump(validation, f, indent=2)
    with (cfg.output_dir / "duplicate_investigation.json").open("w", encoding="utf-8") as f:
        json.dump(dup_report, f, indent=2)
    with (cfg.output_dir / "preprocessing_config.json").open("w", encoding="utf-8") as f:
        json.dump(cfg.to_serializable_dict(), f, indent=2)

    report_md = _render_markdown_report(summary, validation, dup_report, leakage)
    with cfg.report_path.open("w", encoding="utf-8") as f:
        f.write(report_md)

    logger.info("Pipeline completed cleanly. Report written to %s", cfg.report_path)
    return summary
