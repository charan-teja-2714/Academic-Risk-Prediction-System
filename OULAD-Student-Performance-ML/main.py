"""Command-line entry point for the standalone OULAD ML research pipeline.

Examples:
    python main.py --step evaluate --cutoff 120
    python main.py --step preprocess
    python main.py --step train --task binary --cutoff 120
    python main.py --step all --cutoff 120
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config import (
    CUTOFF_DAYS,
    DEFAULT_COHORT,
    DEFAULT_CUTOFF_DAY,
    RANDOM_SEED,
    OuladPipelineConfig,
)
from evaluation import evaluate_binary_model, evaluate_multiclass_model
from models import train_binary_model, train_multiclass_model
from preprocessing import run_preprocessing
from utils import set_global_seed


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="OULAD Student Performance ML Pipeline (Preprocessing, Training & Evaluation)."
    )
    parser.add_argument(
        "--step",
        choices=("preprocess", "train", "evaluate", "all"),
        default="evaluate",
        help="Pipeline stage to execute. Training only runs when explicitly requested.",
    )
    parser.add_argument(
        "--task",
        choices=("binary", "multiclass", "both"),
        default="both",
        help="Target task for train/evaluate steps.",
    )
    parser.add_argument(
        "--cutoff",
        type=int,
        choices=CUTOFF_DAYS,
        default=DEFAULT_CUTOFF_DAY,
        help="Prediction cutoff day (28, 60, 90, or 120).",
    )
    parser.add_argument(
        "--cohort",
        choices=("active_at_cutoff", "all_enrollments"),
        default=DEFAULT_COHORT,
        help="Cohort eligibility rule for training and evaluation.",
    )
    parser.add_argument(
        "--no-cv",
        action="store_true",
        help="Skip 5-fold GroupKFold CV during --step train.",
    )
    parser.add_argument(
        "--overwrite-models",
        action="store_true",
        help="Allow --step train to overwrite copied baseline .joblib files.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    args = parse_args(argv)
    set_global_seed(RANDOM_SEED)
    logger = logging.getLogger(__name__)

    if args.step in {"preprocess", "all"}:
        logger.info("Running step: preprocess")
        run_preprocessing(OuladPipelineConfig())

    if args.step in {"train", "all"}:
        logger.info(
            "Running step: train (task=%s, cutoff=%d, cohort=%s)",
            args.task,
            args.cutoff,
            args.cohort,
        )
        if args.task in {"binary", "both"}:
            train_binary_model(
                cutoff_day=args.cutoff,
                cohort=args.cohort,
                run_cv=not args.no_cv,
                overwrite_existing=args.overwrite_models,
            )
        if args.task in {"multiclass", "both"}:
            train_multiclass_model(
                cutoff_day=args.cutoff,
                cohort=args.cohort,
                run_cv=not args.no_cv,
                overwrite_existing=args.overwrite_models,
            )

    if args.step in {"evaluate", "all"}:
        logger.info(
            "Running step: evaluate (task=%s, cutoff=%d, cohort=%s)",
            args.task,
            args.cutoff,
            args.cohort,
        )
        if args.task in {"binary", "both"}:
            evaluate_binary_model(cutoff_day=args.cutoff, cohort=args.cohort)
        if args.task in {"multiclass", "both"}:
            evaluate_multiclass_model(cutoff_day=args.cutoff, cohort=args.cohort)

    logger.info("Completed requested pipeline step: %s", args.step)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

