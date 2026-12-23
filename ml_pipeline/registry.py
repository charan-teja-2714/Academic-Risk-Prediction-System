"""Versioned ML artifact registry (decoupled from FastAPI)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib

DEFAULT_ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
ACTIVE_POINTER_FILE = "active_version.json"


def save_versioned_artifacts(
    artifacts_dir: Path,
    version: str,
    classifier_pipeline: Any,
    regressor_pipeline: Any,
    shap_background: dict[str, Any],
    metadata: dict[str, Any],
    model_comparison: dict[str, Any],
    set_active: bool = True,
) -> Path:
    """Persist trained pipelines, background data, metrics, and provenance JSON."""
    version_dir = artifacts_dir / version
    version_dir.mkdir(parents=True, exist_ok=True)

    joblib.dump(classifier_pipeline, version_dir / "classifier_pipeline.joblib")
    joblib.dump(regressor_pipeline, version_dir / "regressor_pipeline.joblib")
    joblib.dump(shap_background, version_dir / "shap_background.joblib")

    with (version_dir / "metadata.json").open("w", encoding="utf-8") as handle:
        json.dump(metadata, handle, indent=2)

    with (version_dir / "model_comparison.json").open("w", encoding="utf-8") as handle:
        json.dump(model_comparison, handle, indent=2)

    if set_active:
        pointer_path = artifacts_dir / ACTIVE_POINTER_FILE
        with pointer_path.open("w", encoding="utf-8") as handle:
            json.dump({"active_version": version}, handle, indent=2)

    return version_dir


def get_active_version(artifacts_dir: Path | None = None) -> str:
    """Return the active artifact version string."""
    root = artifacts_dir or DEFAULT_ARTIFACTS_DIR
    pointer_path = root / ACTIVE_POINTER_FILE
    if not pointer_path.exists():
        raise FileNotFoundError(
            f"No active model pointer found at {pointer_path}. Run `python -m ml_pipeline.train` first."
        )
    with pointer_path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    return str(payload["active_version"])


def load_versioned_artifacts(
    artifacts_dir: Path | None = None,
    version: str | None = None,
) -> dict[str, Any]:
    """Load versioned classifier/regressor pipelines, background data, and metadata."""
    root = artifacts_dir or DEFAULT_ARTIFACTS_DIR
    target_version = version or get_active_version(root)
    version_dir = root / target_version
    if not version_dir.exists():
        raise FileNotFoundError(f"Artifact version directory not found: {version_dir}")

    classifier_pipeline = joblib.load(version_dir / "classifier_pipeline.joblib")
    regressor_pipeline = joblib.load(version_dir / "regressor_pipeline.joblib")
    shap_background = joblib.load(version_dir / "shap_background.joblib")

    with (version_dir / "metadata.json").open("r", encoding="utf-8") as handle:
        metadata = json.load(handle)

    comparison_path = version_dir / "model_comparison.json"
    model_comparison = {}
    if comparison_path.exists():
        with comparison_path.open("r", encoding="utf-8") as handle:
            model_comparison = json.load(handle)

    return {
        "version": target_version,
        "version_dir": version_dir,
        "classifier_pipeline": classifier_pipeline,
        "regressor_pipeline": regressor_pipeline,
        "shap_background": shap_background,
        "metadata": metadata,
        "model_comparison": model_comparison,
    }


def list_versions(artifacts_dir: Path | None = None) -> list[str]:
    """List available versioned artifact directories."""
    root = artifacts_dir or DEFAULT_ARTIFACTS_DIR
    if not root.exists():
        return []
    return sorted(
        p.name for p in root.iterdir() if p.is_dir() and (p / "metadata.json").exists()
    )

