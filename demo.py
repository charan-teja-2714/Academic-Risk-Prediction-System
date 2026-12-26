"""Single execution entry point for the standalone OULAD desktop demonstration.

Usage:
    python demo.py
    python demo.py --self-check   # Load models & run one sample inference without opening GUI
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

REQUIRED_PACKAGES = ("joblib", "numpy", "pandas", "sklearn", "xgboost", "tkinter")


def _check_dependencies() -> list[str]:
    return [pkg for pkg in REQUIRED_PACKAGES if importlib.util.find_spec(pkg) is None]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Standalone Tkinter demonstration of saved OULAD ML models."
    )
    parser.add_argument(
        "--self-check",
        action="store_true",
        help="Validate dependencies, load saved models, and run one sample inference without GUI.",
    )
    args = parser.parse_args()

    missing = _check_dependencies()
    if missing:
        print(
            "ERROR: Missing required Python package(s): " + ", ".join(missing),
            file=sys.stderr,
        )
        print(
            "Install required packages manually (e.g., pip install -r backend/requirements.txt). "
            "No packages were installed automatically.",
            file=sys.stderr,
        )
        return 1

    # Ensure repository root is importable regardless of working directory
    root_dir = Path(__file__).resolve().parent
    if str(root_dir) not in sys.path:
        sys.path.insert(0, str(root_dir))

    from standalone_oulad_demo.inference import ArtifactLoadError, StandaloneOuladPredictor

    predictor = StandaloneOuladPredictor()
    try:
        predictor.load()
    except ArtifactLoadError as exc:
        print(f"ERROR: Could not load saved OULAD model artifacts: {exc}", file=sys.stderr)
        return 2

    if args.self_check:
        sample = {
            "age_band": "0-35",
            "num_of_prev_attempts": "0",
            "studied_credits": "60",
            "assess_due_count_by_cutoff": "2",
            "assess_submitted_count": "2",
            "assess_mean_score": "76.5",
            "assess_latest_score": "83",
            "vle_total_clicks": "320",
            "vle_active_days": "18",
            "vle_recent_clicks_14d": "55",
        }
        result = predictor.predict(sample)
        print(
            json.dumps(
                {
                    "risk_class_id": result.risk_class_id,
                    "risk_label": result.risk_label,
                    "risk_class_probabilities": result.risk_class_probabilities,
                    "final_result_class_id": result.final_result_class_id,
                    "final_result_label": result.final_result_label,
                    "final_result_probabilities": result.final_result_probabilities,
                    "probabilities_calibrated": result.probabilities_calibrated,
                    "data_completeness": result.data_completeness,
                    "derived_features": result.derived_features,
                    "imputed_features_count": len(result.imputed_features),
                    "internal_horizon_day": result.internal_horizon_day,
                    "binary_artifact": result.binary_artifact,
                    "multiclass_artifact": result.multiclass_artifact,
                },
                indent=2,
            )
        )
        return 0

    from standalone_oulad_demo.gui import launch_gui

    launch_gui(predictor)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

