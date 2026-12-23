"""Faculty-readable explanation layer converting verified SHAP contributions to cautious prose.

IMPORTANT:
- Strictly non-causal wording (model contribution / association, NEVER causal claims).
- Never mentions conceptual, formula, or calculation mistakes (unsupported by OULAD).
- Handles missing values transparently.
- Generates zero unsupported learning-resource recommendations.
"""

from __future__ import annotations

import math
from typing import Any

FEATURE_DESCRIPTIONS: dict[str, str] = {
    "assess_mean_score": "average non-exam assessment score",
    "assess_min_score": "lowest non-exam assessment score",
    "assess_max_score": "highest non-exam assessment score",
    "assess_latest_score": "most recent non-exam assessment score",
    "assess_weighted_score_pct": "weighted non-exam assessment score",
    "assess_score_std": "variability across assessment scores",
    "assess_submitted_count": "number of assessments submitted by cutoff",
    "assess_scored_count": "number of scored assessments by cutoff",
    "assess_banked_count": "number of prior-attempt banked assessments",
    "assess_due_submitted_count": "number of due assessments submitted by cutoff",
    "assess_due_count_by_cutoff": "number of assessments due by cutoff",
    "assess_completion_ratio": "assessment completion ratio for items due by cutoff",
    "assess_late_submitted_count": "number of late assessment submissions",
    "assess_avg_days_early_or_late": "average submission timing relative to due dates (days)",
    "assess_latest_submit_day": "day of most recent assessment submission",
    "has_assessment_submission": "whether any assessment was submitted by cutoff",
    "vle_total_clicks": "total online VLE clicks by cutoff",
    "vle_active_days": "number of active online learning days by cutoff",
    "vle_distinct_resources": "number of distinct VLE materials accessed",
    "vle_distinct_activity_types": "variety of VLE activity types accessed",
    "vle_pre_course_clicks": "pre-course VLE clicks (before day 0)",
    "vle_recent_clicks_14d": "recent 14-day online VLE clicks",
    "vle_recent_active_days_14d": "active online learning days in the past 14 days",
    "vle_first_click_day": "first day of online VLE activity",
    "vle_last_click_day": "most recent day of online VLE activity",
    "vle_days_since_last_click": "days elapsed since last online VLE activity",
    "has_vle_activity": "whether any VLE activity was observed by cutoff",
    "date_registration": "course registration timing (days relative to start)",
    "num_of_prev_attempts": "number of previous module attempts",
    "studied_credits": "total currently studied credits",
    "module_presentation_length": "scheduled module presentation length (days)",
    "gender": "recorded gender attribute",
    "region": "geographic region attribute",
    "highest_education": "highest prior education level",
    "imd_band": "deprivation index band (IMD)",
    "age_band": "age band",
    "disability": "declared disability status",
}


def _friendly_feature_label(feature: str) -> str:
    if feature in FEATURE_DESCRIPTIONS:
        return FEATURE_DESCRIPTIONS[feature]
    if feature.startswith("vle_clicks_"):
        act = feature.replace("vle_clicks_", "").replace("_", " ")
        return f"online VLE clicks on '{act}' materials"
    return feature.replace("_", " ")


def _is_missing(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, (float,)) and math.isnan(val):
        return True
    if isinstance(val, str) and val.strip() == "":
        return True
    return False


def format_factor_statement(
    feature: str,
    observed_value: Any,
    shap_value: float,
    output_unit: str,
    target_label: str = "at-risk",
) -> str:
    """Create one cautious, non-causal, model-grounded sentence for a single feature."""
    label = _friendly_feature_label(feature)
    direction = "increased" if shap_value > 0 else "decreased"
    signed = f"{shap_value:+.4f}"

    if _is_missing(observed_value):
        return (
            f"The missing value for {label} (imputed using the training-set statistic) "
            f"{direction} the model's {target_label} estimate (SHAP {signed} {output_unit})."
        )

    if isinstance(observed_value, float):
        val_txt = f"{observed_value:.2f}"
    else:
        val_txt = str(observed_value)

    return (
        f"The observed {label} ({val_txt}) {direction} the model's "
        f"{target_label} estimate (SHAP {signed} {output_unit})."
    )


def generate_faculty_narrative(
    enrollment_ref: str,
    cutoff_day: int,
    predicted_label: str,
    predicted_prob: float,
    baseline_prob: float,
    top_risk_factors: list[dict[str, Any]],
    top_protective_factors: list[dict[str, Any]],
    output_unit: str,
    target_label: str = "at-risk",
    missing_features_note: list[str] | None = None,
) -> dict[str, Any]:
    """Build a structured, non-causal, faculty-readable explanation dictionary."""
    summary_line = (
        f"[{enrollment_ref}, Day {cutoff_day}] Predicted outcome: {predicted_label} "
        f"(model {target_label} probability: {predicted_prob * 100:.1f}%, "
        f"training baseline: {baseline_prob * 100:.1f}%)."
    )

    increasing_statements = [
        format_factor_statement(
            f["feature"], f.get("raw_value"), float(f["shap_value"]), output_unit, target_label
        )
        for f in top_risk_factors
    ]
    decreasing_statements = [
        format_factor_statement(
            f["feature"], f.get("raw_value"), float(f["shap_value"]), output_unit, target_label
        )
        for f in top_protective_factors
    ]

    caveats = [
        "SHAP values describe how features contributed to this statistical model's output; they do NOT establish causal effects.",
        "OULAD does not capture question text, student answers, or error types; these explanations cannot diagnose conceptual, formula, or calculation mistakes.",
        "VLE click counts reflect online platform engagement, not classroom attendance.",
    ]
    if missing_features_note:
        caveats.append(
            f"Missing input field(s) handled via training-set imputation: {', '.join(missing_features_note)}."
        )

    return {
        "enrollment_ref": enrollment_ref,
        "cutoff_day": cutoff_day,
        "summary": summary_line,
        "factors_increasing_target": increasing_statements,
        "factors_decreasing_target": decreasing_statements,
        "caveats": caveats,
    }

