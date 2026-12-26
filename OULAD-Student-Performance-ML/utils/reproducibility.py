"""Reproducibility helpers: deterministic seeding, hashing, and safe persistence."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import random
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
import xgboost

from config import RANDOM_SEED


def set_global_seed(seed: int = RANDOM_SEED) -> None:
    """Set deterministic seeds for Python, NumPy, and hash randomization."""
    os.environ["PYTHONHASHSEED"] = str(seed)
    random.seed(seed)
    np.random.seed(seed)


def ensure_parent_dir(file_path: Path) -> Path:
    """Ensure the parent directory for a target file exists and return the path."""
    file_path.parent.mkdir(parents=True, exist_ok=True)
    return file_path


def save_json(data: Any, file_path: Path, indent: int = 2) -> Path:
    """Write structured JSON safely with UTF-8 encoding."""
    ensure_parent_dir(file_path)
    with file_path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=indent, ensure_ascii=False)
    return file_path


def save_text(content: str, file_path: Path) -> Path:
    """Write plain text safely with UTF-8 encoding."""
    ensure_parent_dir(file_path)
    file_path.write_text(content, encoding="utf-8")
    return file_path


def compute_sha256(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute uppercase SHA-256 hex digest of a file in streaming chunks."""
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest().upper()


def get_runtime_versions() -> dict[str, str]:
    """Return installed versions of key ML libraries for experiment tracking."""
    return {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "scikit_learn": sklearn.__version__,
        "xgboost": xgboost.__version__,
        "joblib": joblib.__version__,
    }

