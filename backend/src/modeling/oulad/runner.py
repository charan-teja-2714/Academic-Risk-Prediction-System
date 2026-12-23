"""Orchestrator for leakage-safe OULAD baseline training, CV, temporal eval, and sensitivity studies."""

from __future__ import annotations

import csv
import json
import logging
import platform
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
import xgboost
from sklearn.model_selection import GroupKFold

from .config import (
    MULTICLASS_LABELS,
    ClickTransformMode,
    CohortMode,
    ModelingConfig,
    TaskMode,
)
from .data import (
    filter_cohort,
    load_cutoff_dataset,
    load_registration_eligibility,
    select_verified_features,
    verify_no_student_overlap,
)
from .metrics import compute_binary_metrics, compute_multiclass_metrics
from .models import build_model_pipeline, get_model_hyperparameters

logger = logging.getLogger(__name__)

LABEL_TO_INT = {name: i for i, name in enumerate(MULTICLASS_LABELS)}


def _encode_target(df: pd.DataFrame, task: TaskMode) -> np.ndarray:
    if task == "multiclass":
        return df["final_result"].map(LABEL_TO_INT).to_numpy(dtype=int)
    return df["target_binary_at_risk"].to_numpy(dtype=int)


def _save_confusion_matrix_csv(cm_obj: dict[str, Any], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    labels = cm_obj["labels"]
    matrix = cm_obj["matrix"]
    with out_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["actual\\pred", *labels])
        for lbl, row in zip(labels, matrix):
            writer.writerow([lbl, *row])


def _evaluate_fit_predict(
    model_name: str,
    task: TaskMode,
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    numeric_cols: list[str],
    categorical_cols: list[str],
    random_seed: int,
    click_transform: ClickTransformMode = "none",
) -> tuple[Any, dict[str, Any]]:
    all_cols = numeric_cols + categorical_cols
    X_train = train_df[all_cols]
    X_test = test_df[all_cols]
    y_train = _encode_target(train_df, task)
    y_test = _encode_target(test_df, task)

    pipe = build_model_pipeline(
        model_name=model_name,
        task=task,
        numeric_cols=numeric_cols,
        categorical_cols=categorical_cols,
        random_seed=random_seed,
        click_transform=click_transform,
    )
    pipe.fit(X_train, y_train)
    y_pred = pipe.predict(X_test)
    y_proba = pipe.predict_proba(X_test) if hasattr(pipe, "predict_proba") else None

    if task == "multiclass":
        metrics = compute_multiclass_metrics(y_test, y_pred, y_proba=y_proba)
    else:
        pos_proba = y_proba[:, 1] if y_proba is not None else None
        metrics = compute_binary_metrics(y_test, y_pred, y_proba_pos=pos_proba)
    return pipe, metrics


def _run_group_cv(
    model_name: str,
    task: TaskMode,
    dev_df: pd.DataFrame,
    numeric_cols: list[str],
    categorical_cols: list[str],
    n_splits: int,
    random_seed: int,
    click_transform: ClickTransformMode = "none",
) -> dict[str, Any]:
    """Run student-group-aware K-fold CV strictly inside the development train partition."""
    gkf = GroupKFold(n_splits=n_splits)
    groups = dev_df["id_student"].to_numpy()
    fold_metrics: list[dict[str, Any]] = []

    for fold_idx, (tr_idx, val_idx) in enumerate(gkf.split(dev_df, groups=groups)):
        tr_fold = dev_df.iloc[tr_idx]
        va_fold = dev_df.iloc[val_idx]
        verify_no_student_overlap(tr_fold, va_fold, f"cv_fold_{fold_idx}")
        _, m = _evaluate_fit_predict(
            model_name=model_name,
            task=task,
            train_df=tr_fold,
            test_df=va_fold,
            numeric_cols=numeric_cols,
            categorical_cols=categorical_cols,
            random_seed=random_seed,
            click_transform=click_transform,
        )
        fold_metrics.append(m)

    if task == "multiclass":
        keys = ["accuracy", "balanced_accuracy", "macro_precision", "macro_recall", "macro_f1", "multiclass_log_loss"]
    else:
        keys = ["accuracy", "precision", "recall", "at_risk_recall", "f1", "balanced_accuracy", "roc_auc", "pr_auc"]

    agg: dict[str, float | None] = {}
    for k in keys:
        vals = [fm[k] for fm in fold_metrics if fm.get(k) is not None]
        if vals:
            agg[f"cv_{k}_mean"] = round(float(np.mean(vals)), 4)
            agg[f"cv_{k}_std"] = round(float(np.std(vals)), 4)
        else:
            agg[f"cv_{k}_mean"] = None
            agg[f"cv_{k}_std"] = None
    return agg


def _flatten_result_row(
    cutoff_day: int,
    cohort: CohortMode,
    task: TaskMode,
    split_name: str,
    model_name: str,
    metrics: dict[str, Any],
    cv_summary: dict[str, Any] | None = None,
    split_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "cutoff_day": cutoff_day,
        "cohort": cohort,
        "task": task,
        "split": split_name,
        "model": model_name,
    }
    if split_info:
        row["train_rows"] = split_info["train_rows"]
        row["test_rows"] = split_info["test_rows"]
        row["student_overlap"] = split_info["overlap_students"]
    for k, v in metrics.items():
        if k in {"per_class", "confusion_matrix"}:
            continue
        row[k] = v
    if cv_summary:
        row.update(cv_summary)
    return row


def run_sensitivity_experiments(
    config: ModelingConfig,
    reg_df: pd.DataFrame,
) -> list[dict[str, Any]]:
    """Run controlled one-factor-at-a-time sensitivity experiments on Cohort B, Group Holdout."""
    rows: list[dict[str, Any]] = []
    sens_models = ("logistic_regression", "hist_gradient_boosting")

    # Define isolated experiment specs: (experiment_group, variant_label, data_dir, click_transform)
    variants: list[tuple[str, str, Path, ClickTransformMode]] = [
        ("baseline", "preserve + banked + raw_clicks", config.processed_dir, "none"),
    ]
    if config.dedup_dir.is_dir():
        variants.append(("duplicate_policy", "drop_exact (banked, raw_clicks)", config.dedup_dir, "none"))
    if config.no_banked_dir.is_dir():
        variants.append(("banked_assessments", "exclude_banked (preserve, raw_clicks)", config.no_banked_dir, "none"))
    variants.append(("click_transform", "log1p_clicks (preserve, banked)", config.processed_dir, "log1p"))
    variants.append(("click_transform", "clip_p99_clicks (preserve, banked)", config.processed_dir, "clip_p99"))

    for t in config.cutoff_days:
        for exp_group, variant_label, data_dir, click_tf in variants:
            raw_df = load_cutoff_dataset(data_dir, t)
            cohort_df, _ = filter_cohort(raw_df, reg_df, cutoff_day=t, cohort="active_at_cutoff")
            _, num_cols, cat_cols = select_verified_features(cohort_df)

            train_df = cohort_df[cohort_df["split_group_holdout"] == "train"]
            test_df = cohort_df[cohort_df["split_group_holdout"] == "test"]
            verify_no_student_overlap(train_df, test_df, f"sens_{exp_group}_{variant_label}_d{t}")

            for task in ("binary", "multiclass"):
                for mname in sens_models:
                    _, m = _evaluate_fit_predict(
                        model_name=mname,
                        task=task,
                        train_df=train_df,
                        test_df=test_df,
                        numeric_cols=num_cols,
                        categorical_cols=cat_cols,
                        random_seed=config.random_seed,
                        click_transform=click_tf,
                    )
                    entry: dict[str, Any] = {
                        "cutoff_day": t,
                        "experiment_group": exp_group,
                        "variant": variant_label,
                        "task": task,
                        "model": mname,
                        "accuracy": m["accuracy"],
                        "balanced_accuracy": m["balanced_accuracy"],
                    }
                    if task == "binary":
                        entry["f1_or_macro_f1"] = m["f1"]
                        entry["at_risk_recall"] = m["at_risk_recall"]
                        entry["precision"] = m["precision"]
                        entry["roc_auc"] = m["roc_auc"]
                        entry["pr_auc"] = m["pr_auc"]
                        entry["log_loss"] = ""
                    else:
                        entry["f1_or_macro_f1"] = m["macro_f1"]
                        entry["at_risk_recall"] = ""
                        entry["precision"] = m["macro_precision"]
                        entry["roc_auc"] = ""
                        entry["pr_auc"] = ""
                        entry["log_loss"] = m["multiclass_log_loss"]
                    rows.append(entry)
    return rows


def _render_modeling_report(
    config: ModelingConfig,
    cohort_summaries: list[dict[str, Any]],
    binary_rows: list[dict[str, Any]],
    multi_rows: list[dict[str, Any]],
    sensitivity_rows: list[dict[str, Any]],
    best_models_meta: list[dict[str, Any]],
    feature_info: dict[str, Any],
) -> str:
    bin_df = pd.DataFrame(binary_rows)
    mul_df = pd.DataFrame(multi_rows)
    sens_df = pd.DataFrame(sensitivity_rows)

    lines: list[str] = [
        "# OULAD Leakage-Safe Baseline Modeling Report",
        "",
        f"**Generated (UTC):** `{datetime.now(timezone.utc).isoformat()}`  ",
        f"**Random Seed:** `{config.random_seed}` | **CV Folds (GroupKFold inside dev train):** `{config.n_cv_folds}`  ",
        f"**Packages:** Python `{platform.python_version()}`, scikit-learn `{sklearn.__version__}`, xgboost `{xgboost.__version__}`, pandas `{pd.__version__}`, numpy `{np.__version__}`  ",
        "",
        "> **Scope & Integrity Notice:** These are **measured baseline benchmark results** on public UK distance-learning OULAD data (2013–2014). **SHAP, resource recommendations, and chatbot features are NOT implemented in this phase.** Do **not** claim production/college-deployment readiness from benchmark scores alone.",
        "",
        "---",
        "",
        "## 1. Evaluation Cohorts & Class Distributions",
        "",
        "- **Cohort A (`all_enrollments`):** Retains all `32,593` enrollments (reference experiment).",
        "- **Cohort B (`active_at_cutoff`):** Retains enrollments where `date_unregistration` is `NaN` OR `date_unregistration > cutoff_day`. `date_unregistration` is used **only** for cohort eligibility and immediately dropped (never a predictor). The `93` `Withdrawn` rows missing `date_unregistration` in raw data are retained in Cohort B rather than dropping them via the future target label.",
        "",
        "| Cutoff | Cohort | Rows | Excl. Already Unreg | Null-Unreg Withdrawn Kept | Distinction | Pass | Fail | Withdrawn | At-Risk Rate |",
        "| :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for cs in cohort_summaries:
        fr = cs["final_result_distribution"]
        lines.append(
            f"| Day {cs['cutoff_day']} | `{cs['cohort']}` | {cs['cohort_rows']:,} | "
            f"{cs['excluded_already_unregistered']:,} | {cs['null_unregistration_withdrawn_retained']} | "
            f"{fr.get('Distinction', 0):,} | {fr.get('Pass', 0):,} | {fr.get('Fail', 0):,} | {fr.get('Withdrawn', 0):,} | "
            f"{cs['binary_at_risk_rate']*100:.2f}% |"
        )

    lines.extend(
        [
            "",
            "## 2. Verified Feature Set & Leakage Controls",
            "",
            f"- **Predictor count:** `{len(feature_info['all_features'])}` (`{len(feature_info['numeric_features'])}` numeric + `{len(feature_info['categorical_features'])}` categorical)",
            "- **Strictly excluded:** `id_student`, `code_module`, `code_presentation`, `final_result`, `target_binary_at_risk`, `split_group_holdout`, `split_group_kfold_5`, `split_temporal_strict`, `date_unregistration`, and any attendance-like field.",
            "- **Preprocessing fit scope:** `SimpleImputer`, `OneHotEncoder(handle_unknown='ignore')`, `StandardScaler` (linear only), and `TrainFoldPercentileClipper` (sensitivity) are inside `sklearn.pipeline.Pipeline`, fitted **strictly** on training splits/folds.",
            "- **Student-group isolation:** Verified `0` `id_student` overlap across every holdout, CV fold, and strict temporal train/test pair (`excluded_overlap = 1,962` rows isolated from temporal test).",
            "",
            "## 3. Binary Academic Risk Results (Cohort B — Active at Cutoff, Group Holdout + Dev CV)",
            "",
            "Primary focus: **PR-AUC** and **At-Risk Recall** alongside **Precision** (not accuracy alone).",
            "",
            "| Cutoff | Model | PR-AUC | ROC-AUC | At-Risk Recall | Precision | F1 | Bal. Acc | Acc | CV PR-AUC (mean±std) |",
            "| :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |",
        ]
    )
    b_hold = bin_df[(bin_df["cohort"] == "active_at_cutoff") & (bin_df["split"] == "group_holdout")]
    for _, r in b_hold.sort_values(["cutoff_day", "pr_auc"], ascending=[True, False]).iterrows():
        lines.append(
            f"| Day {int(r['cutoff_day'])} | `{r['model']}` | {r['pr_auc']:.4f} | {r['roc_auc']:.4f} | "
            f"{r['at_risk_recall']:.4f} | {r['precision']:.4f} | {r['f1']:.4f} | {r['balanced_accuracy']:.4f} | "
            f"{r['accuracy']:.4f} | {r['cv_pr_auc_mean']:.4f} ± {r['cv_pr_auc_std']:.4f} |"
        )

    lines.extend(
        [
            "",
            "## 4. Binary Risk — Cohort A (All Enrollments) Reference & Strict Temporal Split (Cohort B)",
            "",
            "### Temporal Generalization (Cohort B: Train `2013B/J` → Unseen-Student Test `2014B/J`)",
            "",
            "| Cutoff | Model | Train | Test | PR-AUC | ROC-AUC | At-Risk Recall | Precision | F1 | Bal. Acc |",
            "| :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    b_temp = bin_df[(bin_df["cohort"] == "active_at_cutoff") & (bin_df["split"] == "temporal_strict")]
    for _, r in b_temp.sort_values(["cutoff_day", "pr_auc"], ascending=[True, False]).iterrows():
        lines.append(
            f"| Day {int(r['cutoff_day'])} | `{r['model']}` | {int(r['train_rows']):,} | {int(r['test_rows']):,} | "
            f"{r['pr_auc']:.4f} | {r['roc_auc']:.4f} | {r['at_risk_recall']:.4f} | {r['precision']:.4f} | "
            f"{r['f1']:.4f} | {r['balanced_accuracy']:.4f} |"
        )

    lines.extend(
        [
            "",
            "## 5. Four-Class Outcome Results (`final_result`: Cohort B, Group Holdout + Dev CV)",
            "",
            "| Cutoff | Model | Macro F1 | Bal. Acc | Macro Prec | Macro Rec | Log Loss | Acc | CV Macro F1 (mean±std) |",
            "| :---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :---: |",
        ]
    )
    m_hold = mul_df[(mul_df["cohort"] == "active_at_cutoff") & (mul_df["split"] == "group_holdout")]
    for _, r in m_hold.sort_values(["cutoff_day", "macro_f1"], ascending=[True, False]).iterrows():
        ll = f"{r['multiclass_log_loss']:.4f}" if pd.notna(r["multiclass_log_loss"]) else "—"
        lines.append(
            f"| Day {int(r['cutoff_day'])} | `{r['model']}` | {r['macro_f1']:.4f} | {r['balanced_accuracy']:.4f} | "
            f"{r['macro_precision']:.4f} | {r['macro_recall']:.4f} | {ll} | {r['accuracy']:.4f} | "
            f"{r['cv_macro_f1_mean']:.4f} ± {r['cv_macro_f1_std']:.4f} |"
        )

    lines.extend(
        [
            "",
            "## 6. Selected Baseline Models (Chosen Strictly by Dev CV, NOT Test Set)",
            "",
            "| Task | Cutoff | Selected Model | Selection Metric (Dev CV) | Holdout Score | Temporal Score | Artifact |",
            "| :--- | :---: | :--- | :---: | :---: | :---: | :--- |",
        ]
    )
    for bm in best_models_meta:
        lines.append(
            f"| `{bm['task']}` | Day {bm['cutoff_day']} | `{bm['selected_model']}` | "
            f"{bm['selection_metric']}={bm['cv_score']:.4f} | {bm['holdout_score']:.4f} | "
            f"{bm['temporal_score']:.4f} | `{bm['artifact_file']}` |"
        )

    lines.extend(
        [
            "",
            "## 7. Controlled Sensitivity Experiments (Cohort B, Group Holdout — One Factor at a Time)",
            "",
            "| Cutoff | Task | Model | Variant | Primary Metric* | At-Risk Recall | ROC-AUC | Log Loss |",
            "| :---: | :--- | :--- | :--- | ---: | ---: | ---: | ---: |",
        ]
    )
    if not sens_df.empty:
        for _, r in sens_df.iterrows():
            prim = r["pr_auc"] if r["task"] == "binary" else r["f1_or_macro_f1"]
            rec = f"{r['at_risk_recall']:.4f}" if r["at_risk_recall"] != "" else "—"
            roc = f"{r['roc_auc']:.4f}" if r["roc_auc"] != "" else "—"
            ll = f"{r['log_loss']:.4f}" if r["log_loss"] != "" else "—"
            lines.append(
                f"| Day {int(r['cutoff_day'])} | `{r['task']}` | `{r['model']}` | `{r['variant']}` | "
                f"{float(prim):.4f} | {rec} | {roc} | {ll} |"
            )
    lines.extend(
        [
            "",
            "`*` Primary metric in sensitivity table: `PR-AUC` for `binary`, `Macro F1` for `multiclass`.",
            "",
            "## 8. Limitations & Unresolved Issues",
            "",
            "- Cohort B retains `93` `Withdrawn` rows missing `date_unregistration` to avoid target-based filtering.",
            "- `code_module` and `code_presentation` are excluded per leakage-safety spec; note that `module_presentation_length` and `assess_due_count_by_cutoff` remain as calendar-known context.",
            "- `GGG` presentations have `0.0%` non-exam assessment weights (`assess_weighted_score_pct = NaN`); `assess_mean_score` handles `GGG` cleanly.",
            "- No hyperparameter tuning, probability calibration, or SHAP explanations were performed yet.",
            "- OULAD represents UK online university courses (2013–2014) — results do **not** validate predictive accuracy on a different institution or classroom-attendance context.",
            "",
            "See CSV/JSON artifacts in `reports/oulad_modeling/` (including Cohort A full tables, per-class metrics, and all confusion matrices).",
        ]
    )
    return "\n".join(lines) + "\n"


def run_all_baselines(config: ModelingConfig | None = None) -> dict[str, Any]:
    cfg = config or ModelingConfig()
    cfg.model_dir.mkdir(parents=True, exist_ok=True)
    cfg.report_dir.mkdir(parents=True, exist_ok=True)
    cm_dir = cfg.report_dir / "confusion_matrices"
    cm_dir.mkdir(parents=True, exist_ok=True)

    reg_df = load_registration_eligibility(cfg.raw_registration_path)

    cohort_summaries: list[dict[str, Any]] = []
    multiclass_rows: list[dict[str, Any]] = []
    binary_rows: list[dict[str, Any]] = []
    classification_reports: dict[str, Any] = {}
    best_models_meta: list[dict[str, Any]] = []
    feature_info: dict[str, Any] = {}

    for t in cfg.cutoff_days:
        raw_df = load_cutoff_dataset(cfg.processed_dir, t)
        for cohort in ("all_enrollments", "active_at_cutoff"):
            cohort_df, csum = filter_cohort(raw_df, reg_df, cutoff_day=t, cohort=cohort)
            cohort_summaries.append(csum)
            all_cols, num_cols, cat_cols = select_verified_features(cohort_df)
            if not feature_info:
                feature_info = {
                    "all_features": all_cols,
                    "numeric_features": num_cols,
                    "categorical_features": cat_cols,
                }

            hold_tr = cohort_df[cohort_df["split_group_holdout"] == "train"]
            hold_te = cohort_df[cohort_df["split_group_holdout"] == "test"]
            hold_info = verify_no_student_overlap(hold_tr, hold_te, f"holdout_{cohort}_d{t}")

            temp_tr = cohort_df[cohort_df["split_temporal_strict"] == "train"]
            temp_te = cohort_df[cohort_df["split_temporal_strict"] == "test"]
            temp_info = verify_no_student_overlap(temp_tr, temp_te, f"temporal_{cohort}_d{t}")

            for task in ("multiclass", "binary"):
                cv_key = "cv_macro_f1_mean" if task == "multiclass" else "cv_pr_auc_mean"
                primary_key = "macro_f1" if task == "multiclass" else "pr_auc"

                best_cv_score = -1.0
                best_bundle: dict[str, Any] | None = None

                for mname in cfg.model_names:
                    logger.info("Running day=%d cohort=%s task=%s model=%s", t, cohort, task, mname)
                    # 1. Student-group CV strictly inside dev train partition
                    cv_stats = _run_group_cv(
                        model_name=mname,
                        task=task,
                        dev_df=hold_tr,
                        numeric_cols=num_cols,
                        categorical_cols=cat_cols,
                        n_splits=cfg.n_cv_folds,
                        random_seed=cfg.random_seed,
                    )
                    # 2. Fit on hold_tr, evaluate once on hold_te
                    fitted_pipe, hold_metrics = _evaluate_fit_predict(
                        model_name=mname,
                        task=task,
                        train_df=hold_tr,
                        test_df=hold_te,
                        numeric_cols=num_cols,
                        categorical_cols=cat_cols,
                        random_seed=cfg.random_seed,
                    )
                    # 3. Strict temporal generalization (2013B/J -> 2014B/J unseen students)
                    _, temp_metrics = _evaluate_fit_predict(
                        model_name=mname,
                        task=task,
                        train_df=temp_tr,
                        test_df=temp_te,
                        numeric_cols=num_cols,
                        categorical_cols=cat_cols,
                        random_seed=cfg.random_seed,
                    )

                    row_hold = _flatten_result_row(t, cohort, task, "group_holdout", mname, hold_metrics, cv_stats, hold_info)
                    row_temp = _flatten_result_row(t, cohort, task, "temporal_strict", mname, temp_metrics, None, temp_info)
                    if task == "multiclass":
                        multiclass_rows.extend([row_hold, row_temp])
                    else:
                        binary_rows.extend([row_hold, row_temp])

                    rep_key = f"day_{t}__{cohort}__{task}__{mname}"
                    classification_reports[rep_key] = {
                        "group_holdout": hold_metrics,
                        "temporal_strict": temp_metrics,
                        "dev_cv": cv_stats,
                    }

                    # Save confusion matrices for Cohort B holdout & temporal
                    if cohort == "active_at_cutoff":
                        _save_confusion_matrix_csv(
                            hold_metrics["confusion_matrix"],
                            cm_dir / f"cm_{task}_day{t}_{mname}_holdout.csv",
                        )
                        if mname in {"logistic_regression", "hist_gradient_boosting", "xgboost"}:
                            _save_confusion_matrix_csv(
                                temp_metrics["confusion_matrix"],
                                cm_dir / f"cm_{task}_day{t}_{mname}_temporal.csv",
                            )

                    # Track best model STRICTLY from dev CV (never holdout test or dummy)
                    if cohort == "active_at_cutoff" and mname != "dummy_stratified":
                        cv_val = cv_stats.get(cv_key)
                        if cv_val is not None and cv_val > best_cv_score:
                            best_cv_score = cv_val
                            best_bundle = {
                                "model_name": mname,
                                "pipe": fitted_pipe,
                                "cv_score": cv_val,
                                "holdout_score": hold_metrics[primary_key],
                                "temporal_score": temp_metrics[primary_key],
                                "selection_metric": cv_key,
                            }

                if cohort == "active_at_cutoff" and best_bundle is not None:
                    art_name = f"{task}_day_{t}_{best_bundle['model_name']}.joblib"
                    joblib.dump(best_bundle["pipe"], cfg.model_dir / art_name)
                    best_models_meta.append(
                        {
                            "task": task,
                            "cutoff_day": t,
                            "cohort": cohort,
                            "selected_model": best_bundle["model_name"],
                            "selection_metric": best_bundle["selection_metric"],
                            "cv_score": best_bundle["cv_score"],
                            "holdout_score": best_bundle["holdout_score"],
                            "temporal_score": best_bundle["temporal_score"],
                            "artifact_file": art_name,
                        }
                    )

    # Controlled sensitivity experiments (Cohort B, group holdout)
    logger.info("Running controlled sensitivity experiments...")
    sensitivity_rows = run_sensitivity_experiments(cfg, reg_df)

    # Write CSV / JSON reports
    pd.DataFrame(multiclass_rows).to_csv(cfg.report_dir / "multiclass_results.csv", index=False)
    pd.DataFrame(binary_rows).to_csv(cfg.report_dir / "binary_risk_results.csv", index=False)

    # Combined concise baseline summary CSV
    combined_rows = []
    for r in binary_rows:
        combined_rows.append(
            {
                "cutoff_day": r["cutoff_day"],
                "cohort": r["cohort"],
                "task": "binary",
                "split": r["split"],
                "model": r["model"],
                "primary_metric_name": "pr_auc",
                "primary_metric": r["pr_auc"],
                "secondary_metric_name": "at_risk_recall",
                "secondary_metric": r["at_risk_recall"],
                "balanced_accuracy": r["balanced_accuracy"],
                "accuracy": r["accuracy"],
            }
        )
    for r in multiclass_rows:
        combined_rows.append(
            {
                "cutoff_day": r["cutoff_day"],
                "cohort": r["cohort"],
                "task": "multiclass",
                "split": r["split"],
                "model": r["model"],
                "primary_metric_name": "macro_f1",
                "primary_metric": r["macro_f1"],
                "secondary_metric_name": "balanced_accuracy",
                "secondary_metric": r["balanced_accuracy"],
                "balanced_accuracy": r["balanced_accuracy"],
                "accuracy": r["accuracy"],
            }
        )
    pd.DataFrame(combined_rows).to_csv(cfg.report_dir / "baseline_results.csv", index=False)
    pd.DataFrame(sensitivity_rows).to_csv(cfg.report_dir / "sensitivity_analysis.csv", index=False)

    with (cfg.report_dir / "classification_reports.json").open("w", encoding="utf-8") as f:
        json.dump(classification_reports, f, indent=2)
    with (cfg.report_dir / "cohort_summary.json").open("w", encoding="utf-8") as f:
        json.dump(cohort_summaries, f, indent=2)

    # Save reproducible model metadata under backend/models/oulad/
    model_cfg_payload = {
        "random_seed": cfg.random_seed,
        "n_cv_folds": cfg.n_cv_folds,
        "cutoff_days": list(cfg.cutoff_days),
        "multiclass_label_encoding": LABEL_TO_INT,
        "binary_risk_definition": {"0": "Pass or Distinction", "1": "Fail or Withdrawn"},
        "models": {
            m: {
                "binary": get_model_hyperparameters(m, "binary", cfg.random_seed),
                "multiclass": get_model_hyperparameters(m, "multiclass", cfg.random_seed),
            }
            for m in cfg.model_names
        },
        "package_versions": {
            "python": platform.python_version(),
            "scikit_learn": sklearn.__version__,
            "xgboost": xgboost.__version__,
            "pandas": pd.__version__,
            "numpy": np.__version__,
        },
    }
    with (cfg.model_dir / "feature_metadata.json").open("w", encoding="utf-8") as f:
        json.dump(feature_info, f, indent=2)
    with (cfg.model_dir / "model_config.json").open("w", encoding="utf-8") as f:
        json.dump(model_cfg_payload, f, indent=2)
    with (cfg.model_dir / "evaluation_metadata.json").open("w", encoding="utf-8") as f:
        json.dump(
            {
                "generated_at_utc": datetime.now(timezone.utc).isoformat(),
                "selected_models_by_dev_cv": best_models_meta,
                "split_note": "Primary selection strictly from 5-fold GroupKFold CV inside dev train partition (id_student grouped).",
            },
            f,
            indent=2,
        )

    report_md = _render_modeling_report(
        config=cfg,
        cohort_summaries=cohort_summaries,
        binary_rows=binary_rows,
        multi_rows=multiclass_rows,
        sensitivity_rows=sensitivity_rows,
        best_models_meta=best_models_meta,
        feature_info=feature_info,
    )
    with (cfg.report_dir / "modeling_report.md").open("w", encoding="utf-8") as f:
        f.write(report_md)

    logger.info("All baseline & sensitivity experiments finished. Reports in %s", cfg.report_dir)
    return {
        "best_models": best_models_meta,
        "multiclass_rows": len(multiclass_rows),
        "binary_rows": len(binary_rows),
        "sensitivity_rows": len(sensitivity_rows),
    }

