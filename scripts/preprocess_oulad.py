"""CLI entrypoint for the reproducible OULAD preprocessing pipeline.

Usage:
    python scripts/preprocess_oulad.py
    python scripts/preprocess_oulad.py --cutoffs 28 60 90 120 --duplicate-policy preserve --seed 42
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from src.data.oulad.config import (  # noqa: E402
    DEFAULT_OUTPUT_DIR,
    DEFAULT_RAW_DIR,
    DEFAULT_REPORT_PATH,
    OuladPipelineConfig,
)
from src.data.oulad.pipeline import run_oulad_pipeline  # noqa: E402


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )

    parser = argparse.ArgumentParser(description="Run reproducible, leakage-safe OULAD preprocessing pipeline.")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR, help="Path to read-only OULAD raw CSVs.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="Directory for processed outputs.")
    parser.add_argument("--report-path", type=Path, default=DEFAULT_REPORT_PATH, help="Markdown report output path.")
    parser.add_argument(
        "--cutoffs",
        type=int,
        nargs="+",
        default=[28, 60, 90, 120],
        help="Course-day cutoff values (e.g., 28 60 90 120).",
    )
    parser.add_argument(
        "--duplicate-policy",
        choices=["preserve", "drop_exact"],
        default="preserve",
        help="Policy for exact duplicate studentVle rows (default: preserve).",
    )
    parser.add_argument(
        "--exclude-banked",
        action="store_true",
        help="Exclude transferred is_banked==1 assessment rows.",
    )
    parser.add_argument("--chunk-size", type=int, default=250_000, help="Chunk size for streaming studentVle.csv.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for student-group splits.")
    args = parser.parse_args()

    cfg = OuladPipelineConfig(
        raw_dir=args.raw_dir,
        output_dir=args.output_dir,
        report_path=args.report_path,
        cutoff_days=tuple(args.cutoffs),
        chunk_size=args.chunk_size,
        duplicate_policy=args.duplicate_policy,
        include_banked_assessments=not args.exclude_banked,
        random_seed=args.seed,
    )
    summary = run_oulad_pipeline(cfg)
    logging.getLogger(__name__).info(
        "Done. Enrollments=%d, Predictors=%d, Cutoffs=%s, LeakagePassed=%s",
        summary["enrollment_rows"],
        len(summary["predictor_feature_columns"]),
        list(summary["cutoffs"].keys()),
        summary["leakage_checks_passed"],
    )


if __name__ == "__main__":
    main()

