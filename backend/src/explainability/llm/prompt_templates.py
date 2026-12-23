"""Versioned, strictly grounded prompt builders for faculty and student SHAP explanations."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from .config import CALIBRATION_WARNING, PROMPT_VERSION
from .schemas import AudienceType, LlmShapPayload, SENSITIVE_DEMOGRAPHIC_FEATURES


@dataclass(frozen=True)
class BuiltPrompt:
    prompt_version: str
    audience: AudienceType
    system_prompt: str
    user_prompt: str
    system_prompt_sha256: str
    user_prompt_sha256: str


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


_COMMON_FACTUAL_RULES = """STRICT FACTUAL RULES (MANDATORY — VIOLATIONS WILL BE REJECTED):
1. Use ONLY the facts, feature names, raw feature values, predicted outcomes, probabilities, baselines, and SHAP values provided in the JSON payload. NEVER invent features, numbers, dates, percentages, topics, or learning resources.
2. NEVER change or contradict the model's `predicted_outcome`. Do not reclassify an "At Risk (1)" prediction as low risk / not at risk, and do not reclassify a "Not At Risk (0)" prediction as high risk. For multiclass tasks, preserve the exact `predicted_outcome` class label.
3. NEVER describe correlation or SHAP attribution as causation. Do NOT write words or phrases such as "caused", "causes", "caused by", "proves", "guarantees", "will definitely", "will certainly", or "resulted in". Frame every contribution as how the feature shifted the statistical model's estimate.
4. OULAD contains ONLY aggregate online engagement, assessment metadata/scores, and registration/demographic attributes. It does NOT contain question text, student answers, or error logs. NEVER infer or mention conceptual mistakes, formula mistakes, calculation mistakes, or arithmetic errors.
5. VLE click counts measure online learning platform engagement ONLY — NEVER describe low or zero VLE activity as low classroom attendance, missed classes, or lecture absence.
6. NEVER invent specific course topics, chapters, lectures, textbooks, videos, websites, or third-party learning resources.
7. Handle missing values (`was_missing: true`, `raw_value: null`, or fields in `missing_features`) transparently. State that the value was missing and imputed by the model pipeline; NEVER invent or assume a value or reason why it is missing.
8. Clearly distinguish statistical model evidence (what the SHAP values show) from suggested monitoring actions or practical next steps (general academic check-ins, not causal prescriptions).
9. NEVER include or ask for raw student IDs, names, emails, or personal identifiers. Refer only to the anonymized `enrollment_ref` if needed.
10. When citing any SHAP value, use the exact sign and value from the payload prefixed with `SHAP` (e.g., `SHAP +0.1914`). Do not round inaccurately or alter signs.
11. CALIBRATION LIMITATION (MANDATORY): Explicitly warn that the model probability estimates have not yet been independently calibrated (do not present them as guaranteed or exact empirical frequencies).
12. Do NOT infer or state unsupported plain-English lifestyle, behavioral, psychological, or academic claims (e.g., laziness, lack of motivation, poor study habits, family/financial hardship, mental health, or skipped lectures).
13. Do NOT issue contradictory recommendations (never tell a student or faculty member to ignore an At Risk/Fail/Withdrawn alert, skip assessments, or stop checking the course platform).
14. Missing values must NEVER be interpreted, treated, or described as zero (`0`).
15. FEATURE SEMANTICS: (a) Signed `*_day` / `date_registration` fields are relative to course start (`Day 0`); a negative value (e.g., `-15`) means BEFORE course start, NOT "15 days ago". Use `vle_days_since_last_click` for elapsed days since last activity. (b) If `raw_value` is `0` or `0.0`, say zero / no recorded clicks or activity — NEVER say "a few", "some", or "occasional". (c) If `missingness_status` is `"not_recorded_in_artifact"` (i.e. `missing_features_count` absent), NEVER claim "all required features were present" or "no values were missing" — state that the full missing-feature count was not recorded in this source artifact.
"""

_RAW_MARGIN_RULE = """CRITICAL OUTPUT-SPACE RULE (output_space = "raw_margin"):
This model's SHAP values and baselines are in RAW LOG-ODDS MARGIN space, NOT probability space.
- NEVER interpret SHAP values, `baseline_value`, `actual_model_output`, or `reconstructed_output` as probabilities or percentages (%).
- NEVER attach `%` to any margin or SHAP value.
- Explicitly state the unit as "log-odds margin" when discussing SHAP contributions or baseline margins.
- If `predicted_probabilities` is present in the JSON payload, mention it separately as the model's softmax class probability, distinct from log-odds margin contributions.
"""

_PROBABILITY_RULE = """OUTPUT-SPACE RULE (output_space = "probability"):
This model's SHAP values and baselines are in probability space (additive contributions to the predicted class probability relative to the training baseline).
- Express probabilities accurately as percentages matching the JSON payload (e.g., 0.99614 -> 99.6%) or decimals (0.9961).
- Express SHAP values with their exact signed decimal value from the payload (e.g., `SHAP +0.1914` probability).
"""

_FACULTY_SCHEMA_INSTRUCTION = """Return ONLY a valid JSON object matching this exact structure (no markdown fences, no extra keys):
{
  "predicted_outcome": "<exact predicted_outcome from payload>",
  "output_space": "<exact output_space from payload: probability or raw_margin>",
  "overall_academic_risk": "<concise summary of predicted outcome, cutoff day, model output/baseline with correct unit>",
  "statistical_evidence_summary": "<1-3 cautious, non-causal sentences summarizing what the SHAP model contributions show overall>",
  "main_factors_increasing_risk": ["<grounded factor statements using exact feature key or friendly label, observed/missing value, and SHAP value>"],
  "factors_decreasing_risk": ["<grounded factor statements using exact feature key or friendly label, observed/missing value, and SHAP value>"],
  "important_missing_information": ["<note missing fields/counts transparently without guessing values or treating missing as zero>"],
  "suggested_monitoring_actions": ["<clearly non-causal, general faculty monitoring or check-in actions — no invented topics or external resources>"],
  "limitations_and_caveats": ["<must include: non-causal disclaimer, OULAD error-diagnosis limitation, VLE != classroom attendance, uncalibrated probability warning, and output-space note>"]
}"""

_STUDENT_SCHEMA_INSTRUCTION = """Return ONLY a valid JSON object matching this exact structure (no markdown fences, no extra keys):
{
  "predicted_outcome": "<exact predicted_outcome from payload>",
  "output_space": "<exact output_space from payload: probability or raw_margin>",
  "summary": "<warm, simple, honest 2-3 sentence summary using plain language and matching the exact predicted_outcome and output unit>",
  "academic_strengths": ["<plain-language statements based ONLY on non-demographic factors that decreased risk / supported favorable outcomes in the payload, citing exact values cautiously>"],
  "areas_requiring_attention": ["<plain-language statements based ONLY on non-demographic factors that increased risk in the payload, without blaming, diagnosing mistake types, or equating VLE clicks with attendance>"],
  "missing_information_note": "<simple, honest note about any missing/not-yet-recorded data without guessing values or treating missing as zero>",
  "practical_next_steps": ["<encouraging, general, practical next steps separated from statistical evidence — no invented course topics, chapters, videos, or external websites>"],
  "important_note": "<short honest disclaimer: statistical estimate (not a guarantee or cause), probabilities have not yet been independently calibrated, VLE activity is online platform use only (not classroom attendance), and this does not diagnose specific conceptual/formula/calculation errors>"
}"""


_FACULTY_DEMOGRAPHIC_RULE = """DEMOGRAPHIC FAIRNESS RULE (FACULTY):
Static demographic attributes (`gender`, `disability`, `region`, `imd_band`, `age_band`) are preserved strictly for statistical transparency and separate technical fairness audits. NEVER make value judgments, stereotypes, capability assumptions, or causal claims about a student based on demographic attributes, and NEVER target interventions based on demographic group membership."""

_STUDENT_DEMOGRAPHIC_RULE = """STUDENT PRIVACY & FAIRNESS RULE:
Static demographic attributes (`gender`, `disability`, `region`, `imd_band`, `age_band`) have been omitted from the student-facing payload and are retained separately for technical fairness audits. NEVER mention, speculate about, or judge the student based on gender, disability, region, socioeconomic/IMD band, or age."""


def _sanitize_payload_for_prompt(payload: LlmShapPayload, audience: AudienceType) -> dict:
    """Return compact JSON-ready payload dict; redact sensitive demographics from student prompts."""
    copy_p = payload.model_copy(deep=True)
    if audience == "student":
        omitted = 0

        def _strip(factors: list) -> list:
            nonlocal omitted
            kept = []
            for f in factors:
                if f.feature.lower() in SENSITIVE_DEMOGRAPHIC_FEATURES:
                    omitted += 1
                else:
                    kept.append(f)
            return kept

        copy_p.top_increasing_factors = _strip(copy_p.top_increasing_factors)
        copy_p.top_decreasing_factors = _strip(copy_p.top_decreasing_factors)
        if copy_p.class_explanations:
            for ce in copy_p.class_explanations.values():
                ce.top_increasing_factors = _strip(ce.top_increasing_factors)
                ce.top_decreasing_factors = _strip(ce.top_decreasing_factors)
        kept_missing = []
        for m in copy_p.missing_features:
            if m.lower() in SENSITIVE_DEMOGRAPHIC_FEATURES:
                omitted += 1
            else:
                kept_missing.append(m)
        copy_p.missing_features = kept_missing
        copy_p.omitted_demographic_features_count = copy_p.omitted_demographic_features_count + omitted

    data = copy_p.model_dump(mode="json", exclude_none=True)
    # Explicitly label missingness availability so LLMs never assume "0 missing" when count is unrecorded.
    if copy_p.missing_features_count is None:
        data["missingness_status"] = "not_recorded_in_artifact"
    elif copy_p.missing_features_count == 0 and not copy_p.missing_features:
        data["missingness_status"] = "none_missing"
    else:
        data["missingness_status"] = "has_missing"

    # Compact redundant fields (full values stay preserved in original_shap_payload & validator).
    data.pop("additivity_abs_error", None)
    data.pop("reconstructed_output", None)
    for key in ("top_increasing_factors", "top_decreasing_factors"):
        for item in data.get(key, []) or []:
            item.pop("output_unit", None)
    for ce in (data.get("class_explanations") or {}).values():
        ce.pop("output_unit", None)
        ce.pop("additivity_abs_error", None)
        ce.pop("reconstructed_output", None)
        for key in ("top_increasing_factors", "top_decreasing_factors"):
            factors_list = ce.get(key, []) or []
            for item in factors_list:
                item.pop("output_unit", None)
            if len(factors_list) > 4:
                ce[key] = factors_list[:4]
    return data


def build_prompt(payload: LlmShapPayload, audience: AudienceType) -> BuiltPrompt:
    """Build deterministic, versioned system and user prompts for the requested audience."""
    space_rule = _RAW_MARGIN_RULE if payload.output_space == "raw_margin" else _PROBABILITY_RULE

    if audience == "faculty":
        role_header = (
            "You are an analytical assistant translating verified, anonymized OULAD SHAP model outputs "
            "into a cautious, evidence-based summary for university faculty."
        )
        demo_rule = _FACULTY_DEMOGRAPHIC_RULE
        schema_block = _FACULTY_SCHEMA_INSTRUCTION
        task_note = (
            "Audience: Faculty. Separate statistical model evidence from suggested monitoring actions. "
            "For multiclass tasks, cover Fail and Withdrawn risk signals alongside the predicted outcome class probabilities. "
            f"Mandatory calibration disclosure: {CALIBRATION_WARNING}"
        )
    elif audience == "student":
        role_header = (
            "You are a supportive academic-communication assistant translating verified, anonymized OULAD SHAP "
            "model outputs into simple, clear, encouraging, yet factually honest feedback for a student."
        )
        demo_rule = _STUDENT_DEMOGRAPHIC_RULE
        schema_block = _STUDENT_SCHEMA_INSTRUCTION
        task_note = (
            "Audience: Student. Use plain, respectful, non-alarming language while staying 100% faithful to "
            "the prediction, missing values, and exact numbers. Separate what the model observed from practical next steps. "
            f"Mandatory calibration disclosure: {CALIBRATION_WARNING}"
        )
    else:
        raise ValueError(f"Unsupported audience: {audience!r}")

    system_prompt = "\n\n".join(
        [
            role_header,
            _COMMON_FACTUAL_RULES.strip(),
            demo_rule.strip(),
            space_rule.strip(),
            schema_block.strip(),
        ]
    )

    payload_json = json.dumps(_sanitize_payload_for_prompt(payload, audience), separators=(",", ":"), sort_keys=True)
    user_prompt = (
        f"PROMPT_VERSION: {PROMPT_VERSION}\n"
        f"{task_note}\n\n"
        f"Generate the {audience} explanation JSON strictly from the following sanitized SHAP payload:\n\n"
        f"{payload_json}\n"
    )

    return BuiltPrompt(
        prompt_version=PROMPT_VERSION,
        audience=audience,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        system_prompt_sha256=_sha256_text(system_prompt),
        user_prompt_sha256=_sha256_text(user_prompt),
    )

