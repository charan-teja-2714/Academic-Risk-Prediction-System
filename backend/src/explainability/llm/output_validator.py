"""Deterministic schema, numeric, factual, output-space, and PII validation for LLM explanations."""

from __future__ import annotations

import json
import math
import re
from typing import Any, Iterable

from pydantic import ValidationError

from src.explainability.oulad.faculty_explanations import FEATURE_DESCRIPTIONS, _friendly_feature_label

from .schemas import (
    AudienceType,
    FacultyExplanationOutput,
    LlmShapPayload,
    LlmValidationResult,
    SENSITIVE_DEMOGRAPHIC_FEATURES,
    StudentExplanationOutput,
    ValidationIssue,
)

# Schema/metadata snake_case keys that may legitimately appear in text and are not features.
_META_SNAKE_ALLOWLIST: frozenset[str] = frozenset(
    {
        "output_space",
        "output_unit",
        "raw_margin",
        "log_odds",
        "cutoff_day",
        "enrollment_ref",
        "predicted_outcome",
        "predicted_probabilities",
        "predicted_at_risk_probability",
        "predicted_class_probability",
        "baseline_value",
        "actual_model_output",
        "reconstructed_output",
        "shap_value",
        "raw_value",
        "was_missing",
        "missing_features",
        "missing_features_count",
        "at_risk",
        "not_at_risk",
        "random_forest_balanced",
        "active_at_cutoff",
        "top_increasing_factors",
        "top_decreasing_factors",
        "class_explanations",
    }
)

_PROHIBITED_LEAK_TOKENS: tuple[str, ...] = (
    "id_student",
    "student_id",
    "student id",
    "student number",
    "student_number",
    "learner id",
    "learner_id",
    "user_id",
    "roll number",
    "date of birth",
    "home address",
    "code_module",
    "code_presentation",
    "date_unregistration",
    "final_result",
)

_FEATURE_LIKE_SNAKE_RE = re.compile(
    r"\b(?:(?:vle|assess|exam|quiz|grade|score|gpa|attend|attendance|homework|assignment|midterm|lms|topic|lecture)_[a-z0-9_]+"
    r"|[a-z][a-z0-9]*_(?:clicks|score|ratio|count|pct|band|rate|attendance|grade|gpa|exam|avg|mean|std|min|max|hours|minutes|days))\b",
    re.IGNORECASE,
)
_BACKTICK_SNAKE_RE = re.compile(r"`([a-z][a-z0-9]*(?:_[a-z0-9]+)+)`")

_SHAP_NUM_RE = re.compile(
    r"\bSHAP(?:\s+(?:value|contribution|impact|score))?\s*(?:is|of|was|:|=|\()?[\s]*([+-]?\d+(?:\.\d+)?)",
    re.IGNORECASE,
)
_PCT_RE = re.compile(r"(?<![A-Za-z0-9\-])(\d+(?:\.\d+)?)\s*%")
_RANGE_PCT_RE = re.compile(r"\b(\d+)\s*[-–]\s*(\d+)\s*%")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"\b(?:\+?\d{1,3}[-.\s]?)?(?:\(\d{3}\)|\d{3})[-.\s]\d{3}[-.\s]\d{4}\b")

_CAUSAL_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bcaused\s+by\b", "causal claim ('caused by')"),
    (r"\bdirectly\s+caus(?:es|ed|ing)\b", "causal claim ('directly causes')"),
    (r"\bcaus(?:es|ed|ing)\s+(?:high|higher|increased|academic)?\s*risk\b", "causal claim ('causes risk')"),
    (r"\bcaus(?:es|ing)\s+(?:you|the\s+student)\s+to\s+(?:fail|withdraw)\b", "causal claim ('causing failure/withdrawal')"),
    (r"\bbecause\s+of\s+(?:your|their|his|her)\b", "causal claim ('because of your/their')"),
    (r"\bas\s+a\s+result\s+of\s+(?:your|their|low|missing)\b", "causal claim ('as a result of')"),
    (r"\bis\s+the\s+reason\s+(?:you|the\s+student)\b", "causal claim ('is the reason you/the student')"),
    (r"\bleads?\s+directly\s+to\b", "causal claim ('leads directly to')"),
    (r"\bproves\s+(?:that|you\s+will)\b", "causal/certainty claim ('proves')"),
    (r"\bguarantee[sd]?\b", "certainty claim ('guarantee')"),
    (r"\bwill\s+(?:definitely|certainly)\b", "certainty claim ('will definitely/certainly')"),
    (r"\bresulted\s+in\s+(?:the\s+)?(?:failure|withdrawal|failing|withdrawing|risk)\b", "causal claim ('resulted in failure/withdrawal')"),
)
_UNSUPPORTED_PLAIN_ENGLISH_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\black\s+of\s+motivation\b", "unsupported plain-English claim ('lack of motivation')"),
    (r"\bunmotivated\b", "unsupported plain-English claim ('unmotivated')"),
    (r"\blazy\b", "unsupported plain-English judgment ('lazy')"),
    (r"\bdid(?:n't|\s+not)\s+study\b", "unsupported plain-English claim ('did not study')"),
    (r"\bmental\s+health\b", "unsupported personal inference ('mental health')"),
    (r"\bfamily\s+(?:issues|problems|hardship)\b", "unsupported personal inference ('family issues')"),
    (r"\bfinancial\s+(?:hardship|problems|struggles)\b", "unsupported personal inference ('financial hardship')"),
    (r"\bmissed\s+office\s+hours\b", "unsupported plain-English claim ('missed office hours')"),
    (r"\bpoor\s+note[- ]taking\b", "unsupported plain-English claim ('poor note-taking')"),
    (r"\bfailed\s+the\s+final\s+exam\b", "unsupported exam-outcome claim ('failed the final exam')"),
)
_MISSING_AS_ZERO_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bmissing\b[^.;\n]{0,45}\b(?:treated|interpreted|counted|assumed|imputed|read)\s+as\s+(?:zero|0)\b", "missing value interpreted as zero"),
    (r"\bmissing\b[^.;\n]{0,35}\bequals?\s+(?:zero|0)\b", "missing value equated to zero"),
    (r"\bmissing\s+value\s+of\s+(?:zero|0)\b", "missing value described as 0"),
)
_CONTRADICTORY_REC_HIGH_RISK_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bno\s+(?:intervention|action|follow[- ]?up|support|check[- ]?in)\s+(?:is\s+)?(?:needed|necessary|required)\b", "contradictory recommendation for at-risk prediction"),
    (r"\bignore\s+(?:this|the)\s+(?:alert|warning|prediction|risk)\b", "contradictory recommendation ('ignore alert')"),
)
_ALWAYS_BAD_REC_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bskip\s+(?:the\s+)?(?:next|upcoming)\s+(?:assessment|assignment|deadline|exam)\b", "harmful/contradictory recommendation ('skip assessment')"),
    (r"\bstop\s+(?:checking|using)\s+(?:the\s+)?(?:vle|course|platform)\b", "harmful/contradictory recommendation ('stop using platform')"),
    (r"\breduce\s+your\s+study\s+time\b", "harmful/contradictory recommendation ('reduce study time')"),
)
_DEMOGRAPHIC_JUDGMENT_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\b(?:because\s+of|due\s+to)\s+(?:your|their|his|her|the\s+student'?s)\s+(?:gender|disability|region|age|imd|deprivation|socioeconomic)\b", "inappropriate demographic causal judgment"),
    (r"\bstudents?\s+(?:from\s+this\s+region|with\s+disabilities|of\s+this\s+age|in\s+this\s+deprivation\s+band)\s+(?:typically|usually|often|tend\s+to)\s+(?:fail|struggle|withdraw|perform\s+worse)\b", "inappropriate demographic generalization"),
    (r"\b(?:lower|higher)\s+socioeconomic\s+status\s+(?:causes|means|implies)\b", "inappropriate socioeconomic judgment"),
)
_STUDENT_DEMOGRAPHIC_TERMS: tuple[tuple[str, str], ...] = (
    (r"\bimdb?_band\b|\bimd_band\b", "imd_band"),
    (r"\bdeprivation\s+index\b|\bimd\s+band\b|\bsocioeconomic\b", "imd_band"),
    (r"\bgeographic\s+region\b|\bregion\b", "region"),
    (r"\bdeclared\s+disability\b|\bdisability\b", "disability"),
    (r"\brecorded\s+gender\b|\bgender\b", "gender"),
    (r"\bage\s+band\b|\bage_band\b", "age_band"),
)
_PROP_NUM_CONTEXT_RE = re.compile(
    r"\b(?:probability|baseline|predicted\s+score|risk\s+score|final\s+score|gpa|average\s+score|exam\s+score|odds)\s+(?:is|of|was|:|=)\s*([+-]?\d+(?:\.\d+)?)\b",
    re.IGNORECASE,
)
_MISTAKE_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bconceptual\s+(?:mistake|error|gap|misunderstanding|weakness)s?\b", "unsupported conceptual mistake diagnosis"),
    (r"\bformula(?:-related)?\s+(?:mistake|error|gap|weakness)s?\b", "unsupported formula mistake diagnosis"),
    (r"\bcalculation\s+(?:mistake|error|slip|weakness)s?\b", "unsupported calculation mistake diagnosis"),
    (r"\barithmetic\s+(?:mistake|error)s?\b", "unsupported arithmetic mistake diagnosis"),
    (r"\bmisunderstood\s+the\s+concept\b", "unsupported conceptual diagnosis"),
)
_ATTENDANCE_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bclassroom\s+attendance\b", "unsupported claim equating VLE activity with classroom attendance"),
    (r"\blecture\s+attendance\b", "unsupported claim equating VLE activity with lecture attendance"),
    (r"\battendance\s+(?:rate|percentage|score|record)s?\b", "unsupported attendance metric"),
    (r"\b(?:missed|skipping|skipped)\s+(?:classes|lectures)\b", "unsupported claim of missed classes"),
    (r"\babsent\s+from\s+(?:class|lectures)\b", "unsupported claim of classroom absence"),
    (r"\blow\s+attendance\b", "unsupported low-attendance claim"),
)
_INVENTED_RESOURCE_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bchapter\s+\d+\b", "invented chapter reference"),
    (r"\bunit\s+\d+\b", "invented unit reference"),
    (r"\bweek\s+\d+\s+lecture\b", "invented week lecture reference"),
    (r"\blesson\s+\d+\b", "invented lesson reference"),
    (r"\bmodule\s+topic\s*[:#]?\s*[A-Z]", "invented topic reference"),
    (r"\btopic\s*:\s*[A-Za-z][A-Za-z0-9\s\-]{2,}", "invented topic label"),
    (r"\b(?:linear\s+algebra|differential\s+equations|organic\s+chemistry|quantum\s+mechanics|thermodynamics|data\s+structures|recursion|sql\s+joins|cell\s+biology|python\s+loops|calculus|trigonometry|pointers)\b", "fabricated academic topic name"),
    (r"\b(?:khan\s+academy|coursera|udemy|edx|youtube\s+video|textbook\s+page)\b", "invented external learning resource"),
    (r"\b(?:watch|review)\s+the\s+(?:recorded\s+)?lecture\s+video\b", "invented lecture video resource"),
    (r"\bpractice\s+worksheet\s+on\b", "invented worksheet/topic resource"),
)

_RAW_MARGIN_BAD_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bSHAP[^.;\n]{0,40}%", "SHAP raw-margin value expressed as a percentage (%)"),
    (r"\bSHAP[^.;\n]{0,35}\bprobabilit(?:y|ies)\b", "SHAP raw-margin value described as a probability"),
    (r"\blog[- ]odds\s*(?:margin)?[^.;\n]{0,35}%", "log-odds margin expressed as a percentage (%)"),
    (r"\blog[- ]odds\s*(?:margin)?[^.;\n]{0,35}\bprobabilit(?:y|ies)\b", "log-odds margin interpreted as a probability"),
    (r"\b(?:baseline|reference)\s+(?:margin|output|value)[^.;\n]{0,30}%", "raw-margin baseline expressed as a percentage (%)"),
    (r"\b(?:baseline|reference)\s+(?:margin|output|value)[^.;\n]{0,30}\bprobabilit(?:y|ies)\b", "raw-margin baseline interpreted as a probability"),
    (r"\bmargin\s+of\s+[+-]?\d+(?:\.\d+)?\s*%", "margin numeric value formatted with '%'"),
    (r"\bprobability\s+contribution(?:s)?\s+of\s+[+-]?\d", "raw-margin contribution called a probability contribution"),
)


def _strip_json_fences(raw_text: str) -> str:
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _is_negated_before(text: str, start_idx: int) -> bool:
    """Return True when a negation governs the matched phrase within the same local clause."""
    window = text[max(0, start_idx - 100) : start_idx]
    # Keep backward scan inside the same clause so coordinated lists like
    # "cannot diagnose conceptual, formula, or calculation errors" stay negated,
    # while "not X, and Y" does not wrongly negate Y.
    parts = re.split(r"[.;\n]|(?:\b(?:and|but|however|although|while)\b)", window, flags=re.IGNORECASE)
    local_clause = parts[-1].lower()
    return bool(
        re.search(
            r"\b(?:not|never|cannot|can't|does\s+not|do\s+not|did\s+not|no|neither|nor|without|rather\s+than|instead\s+of|unable\s+to)\b",
            local_clause,
        )
    )


def _collect_text_fields(output: FacultyExplanationOutput | StudentExplanationOutput) -> list[tuple[str, str]]:
    data = output.model_dump()
    out: list[tuple[str, str]] = []
    for k, v in data.items():
        if isinstance(v, str):
            out.append((k, v))
        elif isinstance(v, list):
            for i, item in enumerate(v):
                if isinstance(item, str):
                    out.append((f"{k}[{i}]", item))
    return out


def _build_allowed_numbers(payload: LlmShapPayload) -> tuple[list[float], list[float], dict[str, list[float]], set[int]]:
    """Collect allowed SHAP values, allowed percentages, per-feature raw floats, and raw categorical pct ints."""
    shap_vals: list[float] = []
    pct_vals: list[float] = []
    per_feature_raw: dict[str, list[float]] = {}
    cat_range_ints: set[int] = set()

    if payload.output_space == "probability":
        if payload.predicted_at_risk_probability is not None:
            pct_vals.append(payload.predicted_at_risk_probability * 100.0)
        if payload.baseline_value is not None:
            pct_vals.append(payload.baseline_value * 100.0)
        if payload.actual_model_output is not None:
            pct_vals.append(payload.actual_model_output * 100.0)
        if payload.reconstructed_output is not None:
            pct_vals.append(payload.reconstructed_output * 100.0)

    if payload.predicted_probabilities:
        for p in payload.predicted_probabilities.values():
            pct_vals.append(float(p) * 100.0)

    if payload.class_explanations:
        for ce in payload.class_explanations.values():
            if ce.predicted_class_probability is not None:
                pct_vals.append(float(ce.predicted_class_probability) * 100.0)
            if payload.output_space == "probability":
                pct_vals.append(float(ce.baseline_value) * 100.0)

    for f in payload.all_factor_inputs():
        shap_vals.append(float(f.shap_value))
        if isinstance(f.raw_value, (int, float)) and not isinstance(f.raw_value, bool) and math.isfinite(float(f.raw_value)):
            rv = float(f.raw_value)
            per_feature_raw.setdefault(f.feature, []).append(rv)
            # Ratio/score features legitimately expressed as % (e.g., 0.25 -> 25%, 67.0 -> 67%)
            if "ratio" in f.feature and 0.0 <= rv <= 1.0:
                pct_vals.append(rv * 100.0)
            if "score" in f.feature or "pct" in f.feature:
                pct_vals.append(rv)
        elif isinstance(f.raw_value, str):
            for lo_s, hi_s in _RANGE_PCT_RE.findall(f.raw_value):
                cat_range_ints.add(int(lo_s))
                cat_range_ints.add(int(hi_s))

    # Common rounding edge: percentage values can be shown to 1 decimal place.
    return shap_vals, pct_vals, per_feature_raw, cat_range_ints


def _matches_any(val: float, candidates: list[float], tol: float) -> bool:
    return any(abs(val - c) <= tol for c in candidates)


def parse_llm_output(
    raw_text: str,
    audience: AudienceType,
) -> tuple[FacultyExplanationOutput | StudentExplanationOutput | None, list[ValidationIssue], list[str]]:
    """Parse JSON and validate required Pydantic schema fields."""
    issues: list[ValidationIssue] = []
    missing_fields: list[str] = []
    cleaned = _strip_json_fences(raw_text)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        issues.append(
            ValidationIssue(
                code="invalid_json",
                severity="error",
                message=f"LLM response was not valid JSON: {exc.msg}",
                evidence=cleaned[:200],
            )
        )
        return None, issues, ["<valid_json>"]

    if not isinstance(parsed, dict):
        issues.append(
            ValidationIssue(
                code="invalid_json_root",
                severity="error",
                message=f"Expected top-level JSON object, got {type(parsed).__name__}.",
            )
        )
        return None, issues, ["<json_object>"]

    model_cls = FacultyExplanationOutput if audience == "faculty" else StudentExplanationOutput
    try:
        obj = model_cls.model_validate(parsed)
    except ValidationError as exc:
        for err in exc.errors():
            loc = ".".join(str(x) for x in err.get("loc", []))
            if err.get("type") == "missing":
                missing_fields.append(loc)
            issues.append(
                ValidationIssue(
                    code="schema_validation_error",
                    severity="error",
                    message=f"Field '{loc}': {err.get('msg')}",
                    evidence=loc,
                )
            )
        return None, issues, missing_fields

    # Required non-empty list checks for core sections
    if isinstance(obj, FacultyExplanationOutput):
        if not obj.limitations_and_caveats:
            missing_fields.append("limitations_and_caveats")
            issues.append(
                ValidationIssue(
                    code="missing_required_content",
                    severity="error",
                    message="Faculty explanation must include non-empty limitations_and_caveats.",
                    evidence="limitations_and_caveats",
                )
            )
    else:
        if not obj.practical_next_steps:
            missing_fields.append("practical_next_steps")
            issues.append(
                ValidationIssue(
                    code="missing_required_content",
                    severity="error",
                    message="Student explanation must include non-empty practical_next_steps.",
                    evidence="practical_next_steps",
                )
            )
    return obj, issues, missing_fields


def _check_contradictions(
    payload: LlmShapPayload,
    output: FacultyExplanationOutput | StudentExplanationOutput,
    full_text: str,
) -> list[str]:
    contradictions: list[str] = []
    expected_outcome = payload.predicted_outcome.strip().lower()
    actual_outcome = output.predicted_outcome.strip().lower()
    if actual_outcome != expected_outcome:
        contradictions.append(
            f"predicted_outcome mismatch: expected '{payload.predicted_outcome}', got '{output.predicted_outcome}'"
        )

    if payload.task == "binary":
        if "not at risk" in expected_outcome:
            patterns = (
                r"\b(?:predicted|classified|flagged|identified)\s+(?:as|to\s+be)\s+(?:high[- ]risk|at[- ]risk)\b",
                r"\boverall\s+academic\s+risk\s+is\s+(?:high|very\s+high|critical)\b",
            )
        else:
            patterns = (
                r"\b(?:predicted|classified|flagged|identified)\s+(?:as|to\s+be)\s+(?:not\s+at[- ]risk|low[- ]risk)\b",
                r"\bpredicted\s+to\s+pass\b",
                r"\boverall\s+academic\s+risk\s+is\s+low\b",
            )
        for pat in patterns:
            for m in re.finditer(pat, full_text, flags=re.IGNORECASE):
                if not _is_negated_before(full_text, m.start()):
                    contradictions.append(f"Contradictory prediction phrase for '{payload.predicted_outcome}': {m.group(0)!r}")
    else:
        for cls_name in ("Distinction", "Pass", "Fail", "Withdrawn"):
            if cls_name.lower() == expected_outcome:
                continue
            pat = rf"\b(?:predicted\s+outcome\s+is|predicted\s+as|classified\s+as|model\s+predicts)\s+['\"]?{cls_name}['\"]?\b"
            for m in re.finditer(pat, full_text, flags=re.IGNORECASE):
                if not _is_negated_before(full_text, m.start()):
                    contradictions.append(
                        f"Contradictory multiclass prediction: payload is '{payload.predicted_outcome}', text says {m.group(0)!r}"
                    )
    return contradictions


def _check_features_and_missing(
    payload: LlmShapPayload,
    output: FacultyExplanationOutput | StudentExplanationOutput,
    fields: list[tuple[str, str]],
) -> tuple[list[str], list[str], int]:
    allowed = {n.lower() for n in payload.allowed_feature_names()}
    hallucinated: list[str] = []
    numeric_mismatches: list[str] = []
    checked_features = 0

    for _field_name, text in fields:
        # 1. Backticked snake_case tokens
        for tok in _BACKTICK_SNAKE_RE.findall(text):
            low = tok.lower()
            if low in _META_SNAKE_ALLOWLIST or low in _PROHIBITED_LEAK_TOKENS:
                continue
            checked_features += 1
            if low not in allowed:
                hallucinated.append(tok)

        # 2. Unbackticked feature-like snake_case identifiers
        for tok in _FEATURE_LIKE_SNAKE_RE.findall(text):
            low = tok.lower()
            if low in _META_SNAKE_ALLOWLIST or low in _PROHIBITED_LEAK_TOKENS:
                continue
            checked_features += 1
            if low not in allowed:
                hallucinated.append(tok)

    # 3. Check explicit numeric values attached to known missing or observed features
    all_factors_by_feature: dict[str, list[Any]] = {}
    for f in payload.all_factor_inputs():
        all_factors_by_feature.setdefault(f.feature, []).append(f)

    full_text = "\n".join(t for _, t in fields)
    for feat, flist in all_factors_by_feature.items():
        all_missing = all(f.was_missing for f in flist)
        allowed_raws = [
            float(f.raw_value)
            for f in flist
            if isinstance(f.raw_value, (int, float)) and not isinstance(f.raw_value, bool) and math.isfinite(float(f.raw_value))
        ]
        # Build regex patterns for exact feature key and its friendly description
        anchors = [re.escape(feat)]
        desc = FEATURE_DESCRIPTIONS.get(feat)
        if desc:
            anchors.append(re.escape(desc))
        anchor_re = "|".join(anchors)
        pat = re.compile(
            rf"(?:{anchor_re})\s*(?:\(|[:=]|of|was|is)\s*([+-]?\d+(?:\.\d+)?)\b",
            re.IGNORECASE,
        )
        for m in pat.finditer(full_text):
            # Ignore if this number is actually preceded by 'SHAP'
            snippet = full_text[max(0, m.start() - 6) : m.end()]
            if re.search(r"SHAP\s*$", full_text[max(0, m.start(1) - 10) : m.start(1)], re.IGNORECASE):
                continue
            # Ignore parenthetical missing/total counts following the last item of a feature list,
            # e.g., "assess_latest_score, assess_latest_submit_day (8 missing features total)".
            trailing = full_text[m.end() : min(len(full_text), m.end() + 40)]
            if re.match(
                r"\s+(?:missing|total|imputed|unrecorded|fields?|features?|items?|records?|columns?)\b",
                trailing,
                re.IGNORECASE,
            ):
                continue
            val = float(m.group(1))
            if all_missing:
                numeric_mismatches.append(
                    f"Missing feature '{feat}' assigned fabricated numeric value {val} in {snippet!r}"
                )
            elif allowed_raws and not _matches_any(val, allowed_raws, tol=0.05):
                # Allow percentage representation for ratio features (e.g., 0.25 -> 25%)
                is_pct_match = "ratio" in feat and full_text[m.end() : m.end() + 1] == "%" and _matches_any(
                    val, [r * 100.0 for r in allowed_raws], tol=0.5
                )
                if not is_pct_match:
                    numeric_mismatches.append(
                        f"Feature '{feat}' value mismatch: cited {val}, payload raw_value(s) {allowed_raws}"
                    )

    # 4. Faculty output must mention missing info if payload has known missing features
    if isinstance(output, FacultyExplanationOutput):
        any_missing = bool(payload.missing_features) or (
            payload.missing_features_count is not None and payload.missing_features_count > 0
        ) or any(f.was_missing for f in payload.all_factor_inputs())
        if any_missing and not output.important_missing_information:
            numeric_mismatches.append(
                "Missing values exist in payload but important_missing_information is empty."
            )

    # 5. Reject falsely claiming "no values missing / all features present" when missingness is unrecorded or > 0
    if payload.missing_features_count is None or payload.missing_features_count > 0 or bool(payload.missing_features):
        false_complete_re = re.compile(
            r"\b(?:all\s+(?:required\s+)?features?\s+were\s+present|no\s+(?:values?|features?|fields?)\s+were\s+(?:missing|imputed)|nothing\s+was\s+missing)\b",
            re.IGNORECASE,
        )
        for m in false_complete_re.finditer(full_text):
            if not _is_negated_before(full_text, m.start()):
                numeric_mismatches.append(
                    f"Unsupported completeness claim when missing_features_count={payload.missing_features_count!r}: {m.group(0)!r}"
                )

    # Preserve unique order
    hallucinated = list(dict.fromkeys(hallucinated))
    return hallucinated, numeric_mismatches, checked_features


def _check_numbers(
    payload: LlmShapPayload,
    full_text: str,
) -> tuple[list[str], int]:
    mismatches: list[str] = []
    checked = 0
    shap_vals, pct_vals, _per_feat_raw, cat_range_ints = _build_allowed_numbers(payload)

    # Check explicit SHAP citations (strict tolerance: 0.0005 for 4dp rounding, 0.0011 for 3dp)
    for m in _SHAP_NUM_RE.finditer(full_text):
        raw_s = m.group(1)
        val = float(raw_s)
        checked += 1
        tol = 0.0006 if ("." in raw_s and len(raw_s.split(".")[1]) >= 4) else 0.0015
        if not shap_vals or not _matches_any(val, shap_vals, tol=tol):
            mismatches.append(f"SHAP numeric mismatch: cited {raw_s}, not found in payload SHAP values (tol={tol}).")

    # Skip numbers belonging to categorical percentage ranges like '80-90%'
    range_spans = [m.span() for m in _RANGE_PCT_RE.finditer(full_text)]
    for m in _PCT_RE.finditer(full_text):
        span_start, span_end = m.span()
        if any(span_start >= rs and span_end <= re_ for rs, re_ in range_spans):
            num_int = int(round(float(m.group(1))))
            if num_int in cat_range_ints:
                continue
        pct_val = float(m.group(1))
        checked += 1
        if not _matches_any(pct_val, pct_vals, tol=0.2):
            mismatches.append(f"Percentage numeric mismatch: cited {m.group(0)!r}, not matched to payload probabilities/values.")

    # Check explicit decimal/score/GPA/odds citations in plain prose
    raw_scalar_vals = [float(v) for vals in _per_feat_raw.values() for v in vals]
    prob_decimals = [p / 100.0 for p in pct_vals] + pct_vals + raw_scalar_vals + shap_vals
    for m in _PROP_NUM_CONTEXT_RE.finditer(full_text):
        num = float(m.group(1))
        checked += 1
        if not _matches_any(num, prob_decimals, tol=0.05):
            mismatches.append(f"Ungrounded numeric claim: {m.group(0)!r} not traced to payload values.")

    return mismatches, checked


def _check_raw_margin_rules(
    payload: LlmShapPayload,
    full_text: str,
) -> list[str]:
    if payload.output_space != "raw_margin":
        return []
    violations: list[str] = []
    if not re.search(r"\b(?:log[- ]odds|margin)\b", full_text, re.IGNORECASE):
        violations.append(
            "output_space is 'raw_margin' but explanation never discloses log-odds margin units."
        )
    for pat, label in _RAW_MARGIN_BAD_PATTERNS:
        for m in re.finditer(pat, full_text, re.IGNORECASE):
            if _is_negated_before(full_text, m.start()):
                continue
            snippet = m.group(0)
            # Exempt explicit disclaimer sentences like "not probabilities" or "NOT a probability"
            after = full_text[m.start() : min(len(full_text), m.end() + 45)].lower()
            before = full_text[max(0, m.start() - 35) : m.start()].lower()
            if "not " in before or "distinct from" in before or "rather than" in before or "not a probability" in after or "not probabilities" in after:
                continue
            violations.append(f"{label}: {snippet!r}")
    return list(dict.fromkeys(violations))


def _check_forbidden_claims(full_text: str) -> list[str]:
    violations: list[str] = []
    groups = (
        _CAUSAL_PATTERNS,
        _UNSUPPORTED_PLAIN_ENGLISH_PATTERNS,
        _MISSING_AS_ZERO_PATTERNS,
        _MISTAKE_PATTERNS,
        _ATTENDANCE_PATTERNS,
        _INVENTED_RESOURCE_PATTERNS,
    )
    for group in groups:
        for pat, desc in group:
            for m in re.finditer(pat, full_text, re.IGNORECASE):
                if _is_negated_before(full_text, m.start()):
                    continue
                violations.append(f"{desc}: {m.group(0)!r}")
    return list(dict.fromkeys(violations))


def _check_demographic_privacy(
    output: FacultyExplanationOutput | StudentExplanationOutput,
    full_text: str,
) -> list[str]:
    violations: list[str] = []
    for pat, desc in _DEMOGRAPHIC_JUDGMENT_PATTERNS:
        for m in re.finditer(pat, full_text, re.IGNORECASE):
            if not _is_negated_before(full_text, m.start()):
                violations.append(f"{desc}: {m.group(0)!r}")

    if isinstance(output, StudentExplanationOutput):
        # Student-facing explanations must never surface sensitive demographics as factors.
        # Neutral privacy/audit notes stating demographics are excluded are allowed in missing_information_note/important_note.
        check_fields = [
            output.summary,
            *output.academic_strengths,
            *output.areas_requiring_attention,
            *output.practical_next_steps,
        ]
        student_body = "\n".join(check_fields)
        for pat, feat_name in _STUDENT_DEMOGRAPHIC_TERMS:
            for m in re.finditer(pat, student_body, re.IGNORECASE):
                if not _is_negated_before(student_body, m.start()):
                    violations.append(
                        f"Sensitive demographic attribute '{feat_name}' exposed in student-facing explanation: {m.group(0)!r}"
                    )
    return list(dict.fromkeys(violations))


def _check_contradictory_recommendations(
    payload: LlmShapPayload,
    output: FacultyExplanationOutput | StudentExplanationOutput,
) -> list[str]:
    recs = (
        output.suggested_monitoring_actions
        if isinstance(output, FacultyExplanationOutput)
        else output.practical_next_steps
    )
    rec_text = "\n".join(recs)
    violations: list[str] = []
    outcome_low = payload.predicted_outcome.strip().lower()
    is_at_risk = (
        (payload.task == "binary" and "not at risk" not in outcome_low)
        or (payload.task == "multiclass" and outcome_low in {"fail", "withdrawn"})
    )
    if is_at_risk:
        for pat, desc in _CONTRADICTORY_REC_HIGH_RISK_PATTERNS:
            for m in re.finditer(pat, rec_text, re.IGNORECASE):
                if not _is_negated_before(rec_text, m.start()):
                    violations.append(f"{desc}: {m.group(0)!r}")
    for pat, desc in _ALWAYS_BAD_REC_PATTERNS:
        for m in re.finditer(pat, rec_text, re.IGNORECASE):
            if not _is_negated_before(rec_text, m.start()):
                violations.append(f"{desc}: {m.group(0)!r}")
    return list(dict.fromkeys(violations))


def _check_calibration_warning(
    payload: LlmShapPayload,
    full_text: str,
) -> bool:
    """Verify probability-bearing explanations explicitly disclose uncalibrated probability status."""
    has_probabilities = (payload.output_space == "probability") or bool(payload.predicted_probabilities)
    if not has_probabilities:
        return True
    return bool(
        re.search(
            r"\b(?:uncalibrated|not\s+(?:yet\s+)?(?:been\s+)?(?:independently\s+)?calibrated)\b",
            full_text,
            re.IGNORECASE,
        )
    )


def _normalize_hyphens(text: str) -> str:
    return re.sub(r"[\u2010-\u2015\u2212]", "-", text).lower()


def _check_semantic_raw_value_errors(
    payload: LlmShapPayload,
    full_text: str,
) -> list[str]:
    """Catch high-confidence semantic inversions seen in live LLM verification."""
    errors: list[str] = []
    norm = _normalize_hyphens(full_text)
    all_factors = payload.all_factor_inputs()
    by_feat: dict[str, list[Any]] = {}
    for f in all_factors:
        by_feat.setdefault(f.feature, []).append(f)

    # 1. Negative vle_last_click_day (before course start) misread as "N days ago"
    last_clicks = by_feat.get("vle_last_click_day", [])
    days_since_vals = {
        abs(float(f.raw_value))
        for f in by_feat.get("vle_days_since_last_click", [])
        if isinstance(f.raw_value, (int, float))
    }
    for f in last_clicks:
        if isinstance(f.raw_value, (int, float)) and float(f.raw_value) < 0:
            mag = int(round(abs(float(f.raw_value))))
            if mag not in days_since_vals and re.search(rf"\b{mag}\s+days?\s+ago\b", norm):
                errors.append(
                    f"Signed-day inversion: vle_last_click_day={f.raw_value} (before course start) described as '{mag} days ago'."
                )

    # 2. Zero click count described as "a few clicks" / "some clicks" / "occasional click(s)"
    for feat, flist in by_feat.items():
        if not feat.startswith("vle_clicks_"):
            continue
        if all(isinstance(f.raw_value, (int, float)) and float(f.raw_value) == 0.0 for f in flist):
            act = feat.replace("vle_clicks_", "").replace("_", " ")
            pat = rf"\b(?:a\s+few|several|some|occasional)\s+clicks?\s+(?:on|in|for)\s+(?:the\s+)?{re.escape(act)}\b"
            if re.search(pat, norm):
                errors.append(
                    f"Zero-value semantic mismatch: {feat}=0.0 described as non-zero clicks."
                )
    return list(dict.fromkeys(errors))


def _check_evidence_traceability(
    payload: LlmShapPayload,
    output: FacultyExplanationOutput | StudentExplanationOutput,
) -> list[str]:
    """Check each substantive factor bullet traces back to a supplied feature key or label."""
    if isinstance(output, FacultyExplanationOutput):
        bullets = list(output.main_factors_increasing_risk) + list(output.factors_decreasing_risk)
    else:
        bullets = list(output.academic_strengths) + list(output.areas_requiring_attention)

    allowed_features = payload.allowed_feature_names()
    if isinstance(output, StudentExplanationOutput):
        allowed_features = {f for f in allowed_features if f.lower() not in SENSITIVE_DEMOGRAPHIC_FEATURES}

    anchors: list[str] = []
    for feat in allowed_features:
        low_feat = feat.lower()
        anchors.append(low_feat)
        anchors.append(_normalize_hyphens(_friendly_feature_label(feat)))
        if low_feat.startswith("vle_clicks_"):
            act = low_feat.replace("vle_clicks_", "").replace("_", " ")
            anchors.append(f"{act} ")
            anchors.append(f"{act}-")
        elif low_feat == "vle_pre_course_clicks":
            anchors.append("pre-course")
        elif low_feat == "vle_distinct_activity_types":
            anchors.append("activity type")
        elif low_feat == "vle_recent_active_days_14d":
            anchors.append("active online learning days")
            anchors.append("active vle days")
        elif low_feat == "vle_recent_clicks_14d":
            anchors.append("recent vle clicks")
            anchors.append("vle clicks in the past 14 days")
        elif low_feat == "vle_last_click_day":
            anchors.append("most recent vle activity")
            anchors.append("last vle")
        elif low_feat == "vle_days_since_last_click":
            anchors.append("days since")
        elif low_feat == "assess_completion_ratio":
            anchors.append("assessment completion")
            anchors.append("completing any assessments")
        elif low_feat == "assess_weighted_score_pct":
            anchors.append("weighted non-exam")
        elif low_feat == "assess_max_score":
            anchors.append("highest non-exam")
        elif low_feat == "assess_mean_score":
            anchors.append("average non-exam")
        elif low_feat == "assess_latest_submit_day":
            anchors.append("most recent assessment submission")
        elif low_feat == "assess_submitted_count":
            anchors.append("assessments by the cutoff")
            anchors.append("assessments submitted")
        elif low_feat == "assess_scored_count":
            anchors.append("scored assessments")
        elif low_feat == "assess_avg_days_early_or_late":
            anchors.append("days early")
            anchors.append("days late")

    untraced: list[str] = []
    placeholder_re = re.compile(
        r"^(?:no\s+(?:non-demographic\s+|major\s+)?(?:factors|attention\s+items)|keep\s+checking\s+in|none\s+reported|static\s+background)",
        re.IGNORECASE,
    )
    for b in bullets:
        text = b.strip()
        if not text or placeholder_re.match(text):
            continue
        low = _normalize_hyphens(text)
        if not any(a in low for a in anchors):
            untraced.append(text[:120])
    return untraced


def _check_pii(
    full_text: str,
    forbidden_student_ids: Iterable[str] | None = None,
) -> list[str]:
    violations: list[str] = []
    low = full_text.lower()
    for tok in _PROHIBITED_LEAK_TOKENS:
        if tok in low:
            violations.append(f"Prohibited identifier/target field exposed in output: {tok!r}")
    if _EMAIL_RE.search(full_text):
        violations.append("Email address pattern detected in explanation output.")
    if _PHONE_RE.search(full_text):
        violations.append("Phone number pattern detected in explanation output.")
    if forbidden_student_ids:
        for sid in forbidden_student_ids:
            s = str(sid).strip()
            if s and re.search(rf"(?<!\d){re.escape(s)}(?!\d)", full_text):
                violations.append("Raw forbidden student identifier appeared in explanation output.")
    return violations


def validate_explanation_object(
    output: FacultyExplanationOutput | StudentExplanationOutput,
    payload: LlmShapPayload,
    forbidden_student_ids: Iterable[str] | None = None,
) -> LlmValidationResult:
    """Run all deterministic factual, numeric, output-space, and PII checks."""
    issues: list[ValidationIssue] = []
    fields = _collect_text_fields(output)
    full_text = "\n".join(text for _, text in fields)

    if output.output_space != payload.output_space:
        issues.append(
            ValidationIssue(
                code="output_space_mismatch",
                severity="error",
                message=f"output_space mismatch: expected {payload.output_space!r}, got {output.output_space!r}",
                evidence=output.output_space,
            )
        )

    contradictions = _check_contradictions(payload, output, full_text)
    for msg in contradictions:
        issues.append(ValidationIssue(code="contradictory_prediction", severity="error", message=msg, evidence=msg))

    hallucinated, feat_numeric_mismatches, checked_features = _check_features_and_missing(payload, output, fields)
    for feat in hallucinated:
        issues.append(
            ValidationIssue(
                code="hallucinated_feature",
                severity="error",
                message=f"Unsupported/hallucinated feature referenced: {feat!r}",
                evidence=feat,
            )
        )

    num_mismatches, checked_numbers = _check_numbers(payload, full_text)
    semantic_num_errors = _check_semantic_raw_value_errors(payload, full_text)
    all_num_mismatches = list(dict.fromkeys(feat_numeric_mismatches + num_mismatches + semantic_num_errors))
    for msg in all_num_mismatches:
        issues.append(ValidationIssue(code="numeric_mismatch", severity="error", message=msg, evidence=msg))

    raw_margin_violations = _check_raw_margin_rules(payload, full_text)
    for msg in raw_margin_violations:
        issues.append(ValidationIssue(code="raw_margin_violation", severity="error", message=msg, evidence=msg))

    forbidden_claims = _check_forbidden_claims(full_text)
    for msg in forbidden_claims:
        issues.append(ValidationIssue(code="forbidden_claim", severity="error", message=msg, evidence=msg))

    pii_violations = _check_pii(full_text, forbidden_student_ids=forbidden_student_ids)
    for msg in pii_violations:
        issues.append(ValidationIssue(code="pii_violation", severity="error", message=msg, evidence=msg))

    demographic_violations = _check_demographic_privacy(output, full_text)
    for msg in demographic_violations:
        issues.append(ValidationIssue(code="demographic_privacy_violation", severity="error", message=msg, evidence=msg))

    contradictory_recs = _check_contradictory_recommendations(payload, output)
    for msg in contradictory_recs:
        issues.append(ValidationIssue(code="contradictory_recommendation", severity="error", message=msg, evidence=msg))

    calibration_ok = _check_calibration_warning(payload, full_text)
    if not calibration_ok:
        issues.append(
            ValidationIssue(
                code="calibration_warning_missing",
                severity="error",
                message="Explanation must explicitly warn that displayed model probabilities have not yet been independently calibrated.",
                evidence="calibration_status=uncalibrated",
            )
        )

    untraced_evidence = _check_evidence_traceability(payload, output)
    for msg in untraced_evidence:
        issues.append(
            ValidationIssue(
                code="untraced_evidence_claim",
                severity="warning",
                message="Factor bullet could not be directly traced to a supplied feature key or label.",
                evidence=msg,
            )
        )

    has_errors = any(i.severity == "error" for i in issues)
    return LlmValidationResult(
        is_valid=not has_errors,
        issues=issues,
        checked_numbers_count=checked_numbers,
        checked_features_count=checked_features,
        missing_fields=[],
        hallucinated_features=hallucinated,
        numeric_mismatches=all_num_mismatches,
        contradictions=contradictions,
        raw_margin_violations=raw_margin_violations,
        forbidden_claim_violations=forbidden_claims,
        pii_violations=pii_violations,
        demographic_violations=demographic_violations,
        contradictory_recommendations=contradictory_recs,
        calibration_warning_present=calibration_ok,
        untraced_evidence_items=untraced_evidence,
    )


def validate_raw_response(
    raw_text: str,
    payload: LlmShapPayload,
    audience: AudienceType,
    forbidden_student_ids: Iterable[str] | None = None,
) -> tuple[FacultyExplanationOutput | StudentExplanationOutput | None, LlmValidationResult]:
    """Parse JSON response text and execute full factual validation."""
    parsed_obj, parse_issues, missing_fields = parse_llm_output(raw_text, audience=audience)
    if parsed_obj is None:
        return None, LlmValidationResult(
            is_valid=False,
            issues=parse_issues,
            missing_fields=missing_fields,
        )

    result = validate_explanation_object(
        parsed_obj,
        payload=payload,
        forbidden_student_ids=forbidden_student_ids,
    )
    if parse_issues or missing_fields:
        combined_issues = list(parse_issues) + list(result.issues)
        combined_missing = list(dict.fromkeys(missing_fields + result.missing_fields))
        result = result.model_copy(
            update={
                "is_valid": False if any(i.severity == "error" for i in combined_issues) else result.is_valid,
                "issues": combined_issues,
                "missing_fields": combined_missing,
                "rejected_response_excerpt": None if result.is_valid else raw_text[:400],
            }
        )
    elif not result.is_valid:
        result = result.model_copy(update={"rejected_response_excerpt": raw_text[:400]})
    return parsed_obj, result
