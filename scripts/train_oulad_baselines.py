"""CLI entrypoint for leakage-safe OULAD baseline modeling & sensitivity experiments.

Usage:
    python scripts/train_oulad_baselines.py
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

os.environ.setdefault("LOKY_MAX_CPU_COUNT", "8")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from src.modeling.oulad.config import ModelingConfig  # noqa: E402
from src.modeling.oulad.runner import run_all_baselines  # noqa: E402


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )
    cfg = ModelingConfig()
    summary = run_all_baselines(cfg)
    logging.getLogger(__name__).info("Completed: %s", summary)


if __name__ == "__main__":
    main()

