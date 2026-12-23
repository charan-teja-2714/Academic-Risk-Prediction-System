"""End-to-end SHAP explainability runner reusing saved OULAD baseline models."""

from __future__ import annotations

import json
import logging
import platform
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import joblib
import numpy as np
import pandas as pd
import shap
import sklearn
import xgboost

from src.modeling.oulad.config import ModelingConfig
from src.modeling.oulad.data import (
    filter_cohort,
    load_cutoff_dataset,
    load_registration_eligibility,
    select_verified_features,
    verify_no_student_overlap,
)
from src.modeling.oulad.metrics import compute_binary_metrics, compute_multiclass_metrics
from src.modeling.oulad.runner import LABEL_TO_INT

from .explainer import OuladPipelineShapExplainer
from .feature_grouping import to_serializable_feature_list
from .global_explanations import build_cutoff_comparison, generate_global_artifacts
from .individual_explanations import generate_individual_examples, select_representative_indices
from .validation import verify_shap_result

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[4]
PRIMARY_MODELS_DIR = PROJECT_ROOT / "backend" / "models" / "oulad"
ALT_MODELS_DIR = PROJECT_ROOT / "backend" / "models" / "oulad_alternatives"
DEFAULT_EXPLAIN_DIR = PROJECT_ROOT / "reports" / "oulad_explainability"
BASELINE_REPORTS_DIR = PROJECT_ROOT / "reports" / "oulad_modeling"


PRIMARY_SPECS: tuple[tuple[str, str], ...] = (
    ("binary", "xgboost"),
    ("multiclass", "random_forest_balanced"),
)
ALTERNATIVE_SPECS: tuple[tuple[str, str], ...] = (
    ("binary", "random_forest_balanced"),
    ("multiclass", "xgboost"),
)
AlternativesMode = Literal["auto", "require", "skip"]


def _verify_saved_model_score(
    pipe: Any,
    task: str,
    model_name: str,
    cutoff_day: int,
    test_df: pd.DataFrame,
    all_cols: list[str],
    source: str,
    baseline_reports_dir: Path,
) -> dict[str, Any]:
    """Read-only verification of a saved alternative model against baseline CSV metrics."""
    y_te = (
        test_df["final_result"].map(LABEL_TO_INT).to_numpy(dtype=int)
        if task == "multiclass"
        else test_df["target_binary_at_risk"].to_numpy(dtype=int)
    )
    preds = pipe.predict(test_df[all_cols])
    probas = pipe.predict_proba(test_df[all_cols])
    if task == "binary":
        m = compute_binary_metrics(y_te, preds, probas[:, 1])
        ref_csv = pd.read_csv(baseline_reports_dir / "binary_risk_results.csv")
        ref_row = ref_csv[
            (ref_csv["cutoff_day"] == cutoff_day)
            & (ref_csv["cohort"] == "active_at_cutoff")
            & (ref_csv["split"] == "group_holdout")
            & (ref_csv["model"] == model_name)
        ].iloc[0]
        metric_name = "pr_auc"
        match_delta = abs(float(m["pr_auc"]) - float(ref_row["pr_auc"]))
    else:
        m = compute_multiclass_metrics(y_te, preds, probas)
        ref_csv = pd.read_csv(baseline_reports_dir / "multiclass_results.csv")
        ref_row = ref_csv[
            (ref_csv["cutoff_day"] == cutoff_day)
            & (ref_csv["cohort"] == "active_at_cutoff")
            & (ref_csv["split"] == "group_holdout")
            & (ref_csv["model"] == model_name)
        ].iloc[0]
        metric_name = "macro_f1"
        match_delta = abs(float(m["macro_f1"]) - float(ref_row["macro_f1"]))

    return {
        "source": source,
        "verification_metric": metric_name,
        "reproduced_score": float(m[metric_name]),
        "baseline_csv_score": float(ref_row[metric_name]),
        "delta": round(match_delta, 6),
        "exact_match": match_delta <= 1e-4,
    }


def _find_missing_artifacts(
    models_dir: Path,
    specs: tuple[tuple[str, str], ...],
    cutoff_days: tuple[int, ...],
) -> list[tuple[int, str, str, Path]]:
    missing: list[tuple[int, str, str, Path]] = []
    for t in cutoff_days:
        for task, model_name in specs:
            p = models_dir / f"{task}_day_{t}_{model_name}.joblib"
            if not p.is_file():
                missing.append((t, task, model_name, p))
    return missing


def train_alternative_models(
    cutoff_days: tuple[int, ...] | None = None,
    random_seed: int = 42,
    alt_models_dir: Path = ALT_MODELS_DIR,
    baseline_reports_dir: Path = BASELINE_REPORTS_DIR,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Explicitly train missing alternative models into a separate directory.

    This is the ONLY function in the explainability package permitted to call
    build_model_pipeline(), pipe.fit(), or joblib.dump(). Never touches
    backend/models/oulad/ and never computes SHAP explanations.
    """
    from src.modeling.oulad.models import build_model_pipeline

    alt_models_dir.mkdir(parents=True, exist_ok=True)
    cfg = ModelingConfig(random_seed=random_seed)
    target_cutoffs = cutoff_days if cutoff_days is not None else cfg.cutoff_days
    reg_df = load_registration_eligibility(cfg.raw_registration_path)

    trained: list[dict[str, Any]] = []
    skipped: list[str] = []

    for t in target_cutoffs:
        raw_df = load_cutoff_dataset(cfg.processed_dir, t)
        cohort_df, _ = filter_cohort(raw_df, reg_df, cutoff_day=t, cohort="active_at_cutoff")
        all_cols, num_cols, cat_cols = select_verified_features(cohort_df)

        train_df = cohort_df[cohort_df["split_group_holdout"] == "train"].reset_index(drop=True)
        test_df = cohort_df[cohort_df["split_group_holdout"] == "test"].reset_index(drop=True)
        verify_no_student_overlap(train_df, test_df, f"train_alternatives_d{t}")

        for task, model_name in ALTERNATIVE_SPECS:
            art_path = alt_models_dir / f"{task}_day_{t}_{model_name}.joblib"
            if art_path.is_file() and not overwrite:
                logger.info("Skipping existing alternative model (pass overwrite=True to replace): %s", art_path)
                skipped.append(str(art_path))
                continue

            logger.info("Explicitly training alternative model %s (task=%s, day=%d) -> %s", model_name, task, t, art_path)
            pipe = build_model_pipeline(model_name, task, num_cols, cat_cols, random_seed=random_seed)
            y_tr = (
                train_df["final_result"].map(LABEL_TO_INT).to_numpy(dtype=int)
                if task == "multiclass"
                else train_df["target_binary_at_risk"].to_numpy(dtype=int)
            )
            pipe.fit(train_df[all_cols], y_tr)
            joblib.dump(pipe, art_path)

            entry: dict[str, Any] = {
                "task": task,
                "cutoff_day": t,
                "model": model_name,
                "artifact_path": str(art_path),
                "source": f"trained_alternative:{art_path.name}",
            }
            csv_name = "binary_risk_results.csv" if task == "binary" else "multiclass_results.csv"
            if (baseline_reports_dir / csv_name).is_file():
                entry.update(
                    _verify_saved_model_score(
                        pipe, task, model_name, t, test_df, all_cols, entry["source"], baseline_reports_dir
                    )
                )
            trained.append(entry)

    return {
        "mode": "train-alternatives",
        "alt_models_dir": str(alt_models_dir),
        "primary_models_dir_modified": False,
        "trained_count": len(trained),
        "skipped_existing_count": len(skipped),
        "trained": trained,
        "skipped": skipped,
    }


def _render_explainability_report(
    meta: dict[str, Any],
    verifications: list[dict[str, Any]],
    primary_bin_top: dict[int, list[dict[str, Any]]],
    primary_mul_fail_top: dict[int, list[dict[str, Any]]],
    primary_mul_wd_top: dict[int, list[dict[str, Any]]],
    domain_df: pd.DataFrame,
    individual_bin_examples: list[dict[str, Any]],
    alt_checks: list[dict[str, Any]],
) -> str:
    lines: list[str] = [
        "# OULAD SHAP Explainability Report",
        "",
        f"**Generated (UTC):** `{meta['generated_at_utc']}`  ",
        f"**Packages:** `shap {meta['package_versions']['shap']}`, `xgboost {meta['package_versions']['xgboost']}`, `scikit-learn {meta['package_versions']['scikit_learn']}`  ",
        f"**Cohort:** `active_at_cutoff` (Cohort B) | **Background:** `{meta['background_sample_size']}` rows sampled strictly from `split_group_holdout == 'train'`  ",
        f"**Evaluation Sample:** `{meta['eval_sample_size']}` rows sampled strictly from `split_group_holdout == 'test'` (seed `{meta['random_seed']}`, zero label-based selection)  ",
        "",
        "> **Privacy & Non-Causal Notice:** All student examples use anonymized enrollment references (`ENROLL-D*`). No student IDs are exposed. SHAP attributions describe **statistical model contributions**, NOT causal mechanisms, and OULAD cannot identify conceptual, formula, or calculation mistakes. No chatbot or resource recommender is implemented here.",
        "",
        "---",
        "",
        "## 1. Models Explained & Output Spaces",
        "",
        "| Task | Role | Model | Explainer | Output Space / Unit | Source |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
        "| Binary Risk | Primary | `xgboost` | `TreeExplainer (interventional)` | `probability` (`P(at_risk=1)`) | Reused `backend/models/oulad/` untouched |",
        "| Binary Risk | Alternative | `random_forest_balanced` | `TreeExplainer (tree_path_dependent)` | `probability` (`P(at_risk=1)`) | Separate `backend/models/oulad_alternatives/` |",
        "| 4-Class Outcome | Primary | `random_forest_balanced` | `TreeExplainer (tree_path_dependent)` | `probability` (4 classes) | Reused `backend/models/oulad/` untouched |",
        "| 4-Class Outcome | Alternative | `xgboost` | `TreeExplainer (interventional)` | `raw_margin` (`log-odds margin`)* | Separate `backend/models/oulad_alternatives/` |",
        "",
        "`*` Multiclass `XGBClassifier` (`multi:softprob`) uses `model_output='raw'` because SHAP `TreeExplainer` does not natively support `model_output='probability'` for multi-class softmax boosters; additivity is verified against `predict(..., output_margin=True)`. For `RandomForestClassifier`, `tree_path_dependent` uses the training-set node counts stored in the fitted trees directly, achieving ~`1e-15` additivity and avoiding a float32/64 split-threshold discrepancy (`4.2e-3`) observed in SHAP `interventional` mode on 200-tree `RandomForestClassifier`.",
        "",
        "### Alternative Model Exact Reproduction Checks",
        "",
        *(
            [
                f"> **Note:** {len(meta['skipped_missing_alternatives'])} optional alternative model file(s) were missing and skipped without training (`alternatives_mode={meta['alternatives_mode']}`).",
                "",
            ]
            if meta.get("skipped_missing_alternatives")
            else []
        ),
        "| Task | Day | Model | Metric | Reproduced | Baseline CSV | Exact Match? |",
        "| :--- | :---: | :--- | :--- | ---: | ---: | :---: |",
    ]
    for ac in alt_checks:
        lines.append(
            f"| `{ac['task']}` | {ac['cutoff_day']} | `{ac['model']}` | `{ac['verification_metric']}` | "
            f"{ac['reproduced_score']:.4f} | {ac['baseline_csv_score']:.4f} | {'YES' if ac['exact_match'] else 'NO'} |"
        )

    lines.extend(
        [
            "",
            "## 2. Additivity & Integrity Verification",
            "",
            "| Task | Day | Model | Output Space | Encoded Err | Grouped Err | All Checks |",
            "| :--- | :---: | :--- | :--- | ---: | ---: | :---: |",
        ]
    )
    for v in verifications:
        chk_map = {c["check"]: c["detail"] for c in v["checks"]}
        lines.append(
            f"| `{v['task']}` | {v['cutoff_day']} | `{v['model_name']}` | `{v['output_space']}` | "
            f"{chk_map.get('encoded_additivity', '').split('max_abs_err=')[-1].split(',')[0]} | "
            f"{chk_map.get('grouped_additivity', '').split('max_abs_err=')[-1].split(',')[0]} | "
            f"{'PASS' if v['all_passed'] else 'FAIL'} |"
        )

    lines.extend(
        [
            "",
            "## 3. Global Top-10 Grouped Features — Binary At-Risk (`xgboost`)",
            "",
            "Categorical one-hot columns are summed back to their original feature group (`mean(|sum(SHAP_k)|)`) before ranking so individual categories are not misread as independent academic factors.",
            "",
        ]
    )
    for t in sorted(primary_bin_top.keys()):
        lines.append(f"### Day {t}")
        lines.append("| Rank | Feature | Group? | Mean |SHAP| (prob) |")
        lines.append("| :---: | :--- | :---: | ---: |")
        for row in primary_bin_top[t][:10]:
            cat_flag = f"Cat ({row['n_encoded_columns']})" if row["is_categorical"] else "Num"
            lines.append(f"| {row['rank']} | `{row['feature']}` | {cat_flag} | {row['mean_abs_shap_grouped']:.5f} |")
        lines.append("")

    lines.extend(
        [
            "## 4. Global Top-8 Grouped Features — 4-Class `Fail` & `Withdrawn` (`random_forest_balanced`)",
            "",
        ]
    )
    for t in sorted(primary_mul_fail_top.keys()):
        f_list = ", ".join(f"`{r['feature']}` ({r['mean_abs_shap_grouped']:.4f})" for r in primary_mul_fail_top[t][:8])
        w_list = ", ".join(f"`{r['feature']}` ({r['mean_abs_shap_grouped']:.4f})" for r in primary_mul_wd_top[t][:8])
        lines.append(f"- **Day {t} — Fail:** {f_list}")
        lines.append(f"- **Day {t} — Withdrawn:** {w_list}")
    lines.append("")

    lines.extend(
        [
            "## 5. Cutoff Comparison — Feature Domain Share (Binary `xgboost`)",
            "",
            "| Cutoff | Assessment Performance % | VLE Online Engagement % | Enrollment Context % | Student Background % |",
            "| :---: | ---: | ---: | ---: | ---: |",
        ]
    )
    piv = domain_df.pivot(index="cutoff_day", columns="domain", values="share_pct").fillna(0.0)
    for t in piv.index:
        lines.append(
            f"| Day {t} | {piv.loc[t].get('Assessment Performance', 0.0):.2f}% | "
            f"{piv.loc[t].get('VLE Online Engagement', 0.0):.2f}% | "
            f"{piv.loc[t].get('Enrollment Context', 0.0):.2f}% | "
            f"{piv.loc[t].get('Student Background', 0.0):.2f}% |"
        )

    lines.extend(
        [
            "",
            "## 6. Sample Individual Faculty-Readable Explanations (Day 60 Binary `xgboost`)",
            "",
        ]
    )
    d60_ex = [ex for ex in individual_bin_examples if ex["cutoff_day"] == 60]
    for ex in d60_ex:
        nar = ex["faculty_explanation"]
        lines.append(f"### {ex['enrollment_ref']} — `{ex['case_selection_tag']}`")
        lines.append(f"- **Summary:** {nar['summary']}")
        lines.append(f"- **Additivity check:** reconstructed `{ex['reconstructed_output']}` vs actual `{ex['actual_model_output']}` (err `{ex['additivity_abs_error']:.2e}`)")
        if nar["factors_increasing_target"]:
            lines.append("- **Factors increasing predicted risk:**")
            for s in nar["factors_increasing_target"][:3]:
                lines.append(f"  - {s}")
        if nar["factors_decreasing_target"]:
            lines.append("- **Factors decreasing predicted risk:**")
            for s in nar["factors_decreasing_target"][:3]:
                lines.append(f"  - {s}")
        lines.append("")

    lines.extend(
        [
            "## 7. Artifacts Generated (`reports/oulad_explainability/`)",
            "",
            "- `tables/`: encoded & grouped importance CSVs for all 4 models × 4 cutoffs + cutoff comparison CSVs",
            "- `plots/`: grouped bar charts, encoded beeswarm plots, dependence plots (primary binary), cutoff domain-share chart",
            "- `waterfalls/`: anonymized grouped waterfall plots for representative holdout enrollments",
            "- `shap_samples/`: compressed `.npz` SHAP arrays (no `id_student`) for independent auditability",
            "- `individual_explanations.json` & `explainability_metadata.json`",
            "",
            "## 8. Limitations",
            "",
            "- Interventional TreeSHAP depends on the training-only reference distribution (`n=150`); exact numeric attributions shift slightly if background size/seed changes.",
            "- Correlated features (e.g., `vle_total_clicks`, `vle_active_days`, `vle_distinct_resources`, and `assess_mean_score`/`assess_latest_score`) share credit under SHAP rather than isolating independent causal levers.",
            "- Multiclass XGBoost explanations are in raw log-odds margin space, not probability space.",
            "- OULAD explanations describe UK online courses (2013–2014) and cannot diagnose conceptual/formula/calculation mistakes or measure classroom attendance.",
        ]
    )
    return "\n".join(lines) + "\n"


def run_oulad_explainability(
    background_size: int = 150,
    eval_sample_size: int = 400,
    random_seed: int = 42,
    out_dir: Path = DEFAULT_EXPLAIN_DIR,
    primary_models_dir: Path = PRIMARY_MODELS_DIR,
    alt_models_dir: Path = ALT_MODELS_DIR,
    baseline_reports_dir: Path = BASELINE_REPORTS_DIR,
    cutoff_days: tuple[int, ...] | None = None,
    alternatives_mode: AlternativesMode = "auto",
) -> dict[str, Any]:
    """Read-only SHAP explainability mode (--mode explain).

    Guarantees ZERO model fitting, ZERO pipeline creation, and ZERO joblib.dump calls.
    - Primary models are strictly required; missing primary models raise FileNotFoundError.
    - Alternative models are controlled by alternatives_mode:
        * "auto" (default): explain existing alternatives; warn and skip any missing ones.
        * "require": fail upfront with FileNotFoundError if any alternative model is missing.
        * "skip": run primary models only.
    """
    if alternatives_mode not in {"auto", "require", "skip"}:
        raise ValueError(f"Invalid alternatives_mode '{alternatives_mode}'. Expected 'auto', 'require', or 'skip'.")

    cfg = ModelingConfig(random_seed=random_seed)
    target_cutoffs = cutoff_days if cutoff_days is not None else cfg.cutoff_days

    # Upfront existence checks BEFORE loading data or creating outputs
    missing_primary = _find_missing_artifacts(primary_models_dir, PRIMARY_SPECS, target_cutoffs)
    if missing_primary:
        missing_list = "\n  - ".join(str(p) for _, _, _, p in missing_primary)
        raise FileNotFoundError(
            f"Missing required primary model artifact(s) in {primary_models_dir}:\n  - {missing_list}\n"
            "Explain mode never trains models. Ensure baseline models exist before running --mode explain."
        )

    missing_alt = (
        []
        if alternatives_mode == "skip"
        else _find_missing_artifacts(alt_models_dir, ALTERNATIVE_SPECS, target_cutoffs)
    )
    if alternatives_mode == "require" and missing_alt:
        missing_list = "\n  - ".join(str(p) for _, _, _, p in missing_alt)
        raise FileNotFoundError(
            f"Alternative comparisons were explicitly requested, but model artifact(s) are missing:\n  - {missing_list}\n"
            "Explain mode never trains models. Run `python scripts/explain_oulad.py --mode train-alternatives` first."
        )

    missing_alt_paths = {p for _, _, _, p in missing_alt}
    skipped_alternatives: list[str] = []
    if alternatives_mode == "auto" and missing_alt:
        for _, _, _, p in missing_alt:
            logger.warning(
                "Optional alternative model missing (skipping comparison without training): %s", p
            )
            skipped_alternatives.append(str(p))

    out_dir.mkdir(parents=True, exist_ok=True)
    reg_df = load_registration_eligibility(cfg.raw_registration_path)

    verifications: list[dict[str, Any]] = []
    alt_checks: list[dict[str, Any]] = []
    primary_bin_grouped: dict[int, pd.DataFrame] = {}
    primary_bin_top: dict[int, list[dict[str, Any]]] = {}
    primary_mul_fail_top: dict[int, list[dict[str, Any]]] = {}
    primary_mul_wd_top: dict[int, list[dict[str, Any]]] = {}
    individual_binary_all: list[dict[str, Any]] = []
    individual_multi_all: list[dict[str, Any]] = []

    specs = [
        ("binary", "xgboost", True),
        ("binary", "random_forest_balanced", False),
        ("multiclass", "random_forest_balanced", True),
        ("multiclass", "xgboost", False),
    ]

    for t in target_cutoffs:
        raw_df = load_cutoff_dataset(cfg.processed_dir, t)
        cohort_df, _ = filter_cohort(raw_df, reg_df, cutoff_day=t, cohort="active_at_cutoff")
        all_cols, num_cols, cat_cols = select_verified_features(cohort_df)

        train_df = cohort_df[cohort_df["split_group_holdout"] == "train"].reset_index(drop=True)
        test_df = cohort_df[cohort_df["split_group_holdout"] == "test"].reset_index(drop=True)
        verify_no_student_overlap(train_df, test_df, f"explain_d{t}")

        # Training-only background & deterministic label-blind test evaluation sample
        bg_df = train_df.sample(n=min(background_size, len(train_df)), random_state=random_seed)
        eval_df = test_df.sample(n=min(eval_sample_size, len(test_df)), random_state=random_seed).reset_index(drop=True)
        eval_raw_features = eval_df[all_cols]

        selected_cases: list[tuple[str, int]] = []

        for task, model_name, is_primary in specs:
            if is_primary:
                art_path = primary_models_dir / f"{task}_day_{t}_{model_name}.joblib"
                pipe = joblib.load(art_path)
            else:
                if alternatives_mode == "skip":
                    continue
                art_path = alt_models_dir / f"{task}_day_{t}_{model_name}.joblib"
                if art_path in missing_alt_paths:
                    continue
                pipe = joblib.load(art_path)
                csv_name = "binary_risk_results.csv" if task == "binary" else "multiclass_results.csv"
                if (baseline_reports_dir / csv_name).is_file():
                    check_info = _verify_saved_model_score(
                        pipe,
                        task,
                        model_name,
                        t,
                        test_df,
                        all_cols,
                        f"loaded_saved_alternative:{art_path.name}",
                        baseline_reports_dir,
                    )
                    alt_checks.append({"task": task, "cutoff_day": t, "model": model_name, **check_info})

            logger.info("Explaining cutoff=%d task=%s model=%s (primary=%s)", t, task, model_name, is_primary)
            expl = OuladPipelineShapExplainer(
                pipeline=pipe,
                feature_columns=all_cols,
                background_df=bg_df,
                task=task,
                model_name=model_name,
                cutoff_day=t,
            )
            res = expl.explain(eval_df)
            ver = verify_shap_result(res, all_cols, num_cols, cat_cols)
            verifications.append(ver)
            if not ver["all_passed"]:
                raise RuntimeError(f"SHAP verification failed for {task}/{model_name}/day{t}: {ver}")

            glob = generate_global_artifacts(
                res=res,
                eval_raw_df=eval_raw_features,
                numeric_features=num_cols,
                categorical_features=cat_cols,
                out_dir=out_dir,
                make_plots=is_primary,
                make_dependence_plots=(is_primary and task == "binary" and t in {28, 60, 120}),
            )

            if is_primary and task == "binary":
                grp_df = glob["grouped_dfs"]["At Risk (1)"]
                primary_bin_grouped[t] = grp_df
                primary_bin_top[t] = to_serializable_feature_list(grp_df, top_n=15)
                selected_cases = select_representative_indices(eval_raw_features, res.predicted_probabilities[:, 1])
                ind = generate_individual_examples(
                    res=res,
                    eval_raw_df=eval_raw_features,
                    numeric_features=num_cols,
                    categorical_features=cat_cols,
                    selected_indices=selected_cases,
                    out_dir=out_dir,
                )
                individual_binary_all.extend(ind)

            if is_primary and task == "multiclass":
                primary_mul_fail_top[t] = to_serializable_feature_list(glob["grouped_dfs"]["Fail"], top_n=12)
                primary_mul_wd_top[t] = to_serializable_feature_list(glob["grouped_dfs"]["Withdrawn"], top_n=12)
                if not selected_cases:
                    selected_cases = select_representative_indices(
                        eval_raw_features,
                        res.predicted_probabilities[:, 2] + res.predicted_probabilities[:, 3],
                    )
                ind_m = generate_individual_examples(
                    res=res,
                    eval_raw_df=eval_raw_features,
                    numeric_features=num_cols,
                    categorical_features=cat_cols,
                    selected_indices=selected_cases,
                    out_dir=out_dir,
                    class_filter=("Distinction", "Pass", "Fail", "Withdrawn"),
                )
                individual_multi_all.extend(ind_m)

    _, domain_df, domain_plot = build_cutoff_comparison(primary_bin_grouped, out_dir, "xgboost")

    metadata = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "explain",
        "alternatives_mode": alternatives_mode,
        "skipped_missing_alternatives": skipped_alternatives,
        "random_seed": random_seed,
        "background_sample_size": background_size,
        "eval_sample_size": eval_sample_size,
        "background_source": "split_group_holdout == 'train' (Cohort B active_at_cutoff) ONLY",
        "eval_source": "split_group_holdout == 'test' (Cohort B active_at_cutoff), label-blind sample",
        "primary_models_dir": str(primary_models_dir),
        "alternative_models_dir": str(alt_models_dir),
        "primary_models_dir_modified": False,
        "models_fitted_in_explain_mode": 0,
        "alternative_model_reproduction_checks": alt_checks,
        "all_verifications_passed": all(v["all_passed"] for v in verifications),
        "verifications": verifications,
        "cutoff_domain_plot": domain_plot,
        "package_versions": {
            "python": platform.python_version(),
            "shap": shap.__version__,
            "scikit_learn": sklearn.__version__,
            "xgboost": xgboost.__version__,
            "pandas": pd.__version__,
            "numpy": np.__version__,
        },
    }

    with (out_dir / "explainability_metadata.json").open("w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)
    with (out_dir / "individual_explanations.json").open("w", encoding="utf-8") as f:
        json.dump(
            {
                "binary_primary_xgboost": individual_binary_all,
                "multiclass_primary_random_forest_balanced": individual_multi_all,
            },
            f,
            indent=2,
        )

    report_md = _render_explainability_report(
        meta=metadata,
        verifications=verifications,
        primary_bin_top=primary_bin_top,
        primary_mul_fail_top=primary_mul_fail_top,
        primary_mul_wd_top=primary_mul_wd_top,
        domain_df=domain_df,
        individual_bin_examples=individual_binary_all,
        alt_checks=alt_checks,
    )
    with (out_dir / "explainability_report.md").open("w", encoding="utf-8") as f:
        f.write(report_md)

    logger.info("Explainability run complete. Report written to %s", out_dir / "explainability_report.md")
    return {
        "mode": "explain",
        "alternatives_mode": alternatives_mode,
        "skipped_missing_alternatives": skipped_alternatives,
        "all_verifications_passed": metadata["all_verifications_passed"],
        "models_explained_runs": len(verifications),
        "binary_individual_examples": len(individual_binary_all),
        "multiclass_individual_examples": len(individual_multi_all),
    }

