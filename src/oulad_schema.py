"""Controlled mapping between human-readable UI/Excel fields and the 57-feature OULAD model schema.

All categories, ranges, and feature names are verified directly against the saved
scikit-learn pipelines in `backend/models/oulad/` and `feature_metadata.json`.
No classroom attendance, topic-error, or misconception fields exist in OULAD.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Literal

CHECKPOINT_DAYS: tuple[int, ...] = (28, 60, 90, 120)

BINARY_CLASS_LABELS: dict[int, str] = {
    0: "Not At Risk",
    1: "At Risk",
}

MULTICLASS_CLASS_LABELS: dict[int, str] = {
    0: "Distinction",
    1: "Pass",
    2: "Fail",
    3: "Withdrawn",
}

# Verified directly from saved pipeline OneHotEncoder.categories_
CATEGORICAL_ALLOWED_VALUES: dict[str, tuple[str, ...]] = {
    "gender": ("F", "M"),
    "region": (
        "East Anglian Region",
        "East Midlands Region",
        "Ireland",
        "London Region",
        "North Region",
        "North Western Region",
        "Scotland",
        "South East Region",
        "South Region",
        "South West Region",
        "Wales",
        "West Midlands Region",
        "Yorkshire Region",
    ),
    "highest_education": (
        "A Level or Equivalent",
        "HE Qualification",
        "Lower Than A Level",
        "No Formal quals",
        "Post Graduate Qualification",
    ),
    "imd_band": (
        "0-10%",
        "10-20%",
        "20-30%",
        "30-40%",
        "40-50%",
        "50-60%",
        "60-70%",
        "70-80%",
        "80-90%",
        "90-100%",
    ),
    "age_band": ("0-35", "35-55", "55<="),
    "disability": ("N", "Y"),
}

GRANULAR_VLE_ACTIVITY_COLUMNS: tuple[str, ...] = (
    "vle_clicks_dataplus",
    "vle_clicks_dualpane",
    "vle_clicks_externalquiz",
    "vle_clicks_folder",
    "vle_clicks_forumng",
    "vle_clicks_glossary",
    "vle_clicks_homepage",
    "vle_clicks_htmlactivity",
    "vle_clicks_oucollaborate",
    "vle_clicks_oucontent",
    "vle_clicks_ouelluminate",
    "vle_clicks_ouwiki",
    "vle_clicks_page",
    "vle_clicks_questionnaire",
    "vle_clicks_quiz",
    "vle_clicks_repeatactivity",
    "vle_clicks_resource",
    "vle_clicks_sharedsubpage",
    "vle_clicks_subpage",
    "vle_clicks_url",
)

STUDENT_REF_COLUMN = "Student ID"
EXAMPLE_REF_PREFIX = "EXAMPLE-"


@dataclass(frozen=True)
class FieldSpec:
    model_feature: str
    excel_header: str
    section: Literal["background", "assessment", "vle"]
    kind: Literal["categorical", "integer", "number"]
    required: bool
    description: str
    min_value: float | None = None
    max_value: float | None = None
    allowed_values: tuple[str, ...] | None = None
    cutoff_bounded: bool = False  # If True, value must be <= selected checkpoint day
    example_value: str | int | float | None = None
    is_primary: bool = False
    aliases: tuple[str, ...] = ()


# Clean, faculty-enterable core columns mapped to all 33 non-derived, non-plugin model inputs.
# Primary 10 fields appear directly in the simplified Individual Prediction form;
# the remaining 23 fields appear under "Advanced Details" (and stay available in the Excel template).
CORE_FIELD_SPECS: tuple[FieldSpec, ...] = (
    # --- Student Information (3 primary + 7 optional advanced) ---
    FieldSpec(
        "age_band",
        "Age Group",
        "background",
        "categorical",
        False,
        "Student's age range at the start of the course.",
        allowed_values=CATEGORICAL_ALLOWED_VALUES["age_band"],
        example_value="0-35",
        is_primary=True,
        aliases=("Age Band",),
    ),
    FieldSpec(
        "num_of_prev_attempts",
        "Previous Attempts",
        "background",
        "integer",
        True,
        "How many times the student attempted this course previously (enter 0 if first time).",
        min_value=0,
        max_value=10,
        example_value=0,
        is_primary=True,
    ),
    FieldSpec(
        "studied_credits",
        "Credits Enrolled",
        "background",
        "number",
        True,
        "Total course credits the student is currently taking this term.",
        min_value=1,
        max_value=1000,
        example_value=60,
        is_primary=True,
        aliases=("Studied Credits",),
    ),
    FieldSpec(
        "gender",
        "Gender",
        "background",
        "categorical",
        False,
        "Optional demographic detail recorded at registration (F or M).",
        allowed_values=CATEGORICAL_ALLOWED_VALUES["gender"],
        example_value="F",
    ),
    FieldSpec(
        "highest_education",
        "Highest Education",
        "background",
        "categorical",
        False,
        "Highest prior qualification completed before starting the course.",
        allowed_values=CATEGORICAL_ALLOWED_VALUES["highest_education"],
        example_value="A Level or Equivalent",
    ),
    FieldSpec(
        "imd_band",
        "Socioeconomic Band (IMD)",
        "background",
        "categorical",
        False,
        "Optional UK Index of Multiple Deprivation band. Leave blank if unavailable.",
        allowed_values=CATEGORICAL_ALLOWED_VALUES["imd_band"],
        example_value="40-50%",
        aliases=("IMD Band",),
    ),
    FieldSpec(
        "region",
        "Region",
        "background",
        "categorical",
        False,
        "Optional geographic region (UK/Ireland). Leave blank if unavailable.",
        allowed_values=CATEGORICAL_ALLOWED_VALUES["region"],
        example_value="Scotland",
    ),
    FieldSpec(
        "disability",
        "Disability Status",
        "background",
        "categorical",
        False,
        "Optional declared disability status (Y or N). Leave blank if unavailable.",
        allowed_values=CATEGORICAL_ALLOWED_VALUES["disability"],
        example_value="N",
    ),
    FieldSpec(
        "module_presentation_length",
        "Course Length (Days)",
        "background",
        "integer",
        False,
        "Total scheduled length of the course in days. Leave blank if unknown.",
        min_value=30,
        max_value=500,
        example_value=262,
    ),
    FieldSpec(
        "date_registration",
        "Registration Day",
        "background",
        "number",
        False,
        "Days relative to course start (0 = start day; negative = registered before start).",
        min_value=-400,
        max_value=120,
        cutoff_bounded=True,
        example_value=-45,
        aliases=("Registration Day (Relative to Start)",),
    ),
    # --- Academic Performance (4 primary + 10 optional advanced) ---
    FieldSpec(
        "assess_due_count_by_cutoff",
        "Assessments Due",
        "assessment",
        "integer",
        True,
        "Number of assignments or tests due on or before the selected checkpoint day.",
        min_value=0,
        max_value=50,
        example_value=2,
        is_primary=True,
        aliases=("Assessments Due by Checkpoint",),
    ),
    FieldSpec(
        "assess_submitted_count",
        "Assessments Submitted",
        "assessment",
        "integer",
        True,
        "Number of assignments or tests submitted by the selected checkpoint day (0 if none).",
        min_value=0,
        max_value=50,
        example_value=2,
        is_primary=True,
    ),
    FieldSpec(
        "assess_mean_score",
        "Average Assessment Score",
        "assessment",
        "number",
        False,
        "Average mark across graded assessments (0 to 100). Leave blank if none graded yet.",
        min_value=0,
        max_value=100,
        example_value=76.5,
        is_primary=True,
        aliases=("Mean Assessment Score (0-100)", "Mean Assessment Score"),
    ),
    FieldSpec(
        "assess_latest_score",
        "Latest Assessment Score",
        "assessment",
        "number",
        False,
        "Most recent assessment mark (0 to 100). Leave blank if none graded yet.",
        min_value=0,
        max_value=100,
        example_value=83,
        is_primary=True,
        aliases=("Latest Assessment Score (0-100)",),
    ),
    FieldSpec(
        "assess_scored_count",
        "Assessments Graded",
        "assessment",
        "integer",
        False,
        "Number of submitted assessments that have received a mark so far.",
        min_value=0,
        max_value=50,
        example_value=2,
        aliases=("Assessments Scored",),
    ),
    FieldSpec(
        "assess_banked_count",
        "Carried-Forward Assessments",
        "assessment",
        "integer",
        False,
        "Assessments credited from an earlier attempt (0 for most first-time students).",
        min_value=0,
        max_value=50,
        example_value=0,
        aliases=("Banked Assessments",),
    ),
    FieldSpec(
        "assess_due_submitted_count",
        "Due Assessments Completed",
        "assessment",
        "integer",
        False,
        "How many of the assessments due by this checkpoint were submitted.",
        min_value=0,
        max_value=50,
        example_value=2,
        aliases=("Due Assessments Submitted",),
    ),
    FieldSpec(
        "assess_late_submitted_count",
        "Late Submissions",
        "assessment",
        "integer",
        False,
        "How many due assessments were submitted after their deadline.",
        min_value=0,
        max_value=50,
        example_value=0,
        aliases=("Late Assessments Submitted",),
    ),
    FieldSpec(
        "assess_min_score",
        "Lowest Assessment Score",
        "assessment",
        "number",
        False,
        "Lowest graded assessment score so far (0 to 100).",
        min_value=0,
        max_value=100,
        example_value=70,
        aliases=("Minimum Assessment Score (0-100)",),
    ),
    FieldSpec(
        "assess_max_score",
        "Highest Assessment Score",
        "assessment",
        "number",
        False,
        "Highest graded assessment score so far (0 to 100).",
        min_value=0,
        max_value=100,
        example_value=83,
        aliases=("Maximum Assessment Score (0-100)",),
    ),
    FieldSpec(
        "assess_score_std",
        "Score Consistency (Std Dev)",
        "assessment",
        "number",
        False,
        "Spread across graded scores. Leave blank if fewer than two graded items.",
        min_value=0,
        max_value=100,
        example_value=9.19,
        aliases=("Assessment Score Std Dev",),
    ),
    FieldSpec(
        "assess_weighted_score_pct",
        "Weighted Assessment Score (%)",
        "assessment",
        "number",
        False,
        "Syllabus-weighted average mark (0 to 100). Leave blank if weights are unavailable.",
        min_value=0,
        max_value=100,
        example_value=77.8,
        aliases=("Weighted Assessment Score % (0-100)",),
    ),
    FieldSpec(
        "assess_latest_submit_day",
        "Latest Submission Day",
        "assessment",
        "number",
        False,
        "Course day of the latest submission (must not exceed the selected checkpoint).",
        min_value=-100,
        max_value=120,
        cutoff_bounded=True,
        example_value=49,
        aliases=("Latest Submission Day (Relative to Start)",),
    ),
    FieldSpec(
        "assess_avg_days_early_or_late",
        "Average Days Early or Late",
        "assessment",
        "number",
        False,
        "Average submission timing vs. due date (negative = early, 0 = on time, positive = late).",
        min_value=-365,
        max_value=120,
        example_value=-2.0,
        aliases=("Average Days Early/Late",),
    ),
    # --- Learning Activity (online platform only — NOT classroom attendance!) ---
    FieldSpec(
        "vle_total_clicks",
        "Total Learning Activities",
        "vle",
        "integer",
        False,
        "Total online course platform interactions up to the checkpoint. This is NOT classroom attendance.",
        min_value=0,
        max_value=100000,
        example_value=320,
        is_primary=True,
        aliases=("VLE Total Clicks",),
    ),
    FieldSpec(
        "vle_active_days",
        "Active Learning Days",
        "vle",
        "integer",
        False,
        "Number of separate days with online platform activity. NOT classroom attendance days.",
        min_value=0,
        max_value=200,
        example_value=18,
        is_primary=True,
        aliases=("VLE Active Days",),
    ),
    FieldSpec(
        "vle_recent_clicks_14d",
        "Recent Learning Activities",
        "vle",
        "integer",
        False,
        "Online platform interactions during the 14 days leading up to the checkpoint.",
        min_value=0,
        max_value=50000,
        example_value=55,
        is_primary=True,
        aliases=("VLE Recent Clicks (Last 14 Days)",),
    ),
    FieldSpec(
        "vle_distinct_resources",
        "Unique Resources Opened",
        "vle",
        "integer",
        False,
        "Number of different online course items or pages opened.",
        min_value=0,
        max_value=5000,
        example_value=28,
        aliases=("VLE Distinct Resources",),
    ),
    FieldSpec(
        "vle_distinct_activity_types",
        "Types of Online Activities",
        "vle",
        "integer",
        False,
        "Count of distinct online activity categories used (0 to 20).",
        min_value=0,
        max_value=20,
        example_value=7,
        aliases=("VLE Distinct Activity Types",),
    ),
    FieldSpec(
        "vle_pre_course_clicks",
        "Pre-Course Activities",
        "vle",
        "integer",
        False,
        "Online platform interactions recorded before the official start date.",
        min_value=0,
        max_value=50000,
        example_value=20,
        aliases=("VLE Pre-Course Clicks",),
    ),
    FieldSpec(
        "vle_recent_active_days_14d",
        "Recent Active Days (Last 14 Days)",
        "vle",
        "integer",
        False,
        "Separate active online days during the past 14 days (0 to 14).",
        min_value=0,
        max_value=14,
        example_value=5,
        aliases=("VLE Recent Active Days (Last 14 Days)",),
    ),
    FieldSpec(
        "vle_first_click_day",
        "First Activity Day",
        "vle",
        "number",
        False,
        "Course day of first online platform activity (negative = before course start).",
        min_value=-100,
        max_value=120,
        cutoff_bounded=True,
        example_value=-8,
        aliases=("VLE First Activity Day (Relative to Start)",),
    ),
    FieldSpec(
        "vle_last_click_day",
        "Last Activity Day",
        "vle",
        "number",
        False,
        "Course day of most recent online platform activity (must not exceed checkpoint).",
        min_value=-100,
        max_value=120,
        cutoff_bounded=True,
        example_value=57,
        aliases=("VLE Last Activity Day (Relative to Start)",),
    ),
)

CORE_SPEC_BY_FEATURE: dict[str, FieldSpec] = {s.model_feature: s for s in CORE_FIELD_SPECS}
CORE_SPEC_BY_HEADER: dict[str, FieldSpec] = {s.excel_header: s for s in CORE_FIELD_SPECS}
REQUIRED_EXCEL_HEADERS: tuple[str, ...] = (
    STUDENT_REF_COLUMN,
    *(s.excel_header for s in CORE_FIELD_SPECS if s.required),
)
CORE_VLE_FEATURES: frozenset[str] = frozenset(
    s.model_feature for s in CORE_FIELD_SPECS if s.section == "vle"
)
CORE_ASSESSMENT_FEATURES: frozenset[str] = frozenset(
    s.model_feature for s in CORE_FIELD_SPECS if s.section == "assessment"
)


def _normalize_header(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(text).strip().lower())


# Build case/punctuation-insensitive lookup accepting BOTH human-readable Excel headers
# AND internal model feature names (for advanced LMS CSV exports).
NORMALIZED_HEADER_TO_TARGET: dict[str, str] = {
    _normalize_header(STUDENT_REF_COLUMN): "__student_ref__",
    _normalize_header("Student Reference"): "__student_ref__",
    _normalize_header("student_id"): "__student_ref__",
    _normalize_header("student_ref"): "__student_ref__",
    _normalize_header("reference"): "__student_ref__",
}
for _spec in CORE_FIELD_SPECS:
    NORMALIZED_HEADER_TO_TARGET[_normalize_header(_spec.excel_header)] = _spec.model_feature
    NORMALIZED_HEADER_TO_TARGET[_normalize_header(_spec.model_feature)] = _spec.model_feature
    for _alias in _spec.aliases:
        NORMALIZED_HEADER_TO_TARGET[_normalize_header(_alias)] = _spec.model_feature

for _gcol in GRANULAR_VLE_ACTIVITY_COLUMNS:
    pretty = "VLE Clicks: " + _gcol.replace("vle_clicks_", "").replace("_", " ").title()
    NORMALIZED_HEADER_TO_TARGET[_normalize_header(pretty)] = _gcol
    NORMALIZED_HEADER_TO_TARGET[_normalize_header(_gcol)] = _gcol


def _is_blank(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, float) and math.isnan(val):
        return True
    if isinstance(val, str) and val.strip() == "":
        return True
    return False


def derive_and_assemble_features(
    core_values: dict[str, Any],
    checkpoint_day: int,
    all_model_features: list[str],
) -> tuple[dict[str, Any], list[str], list[str]]:
    """Build the exact 57-feature vector using verified preprocessing rules only.

    Returns (model_row, derived_features, missing_model_features).
    - NEVER fabricates unavailable VLE values from classroom attendance.
    - NEVER converts missing values to zero (except exact zero-submission / zero-click identities).
    - Leaves omitted granular `vle_clicks_*` and optional unknown values as None (NaN) for
      transparent median/most_frequent imputation inside the saved scikit-learn pipeline.
    """
    row: dict[str, Any] = {feat: None for feat in all_model_features}
    for k, v in core_values.items():
        if k in row and not _is_blank(v):
            row[k] = v

    derived: list[str] = []

    # 1. Exact assessment identities verified against backend/src/data/oulad/feature_engineering.py
    submitted = row.get("assess_submitted_count")
    if submitted is not None:
        sub_num = int(round(float(submitted)))
        row["has_assessment_submission"] = 1 if sub_num > 0 else 0
        derived.append("has_assessment_submission")
        if sub_num == 0:
            for zcol in (
                "assess_scored_count",
                "assess_banked_count",
                "assess_due_submitted_count",
                "assess_late_submitted_count",
            ):
                if _is_blank(row.get(zcol)):
                    row[zcol] = 0
                    derived.append(zcol)

    due_count = row.get("assess_due_count_by_cutoff")
    due_sub = row.get("assess_due_submitted_count")
    if due_count is not None and due_sub is not None and float(due_count) > 0:
        row["assess_completion_ratio"] = round(float(due_sub) / float(due_count), 6)
        derived.append("assess_completion_ratio")

    # 2. Exact VLE identities verified against backend/src/data/oulad/feature_engineering.py
    # Only applied when vle_total_clicks was genuinely provided (never when omitted!).
    total_clicks = row.get("vle_total_clicks")
    if total_clicks is not None:
        tc_num = int(round(float(total_clicks)))
        row["has_vle_activity"] = 1 if tc_num > 0 else 0
        derived.append("has_vle_activity")
        if tc_num == 0:
            for zcol in (
                "vle_active_days",
                "vle_distinct_resources",
                "vle_distinct_activity_types",
                "vle_pre_course_clicks",
                "vle_recent_clicks_14d",
                "vle_recent_active_days_14d",
            ):
                if _is_blank(row.get(zcol)):
                    row[zcol] = 0
                    derived.append(zcol)

    last_click = row.get("vle_last_click_day")
    if last_click is not None and float(last_click) <= float(checkpoint_day):
        row["vle_days_since_last_click"] = float(checkpoint_day) - float(last_click)
        derived.append("vle_days_since_last_click")

    missing = [f for f in all_model_features if _is_blank(row.get(f))]
    return row, derived, missing


def assess_data_completeness(
    core_values: dict[str, Any],
    missing_features: list[str],
) -> tuple[str, list[str]]:
    """Classify input completeness honestly without claiming OULAD equivalence when data is missing."""
    warnings: list[str] = []
    has_vle_total = not _is_blank(core_values.get("vle_total_clicks"))
    granular_provided = sum(
        1 for g in GRANULAR_VLE_ACTIVITY_COLUMNS if not _is_blank(core_values.get(g))
    )

    if not has_vle_total:
        warnings.append(
            "Online learning activity details were not provided. Missing information can affect prediction quality, and classroom attendance cannot replace online platform activity."
        )
        return "limited_missing_vle", warnings

    if _is_blank(core_values.get("assess_weighted_score_pct")) and not _is_blank(core_values.get("assess_submitted_count")) and float(core_values.get("assess_submitted_count", 0)) > 0:
        warnings.append(
            "Weighted assessment score was left blank; some assessment details were estimated from reference records, which can affect prediction quality."
        )

    if granular_provided == len(GRANULAR_VLE_ACTIVITY_COLUMNS) and len(missing_features) == 0:
        return "complete_oulad", warnings

    if granular_provided < len(GRANULAR_VLE_ACTIVITY_COLUMNS):
        missing_g = len(GRANULAR_VLE_ACTIVITY_COLUMNS) - granular_provided
        warnings.append(
            f"{missing_g} detailed online activity breakdown field(s) were not supplied, so this result is based on partial information rather than a complete record."
        )
    return "partial_core_oulad", warnings

