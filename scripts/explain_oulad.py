"""CLI entrypoint for OULAD SHAP explainability (read-only) and explicit alternative model training.

Examples:
    # Default read-only explain mode (never trains or saves models; warns & skips missing alternatives)
    python scripts/explain_oulad.py
    python scripts/explain_oulad.py --mode explain --background-size 150 --eval-size 400 --seed 42

    # Explicitly require alternative comparisons (fails clearly if any alternative model is missing)
    python scripts/explain_oulad.py --mode explain --include-alternatives

    # Explicitly skip alternative comparisons (primary models only)
    python scripts/explain_oulad.py --mode explain --skip-alternatives

    # Explicitly train missing alternative models (separate mode; does NOT run SHAP)
    python scripts/explain_oulad.py --mode train-alternatives
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

os.environ.setdefault("LOKY_MAX_CPU_COUNT", "8")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from src.explainability.oulad.runner import (  # noqa: E402
    ALT_MODELS_DIR,
    DEFAULT_EXPLAIN_DIR,
    PRIMARY_MODELS_DIR,
    run_oulad_explainability,
    train_alternative_models,
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run read-only SHAP explanations or explicitly train missing alternative OULAD models."
    )
    parser.add_argument(
        "--mode",
        choices=["explain", "train-alternatives"],
        default="explain",
        help="Execution mode (default: 'explain', which never trains or saves models).",
    )
    alt_group = parser.add_mutually_exclusive_group()
    alt_group.add_argument(
        "--include-alternatives",
        action="store_true",
        help="In explain mode: require all alternative models and fail if any are missing.",
    )
    alt_group.add_argument(
        "--skip-alternatives",
        action="store_true",
        help="In explain mode: explain primary models only.",
    )
    parser.add_argument(
        "--overwrite-alternatives",
        action="store_true",
        help="In train-alternatives mode: overwrite existing alternative .joblib artifacts.",
    )
    parser.add_argument(
        "--cutoffs",
        type=int,
        nargs="+",
        default=None,
        help="Optional subset of cutoff days (default: 28 60 90 120).",
    )
    parser.add_argument("--background-size", type=int, default=150, help="Training-only SHAP background sample size.")
    parser.add_argument("--eval-size", type=int, default=400, help="Label-blind holdout evaluation sample size.")
    parser.add_argument("--seed", type=int, default=42, help="Deterministic random seed.")
    parser.add_argument("--primary-models-dir", type=Path, default=PRIMARY_MODELS_DIR, help="Saved primary models directory.")
    parser.add_argument("--alt-models-dir", type=Path, default=ALT_MODELS_DIR, help="Saved alternative models directory.")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_EXPLAIN_DIR, help="Output directory for explainability artifacts.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )
    args = parse_args(argv)
    cutoffs = tuple(args.cutoffs) if args.cutoffs else None

    if args.mode == "train-alternatives":
        if args.include_alternatives or args.skip_alternatives:
            raise SystemExit("--include-alternatives / --skip-alternatives are valid only with --mode explain.")
        summary = train_alternative_models(
            cutoff_days=cutoffs,
            random_seed=args.seed,
            alt_models_dir=args.alt_models_dir,
            overwrite=args.overwrite_alternatives,
        )
    else:
        if args.overwrite_alternatives:
            raise SystemExit("--overwrite-alternatives is valid only with --mode train-alternatives.")
        alt_mode = "require" if args.include_alternatives else ("skip" if args.skip_alternatives else "auto")
        summary = run_oulad_explainability(
            background_size=args.background_size,
            eval_sample_size=args.eval_size,
            random_seed=args.seed,
            out_dir=args.out_dir,
            primary_models_dir=args.primary_models_dir,
            alt_models_dir=args.alt_models_dir,
            cutoff_days=cutoffs,
            alternatives_mode=alt_mode,
        )

    logging.getLogger(__name__).info("Completed: %s", summary)


if __name__ == "__main__":
    main()
