"""Fast unit tests verifying strict separation of explain vs train-alternatives modes.

Uses tiny synthetic pipelines inside tmp_path ONLY: never trains real OULAD models,
never touches backend/models/oulad/, and never modifies existing reports or datasets.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from unittest.mock import patch

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.pipeline import Pipeline
from xgboost import XGBClassifier

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from scripts.explain_oulad import parse_args  # noqa: E402
from src.explainability.oulad import runner as explain_runner  # noqa: E402
from src.modeling.oulad.config import REVIEWED_CATEGORICAL_FEATURES, REVIEWED_NUMERIC_FEATURES  # noqa: E402
from src.modeling.oulad.models import build_model_pipeline  # noqa: E402


def _make_mini_env(tmp_path: Path, save_alternatives: bool) -> dict[str, Path]:
    """Create tiny processed cutoff CSV + registration CSV + pre-saved tiny pipelines in tmp_path."""
    rng = np.random.default_rng(123)
    primary_dir = tmp_path / "primary"
    alt_dir = tmp_path / "alternatives"
    out_dir = tmp_path / "reports"
    primary_dir.mkdir()
    alt_dir.mkdir()
    out_dir.mkdir()

    n = 48
    results = ["Distinction", "Pass", "Fail", "Withdrawn"]
    rows = []
    reg_rows = []
    for i in range(n):
        fr = results[i % 4]
        sid = 500 + i
        row: dict = {
            "code_module": "AAA",
            "code_presentation": "2013J",
            "id_student": sid,
            "final_result": fr,
            "target_binary_at_risk": 1 if fr in {"Fail", "Withdrawn"} else 0,
            "split_group_holdout": "train" if i < 32 else "test",
            "split_group_kfold_5": i % 5,
            "split_temporal_strict": "train",
            "gender": "M" if i % 2 == 0 else "F",
            "region": "Scotland" if i % 2 == 0 else "Wales",
            "highest_education": "HE Qualification" if i % 3 == 0 else "A Level or Equivalent",
            "imd_band": "20-30%",
            "age_band": "0-35",
            "disability": "N",
        }
        for c in REVIEWED_NUMERIC_FEATURES:
            row[c] = float(rng.uniform(0, 100))
        row["assess_mean_score"] = np.nan if i % 8 == 0 else float(rng.uniform(25, 95))
        rows.append(row)
        reg_rows.append(
            {
                "code_module": "AAA",
                "code_presentation": "2013J",
                "id_student": sid,
                "date_unregistration": np.nan,
            }
        )

    df = pd.DataFrame(rows)
    reg_df = pd.DataFrame(reg_rows)
    num_cols = list(REVIEWED_NUMERIC_FEATURES)
    cat_cols = list(REVIEWED_CATEGORICAL_FEATURES)
    all_cols = num_cols + cat_cols
    train_df = df[df["split_group_holdout"] == "train"]
    y_bin = train_df["target_binary_at_risk"].to_numpy(dtype=int)
    label_map = {"Distinction": 0, "Pass": 1, "Fail": 2, "Withdrawn": 3}
    y_mc = train_df["final_result"].map(label_map).to_numpy(dtype=int)

    # Save tiny primary models
    p_bin = build_model_pipeline("xgboost", "binary", num_cols, cat_cols, random_seed=42)
    p_bin.fit(train_df[all_cols], y_bin)
    joblib.dump(p_bin, primary_dir / "binary_day_28_xgboost.joblib")

    p_mc = build_model_pipeline("random_forest_balanced", "multiclass", num_cols, cat_cols, random_seed=42)
    p_mc.fit(train_df[all_cols], y_mc)
    joblib.dump(p_mc, primary_dir / "multiclass_day_28_random_forest_balanced.joblib")

    if save_alternatives:
        a_bin = build_model_pipeline("random_forest_balanced", "binary", num_cols, cat_cols, random_seed=42)
        a_bin.fit(train_df[all_cols], y_bin)
        joblib.dump(a_bin, alt_dir / "binary_day_28_random_forest_balanced.joblib")

        a_mc = build_model_pipeline("xgboost", "multiclass", num_cols, cat_cols, random_seed=42)
        a_mc.fit(train_df[all_cols], y_mc)
        joblib.dump(a_mc, alt_dir / "multiclass_day_28_xgboost.joblib")

    return {
        "primary_dir": primary_dir,
        "alt_dir": alt_dir,
        "out_dir": out_dir,
        "df": df,
        "reg_df": reg_df,
    }


def _forbid(*args, **kwargs):
    raise AssertionError("Explain mode MUST NOT fit models, transform-fit preprocessors, or save .joblib files!")


def test_cli_defaults_to_explain_mode():
    args = parse_args([])
    assert args.mode == "explain"
    assert args.include_alternatives is False
    assert args.skip_alternatives is False
    assert args.overwrite_alternatives is False


def test_explain_mode_fails_cleanly_when_primary_missing_and_never_trains(tmp_path: Path):
    empty_primary = tmp_path / "empty_primary"
    empty_primary.mkdir()
    empty_alt = tmp_path / "empty_alt"
    empty_alt.mkdir()

    with (
        patch.object(Pipeline, "fit", _forbid),
        patch.object(Pipeline, "fit_transform", _forbid),
        patch.object(joblib, "dump", _forbid),
    ):
        with pytest.raises(FileNotFoundError, match="binary_day_28_xgboost.joblib"):
            explain_runner.run_oulad_explainability(
                primary_models_dir=empty_primary,
                alt_models_dir=empty_alt,
                out_dir=tmp_path / "out",
                cutoff_days=(28,),
            )

    assert list(empty_primary.glob("*.joblib")) == []
    assert list(empty_alt.glob("*.joblib")) == []


def test_explain_mode_require_alternatives_fails_when_missing(tmp_path: Path):
    env = _make_mini_env(tmp_path, save_alternatives=False)
    with (
        patch.object(Pipeline, "fit", _forbid),
        patch.object(joblib, "dump", _forbid),
    ):
        with pytest.raises(FileNotFoundError, match="train-alternatives"):
            explain_runner.run_oulad_explainability(
                primary_models_dir=env["primary_dir"],
                alt_models_dir=env["alt_dir"],
                out_dir=env["out_dir"],
                cutoff_days=(28,),
                alternatives_mode="require",
            )
    assert list(env["alt_dir"].glob("*.joblib")) == []


def test_explain_mode_auto_warns_skips_missing_alternatives_and_never_fits(tmp_path: Path, caplog):
    env = _make_mini_env(tmp_path, save_alternatives=False)
    with (
        caplog.at_level(logging.WARNING),
        patch.object(explain_runner, "load_cutoff_dataset", return_value=env["df"]),
        patch.object(explain_runner, "load_registration_eligibility", return_value=env["reg_df"]),
        patch.object(Pipeline, "fit", _forbid),
        patch.object(Pipeline, "fit_transform", _forbid),
        patch.object(ColumnTransformer, "fit", _forbid),
        patch.object(ColumnTransformer, "fit_transform", _forbid),
        patch.object(XGBClassifier, "fit", _forbid),
        patch.object(RandomForestClassifier, "fit", _forbid),
        patch.object(joblib, "dump", _forbid),
    ):
        summary = explain_runner.run_oulad_explainability(
            background_size=12,
            eval_sample_size=10,
            random_seed=42,
            primary_models_dir=env["primary_dir"],
            alt_models_dir=env["alt_dir"],
            out_dir=env["out_dir"],
            baseline_reports_dir=tmp_path / "no_csvs",
            cutoff_days=(28,),
            alternatives_mode="auto",
        )

    assert summary["mode"] == "explain"
    assert summary["all_verifications_passed"] is True
    assert summary["models_explained_runs"] == 2  # primary binary + primary multiclass only
    assert len(summary["skipped_missing_alternatives"]) == 2
    assert list(env["alt_dir"].glob("*.joblib")) == []
    assert any("skipping comparison without training" in rec.message for rec in caplog.records)


def test_explain_mode_with_all_models_never_fits_or_dumps_and_preserves_spaces(tmp_path: Path):
    env = _make_mini_env(tmp_path, save_alternatives=True)
    with (
        patch.object(explain_runner, "load_cutoff_dataset", return_value=env["df"]),
        patch.object(explain_runner, "load_registration_eligibility", return_value=env["reg_df"]),
        patch.object(Pipeline, "fit", _forbid),
        patch.object(Pipeline, "fit_transform", _forbid),
        patch.object(ColumnTransformer, "fit", _forbid),
        patch.object(ColumnTransformer, "fit_transform", _forbid),
        patch.object(XGBClassifier, "fit", _forbid),
        patch.object(RandomForestClassifier, "fit", _forbid),
        patch.object(joblib, "dump", _forbid),
    ):
        summary = explain_runner.run_oulad_explainability(
            background_size=12,
            eval_sample_size=10,
            random_seed=42,
            primary_models_dir=env["primary_dir"],
            alt_models_dir=env["alt_dir"],
            out_dir=env["out_dir"],
            baseline_reports_dir=tmp_path / "no_csvs",
            cutoff_days=(28,),
            alternatives_mode="require",
        )

    assert summary["all_verifications_passed"] is True
    assert summary["models_explained_runs"] == 4
    import json

    meta = json.loads((env["out_dir"] / "explainability_metadata.json").read_text(encoding="utf-8"))
    spaces = {(v["task"], v["model_name"]): v["output_space"] for v in meta["verifications"]}
    assert spaces[("binary", "xgboost")] == "probability"
    assert spaces[("binary", "random_forest_balanced")] == "probability"
    assert spaces[("multiclass", "random_forest_balanced")] == "probability"
    assert spaces[("multiclass", "xgboost")] == "raw_margin"
    assert meta["models_fitted_in_explain_mode"] == 0


def test_train_alternatives_writes_only_to_alt_dir_and_skips_existing(tmp_path: Path):
    env = _make_mini_env(tmp_path, save_alternatives=False)
    primary_before = {p.name: p.read_bytes() for p in env["primary_dir"].glob("*.joblib")}

    with (
        patch.object(explain_runner, "load_cutoff_dataset", return_value=env["df"]),
        patch.object(explain_runner, "load_registration_eligibility", return_value=env["reg_df"]),
    ):
        res1 = explain_runner.train_alternative_models(
            cutoff_days=(28,),
            random_seed=42,
            alt_models_dir=env["alt_dir"],
            baseline_reports_dir=tmp_path / "no_csvs",
            overwrite=False,
        )
        res2 = explain_runner.train_alternative_models(
            cutoff_days=(28,),
            random_seed=42,
            alt_models_dir=env["alt_dir"],
            baseline_reports_dir=tmp_path / "no_csvs",
            overwrite=False,
        )

    assert res1["trained_count"] == 2
    assert res1["skipped_existing_count"] == 0
    assert res2["trained_count"] == 0
    assert res2["skipped_existing_count"] == 2

    # Confirm primary models were completely untouched byte-for-byte
    primary_after = {p.name: p.read_bytes() for p in env["primary_dir"].glob("*.joblib")}
    assert primary_before == primary_after

