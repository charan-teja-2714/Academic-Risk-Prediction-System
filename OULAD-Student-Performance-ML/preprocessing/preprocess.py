"""Preprocessing pipeline runner: reads raw OULAD CSVs and saves cutoff feature tables."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from config import OuladPipelineConfig
from utils import save_json, set_global_seed
from .data_cleaning import build_base_enrollments, prepare_scoped_assessments, select_verified_features
from .data_loader import load_core_tables
from .feature_engineering import build_cutoff_feature_tables

logger = logging.getLogger(__name__)


def run_preprocessing(config: OuladPipelineConfig | None = None) -> dict[str, Any]:
    """Execute full chunked OULAD preprocessing and write processed CSVs + metadata JSONs."""
    cfg = config or OuladPipelineConfig()
    set_global_seed(cfg.random_seed)
    cfg.output_dir.mkdir(parents=True, exist_ok=True)

    logger.info("Starting OULAD preprocessing from %s -> %s", cfg.raw_dir, cfg.output_dir)
    tables = load_core_tables(cfg)
    base_enrollments, prep_stats = build_base_enrollments(tables, config=cfg)
    asmt_defs, submissions = prepare_scoped_assessments(tables, config=cfg)

    feature_tables, predictor_cols = build_cutoff_feature_tables(
        base_enrollments=base_enrollments,
        vle_df=tables["vle.csv"],
        asmt_defs=asmt_defs,
        submissions=submissions,
        split_meta_df=prep_stats["split_meta_df"],
        config=cfg,
    )

    cutoff_outputs: dict[str, dict[str, Any]] = {}
    for cutoff_day, df in feature_tables.items():
        all_cols, num_cols, cat_cols = select_verified_features(df)
        out_path = cfg.output_dir / f"features_day_{cutoff_day}.csv"
        df.to_csv(out_path, index=False)
        logger.info("Saved %s (%d rows x %d cols)", out_path, len(df), df.shape[1])
        cutoff_outputs[f"day_{cutoff_day}"] = {
            "path": str(out_path),
            "rows": int(len(df)),
            "total_columns": int(df.shape[1]),
            "predictor_feature_count": len(all_cols),
            "numeric_feature_count": len(num_cols),
            "categorical_feature_count": len(cat_cols),
            "missing_value_columns": {
                col: int(cnt) for col, cnt in df[all_cols].isna().sum().items() if cnt > 0
            },
        }

    save_json(cfg.to_serializable_dict(), cfg.output_dir / "preprocessing_config.json")
    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "enrollment_rows": prep_stats["enrollment_rows"],
        "unique_students": prep_stats["unique_students"],
        "imd_band_10_20_normalized_count": prep_stats["imd_band_10_20_normalized_count"],
        "final_result_distribution": prep_stats["final_result_distribution"],
        "binary_risk_distribution": prep_stats["binary_risk_distribution"],
        "split_summary": prep_stats["split_summary"],
        "predictor_features": predictor_cols,
        "cutoffs": cutoff_outputs,
    }
    save_json(summary, cfg.output_dir / "dataset_summary.json")
    logger.info("Preprocessing complete. Summary saved to %s", cfg.output_dir / "dataset_summary.json")
    return summary

