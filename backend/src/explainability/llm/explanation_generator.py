"""Sanitization, deterministic fallback, and Groq orchestration for SHAP natural-language explanations."""

from __future__ import annotations

import copy
import logging
import re
from datetime import datetime, timezone
from typing import Any, Iterable

from src.explainability.oulad.faculty_explanations import _friendly_feature_label, format_factor_statement

from .config import (
    CALIBRATION_STATUS,
    CALIBRATION_WARNING,
    GroqExplanationConfig,
    OpenRouterExplanationConfig,
)
from .providers import (
    BaseLlmProvider,
    GroqProvider,
    ProviderConfigurationError,
    ProviderResponseError,
    ProviderUnavailableError,
    create_llm_provider,
)
from .output_validator import validate_explanation_object, validate_raw_response
from .prompt_templates import build_prompt
from .schemas import (
    AudienceType,
    ClassExplanationInput,
    ExplanationPairResult,
    FacultyExplanationOutput,
    GeneratedExplanation,
    LlmFactorInput,
    LlmShapPayload,
    LlmValidationResult,
    PROHIBITED_INPUT_KEYS,
    PromptMetadata,
    SENSITIVE_DEMOGRAPHIC_FEATURES,
    StudentExplanationOutput,
)

logger = logging.getLogger(__name__)

_MISSING_NOTE_RE = re.compile(
    r"Missing input field\(s\) handled via training-set imputation:\s*([^.]+)\.",
    re.IGNORECASE,
)


def _extract_missing_features_from_record(record: dict[str, Any]) -> list[str]:
    names: list[str] = []
    fe = record.get("faculty_explanation")
    if isinstance(fe, dict):
        for caveat in fe.get("caveats", []) or []:
            if isinstance(caveat, str):
                m = _MISSING_NOTE_RE.search(caveat)
                if m:
                    for part in m.group(1).split(","):
                        cleaned = part.strip()
                        if cleaned and cleaned.lower() not in PROHIBITED_INPUT_KEYS:
                            names.append(cleaned)
    return list(dict.fromkeys(names))


def _convert_factors(
    raw_factors: list[dict[str, Any]],
    direction: str,
    output_unit: str,
) -> list[LlmFactorInput]:
    out: list[LlmFactorInput] = []
    for item in raw_factors:
        feat = str(item["feature"])
        if feat.strip().lower() in PROHIBITED_INPUT_KEYS:
            raise ValueError(f"Prohibited feature {feat!r} encountered in SHAP factor list.")
        out.append(
            LlmFactorInput(
                feature=feat,
                label=_friendly_feature_label(feat),
                raw_value=item.get("raw_value"),
                shap_value=float(item["shap_value"]),
                direction="increases_target" if direction == "inc" else "decreases_target",
                was_missing=bool(item.get("was_missing", False)),
                output_unit=output_unit,
            )
        )
    return out


def build_payload_from_individual_record(record: dict[str, Any]) -> LlmShapPayload:
    """Convert an individual_explanations.json entry into a sanitized, read-only LlmShapPayload.

    Never mutates the input record. Strips prohibited identifier/target keys if accidentally
    present (emitting a warning without logging identifier values).
    """
    working = copy.deepcopy(record)
    stripped_keys = [
        k for k in list(working.keys()) if k.lower() in PROHIBITED_INPUT_KEYS or k.lower().startswith("split_")
    ]
    if stripped_keys:
        logger.warning(
            "Stripped prohibited identifier/metadata key(s) before building LLM payload: %s",
            sorted(stripped_keys),
        )
        for k in stripped_keys:
            working.pop(k, None)

    task = str(working["task"])
    output_space = str(working["output_space"])
    output_unit = str(working["output_unit"])
    enrollment_ref = str(working["enrollment_ref"])

    if task == "binary":
        inc = _convert_factors(working.get("top_risk_increasing_factors", []), "inc", output_unit)
        dec = _convert_factors(working.get("top_risk_decreasing_factors", []), "dec", output_unit)
        missing_names = _extract_missing_features_from_record(working)
        for f in inc + dec:
            if f.was_missing and f.feature not in missing_names:
                missing_names.append(f.feature)
        return LlmShapPayload(
            enrollment_ref=enrollment_ref,
            case_selection_tag=working.get("case_selection_tag"),
            cutoff_day=int(working["cutoff_day"]),
            task="binary",
            model_name=str(working["model"]),
            output_space=output_space,  # type: ignore[arg-type]
            output_unit=output_unit,
            predicted_outcome=str(working["predicted_outcome"]),
            predicted_at_risk_probability=float(working["predicted_at_risk_probability"]),
            baseline_value=float(working["baseline_value"]),
            actual_model_output=float(working["actual_model_output"]) if working.get("actual_model_output") is not None else None,
            reconstructed_output=float(working["reconstructed_output"]) if working.get("reconstructed_output") is not None else None,
            additivity_abs_error=float(working["additivity_abs_error"]) if working.get("additivity_abs_error") is not None else None,
            top_increasing_factors=inc,
            top_decreasing_factors=dec,
            missing_features_count=int(working["missing_features_count"]) if working.get("missing_features_count") is not None else None,
            missing_features=missing_names,
        )

    if task == "multiclass":
        raw_classes = working.get("class_explanations", {})
        class_inputs: dict[str, ClassExplanationInput] = {}
        missing_names = _extract_missing_features_from_record(working)
        for cls_name, cls_data in raw_classes.items():
            inc = _convert_factors(cls_data.get("top_increasing_factors", []), "inc", output_unit)
            dec = _convert_factors(cls_data.get("top_decreasing_factors", []), "dec", output_unit)
            for f in inc + dec:
                if f.was_missing and f.feature not in missing_names:
                    missing_names.append(f.feature)
            class_inputs[cls_name] = ClassExplanationInput(
                class_name=cls_name,
                predicted_class_probability=float(cls_data["predicted_class_probability"])
                if cls_data.get("predicted_class_probability") is not None
                else None,
                baseline_value=float(cls_data["baseline_value"]),
                actual_model_output=float(cls_data["actual_model_output"])
                if cls_data.get("actual_model_output") is not None
                else None,
                reconstructed_output=float(cls_data["reconstructed_output"])
                if cls_data.get("reconstructed_output") is not None
                else None,
                output_space=output_space,  # type: ignore[arg-type]
                output_unit=output_unit,
                top_increasing_factors=inc,
                top_decreasing_factors=dec,
            )
        return LlmShapPayload(
            enrollment_ref=enrollment_ref,
            case_selection_tag=working.get("case_selection_tag"),
            cutoff_day=int(working["cutoff_day"]),
            task="multiclass",
            model_name=str(working["model"]),
            output_space=output_space,  # type: ignore[arg-type]
            output_unit=output_unit,
            predicted_outcome=str(working["predicted_outcome"]),
            predicted_probabilities={k: float(v) for k, v in (working.get("predicted_probabilities") or {}).items()} or None,
            class_explanations=class_inputs,
            missing_features_count=int(working["missing_features_count"]) if working.get("missing_features_count") is not None else None,
            missing_features=missing_names,
        )

    raise ValueError(f"Unsupported task type in SHAP record: {task!r}")


def _fmt_raw_value(val: Any) -> str:
    if val is None:
        return "missing"
    if isinstance(val, float):
        return f"{val:.2f}"
    return str(val)


def _select_primary_factors(payload: LlmShapPayload) -> tuple[list[LlmFactorInput], list[LlmFactorInput], str]:
    """Select the most informative factor list and target label for binary or multiclass summaries."""
    if payload.task == "binary":
        return payload.top_increasing_factors, payload.top_decreasing_factors, "at-risk"
    if payload.class_explanations:
        # Prefer the predicted class; for Pass/Distinction also keep Fail context in faculty summary.
        chosen_cls = payload.predicted_outcome if payload.predicted_outcome in payload.class_explanations else next(iter(payload.class_explanations))
        ce = payload.class_explanations[chosen_cls]
        return ce.top_increasing_factors, ce.top_decreasing_factors, f"'{chosen_cls}' class"
    return [], [], payload.predicted_outcome


def _format_missing_note(payload: LlmShapPayload) -> list[str]:
    notes: list[str] = []
    if payload.missing_features:
        notes.append(
            f"Missing input field(s) handled via training-set imputation (values were not assumed): {', '.join(payload.missing_features)}."
        )
    if payload.missing_features_count is not None and payload.missing_features_count > len(payload.missing_features):
        notes.append(
            f"Total missing feature count reported at Day {payload.cutoff_day}: {payload.missing_features_count}."
        )
    elif payload.missing_features_count == 0 and not payload.missing_features:
        notes.append("No missing input fields were reported for this enrollment at the cutoff.")
    elif payload.missing_features_count is None and not payload.missing_features:
        notes.append("Full missing-feature count was not recorded in this source artifact; no missingness was observed among displayed top factors.")
    return notes


def build_deterministic_fallback(
    payload: LlmShapPayload,
    audience: AudienceType,
) -> FacultyExplanationOutput | StudentExplanationOutput:
    """Create a strictly validated, non-causal deterministic fallback explanation without LLM calls."""
    inc, dec, target_label = _select_primary_factors(payload)
    missing_notes = _format_missing_note(payload)

    if payload.task == "binary":
        pred_prob = payload.predicted_at_risk_probability or 0.0
        base_prob = payload.baseline_value or 0.0
        if payload.output_space == "probability":
            overall_text = (
                f"[{payload.enrollment_ref}, Day {payload.cutoff_day}] Predicted outcome: {payload.predicted_outcome} "
                f"(model at-risk probability: {pred_prob * 100:.1f}%, training baseline: {base_prob * 100:.1f}%)."
            )
            evidence_text = (
                f"Statistical evidence (SHAP in probability space): compared with the training baseline "
                f"of {base_prob * 100:.1f}%, the listed features shifted the {payload.model_name} estimate "
                f"to {pred_prob * 100:.1f}%."
            )
            student_summary = (
                f"Based on course data recorded up to Day {payload.cutoff_day}, the model's current estimate is "
                f"{payload.predicted_outcome} (estimated risk probability: {pred_prob * 100:.1f}%, "
                f"compared with a typical baseline of {base_prob * 100:.1f}%). "
                "This is a statistical snapshot rather than a final grade, and you still have time to review your study routine."
            )
        else:
            overall_text = (
                f"[{payload.enrollment_ref}, Day {payload.cutoff_day}] Predicted outcome: {payload.predicted_outcome} "
                f"(raw_margin baseline: {base_prob:.4f} log-odds margin; not a probability)."
            )
            evidence_text = (
                "Statistical evidence (SHAP in raw log-odds margin space, not probabilities): listed SHAP values "
                "show how each feature shifted the log-odds margin relative to the training baseline."
            )
            student_summary = (
                f"Based on course data recorded up to Day {payload.cutoff_day}, the model's current estimate is "
                f"{payload.predicted_outcome} (measured using log-odds margin rather than percentages). "
                "This is an early statistical snapshot, not a final result."
            )
    else:
        prob_parts = (
            ", ".join(f"{cls}: {p * 100:.1f}%" for cls, p in payload.predicted_probabilities.items())
            if payload.predicted_probabilities
            else "unavailable"
        )
        if payload.output_space == "raw_margin":
            cls_exp = (payload.class_explanations or {}).get(payload.predicted_outcome)
            base_m = cls_exp.baseline_value if cls_exp else 0.0
            overall_text = (
                f"[{payload.enrollment_ref}, Day {payload.cutoff_day}] Predicted outcome: {payload.predicted_outcome}. "
                f"Model softmax class probabilities: {prob_parts}. "
                f"SHAP contributions are in log-odds margin units (baseline for '{payload.predicted_outcome}': {base_m:.4f} log-odds margin; NOT a probability)."
            )
            evidence_text = (
                "Statistical evidence (SHAP in raw log-odds margin space): feature attributions reflect shifts "
                "in raw log-odds margin for the target class relative to the training baseline, distinct from softmax class probabilities."
            )
            student_summary = (
                f"Up to Day {payload.cutoff_day}, the model's current estimate is {payload.predicted_outcome}. "
                "The detailed factor contributions below are measured in log-odds margin units (not percentages) "
                "and serve as an early check-in signal rather than a final grade."
            )
        else:
            overall_text = (
                f"[{payload.enrollment_ref}, Day {payload.cutoff_day}] Predicted outcome: {payload.predicted_outcome}. "
                f"Predicted class probabilities: {prob_parts}."
            )
            evidence_text = (
                f"Statistical evidence (SHAP in probability space): factor contributions below explain shifts "
                f"for the {target_label} outcome estimate relative to the training baseline."
            )
            student_summary = (
                f"Up to Day {payload.cutoff_day}, the model's current estimate is {payload.predicted_outcome}. "
                "Remember that this is an early statistical snapshot based on recorded activity and assessments so far, "
                "not a guarantee of your final outcome."
            )

    if audience == "faculty":
        inc_lines = [
            format_factor_statement(f.feature, f.raw_value, f.shap_value, payload.output_unit, target_label)
            for f in inc[:4]
        ] or ["No factors increasing the target estimate exceeded the display threshold."]
        dec_lines = [
            format_factor_statement(f.feature, f.raw_value, f.shap_value, payload.output_unit, target_label)
            for f in dec[:4]
        ] or ["No factors decreasing the target estimate exceeded the display threshold."]
        caveats = [
            "SHAP values reflect statistical model attributions and do NOT establish causal relationships.",
            "OULAD does not contain question text or student responses, so conceptual, formula, or calculation errors cannot be diagnosed.",
            "VLE click counts measure online platform engagement only, not classroom attendance.",
            (
                "Output space is raw_margin (log-odds margin); SHAP values and baselines are NOT probabilities or percentages."
                if payload.output_space == "raw_margin"
                else "Output space is probability; SHAP values represent additive shifts on the probability scale."
            ),
            CALIBRATION_WARNING,
            "Generated using deterministic rule-based fallback (no external LLM output used).",
        ]
        monitoring_actions = [
            "Schedule an optional check-in conversation to ask the student about current coursework progress and any barriers (separate from model attribution).",
            "Monitor upcoming assessment submissions and recent online platform engagement at the next review point.",
            "Verify whether any missing records reflect delayed data entry rather than lack of participation.",
        ]
        return FacultyExplanationOutput(
            predicted_outcome=payload.predicted_outcome,
            output_space=payload.output_space,
            overall_academic_risk=overall_text,
            statistical_evidence_summary=evidence_text,
            main_factors_increasing_risk=inc_lines,
            factors_decreasing_risk=dec_lines,
            important_missing_information=missing_notes,
            suggested_monitoring_actions=monitoring_actions,
            limitations_and_caveats=caveats,
        )

    # Student fallback — exclude sensitive static demographic attributes while keeping them in original_shap_payload
    unit_hint = "log-odds margin" if payload.output_space == "raw_margin" else "probability"
    student_inc = [f for f in inc if f.feature.lower() not in SENSITIVE_DEMOGRAPHIC_FEATURES]
    student_dec = [f for f in dec if f.feature.lower() not in SENSITIVE_DEMOGRAPHIC_FEATURES]
    omitted_demo_count = (len(inc) - len(student_inc)) + (len(dec) - len(student_dec))

    strengths = [
        (
            f"Your {f.label} ({_fmt_raw_value(f.raw_value)}) shifted the model's {target_label} estimate "
            f"favorably (SHAP {f.shap_value:+.4f} {unit_hint})."
            if not f.was_missing
            else f"The missing value for {f.label} (handled automatically by the model) shifted the estimate slightly favorably (SHAP {f.shap_value:+.4f} {unit_hint})."
        )
        for f in student_dec[:3]
    ] or ["Keep checking in regularly with your coursework as more activity is recorded."]

    attention = [
        (
            f"Your {f.label} ({_fmt_raw_value(f.raw_value)}) increased the model's {target_label} estimate "
            f"(SHAP {f.shap_value:+.4f} {unit_hint})."
            if not f.was_missing
            else f"The missing value for {f.label} (not yet recorded in the data) increased the model's {target_label} estimate (SHAP {f.shap_value:+.4f} {unit_hint})."
        )
        for f in student_inc[:3]
    ] or ["No major attention items stood out among the top listed factors."]

    next_steps = [
        "Review upcoming due dates on your official course calendar and plan time for remaining assessments.",
        "If helpful, reach out to your instructor or academic advisor to discuss study pacing and available official support.",
        "Continue checking your course's online platform regularly as new materials and feedback appear.",
    ]
    demo_note = (
        f" Static background/demographic factors ({omitted_demo_count} in the top displayed list) are omitted from student-facing feedback and retained separately for technical fairness audits."
        if omitted_demo_count > 0
        else " Static background/demographic factors are excluded from student-facing feedback and retained separately for technical fairness audits."
    )
    missing_text = " ".join(missing_notes).replace("missing_features", "missing input fields")
    note = (
        "Important note: this is a statistical estimate based on patterns in historical course data — it is not a guarantee "
        f"or a cause. {CALIBRATION_WARNING} Online platform activity is not classroom attendance, and this summary cannot identify specific "
        "conceptual, formula, or calculation errors."
        f"{demo_note} (Generated via deterministic fallback.)"
    )
    return StudentExplanationOutput(
        predicted_outcome=payload.predicted_outcome,
        output_space=payload.output_space,
        summary=student_summary,
        academic_strengths=strengths,
        areas_requiring_attention=attention,
        missing_information_note=missing_text,
        practical_next_steps=next_steps,
        important_note=note,
    )


class ExplanationGenerator:
    """Orchestrates sanitized SHAP payload -> LLM provider -> deterministic validation -> safe fallback."""

    def __init__(
        self,
        config: GroqExplanationConfig | OpenRouterExplanationConfig | None = None,
        client: Any | None = None,
        provider: BaseLlmProvider | None = None,
    ) -> None:
        self.config = config or GroqExplanationConfig.from_env()
        if provider is not None:
            self.provider: BaseLlmProvider = provider
        elif client is not None:
            # Backward compatibility for callers passing a GroqExplanationClient directly.
            self.provider = (
                client
                if isinstance(client, BaseLlmProvider)
                else GroqProvider(
                    self.config if isinstance(self.config, GroqExplanationConfig) else GroqExplanationConfig(),
                    client=client,
                )
            )
        else:
            self.provider = create_llm_provider(self.config)
        # Keep `.client` attribute pointing to active provider for backward compatibility.
        self.client = self.provider

    def generate(
        self,
        payload: LlmShapPayload,
        audience: AudienceType,
        forbidden_student_ids: Iterable[str] | None = None,
    ) -> GeneratedExplanation:
        """Generate a validated natural-language explanation for one enrollment & audience."""
        built = build_prompt(payload, audience=audience)
        now_iso = datetime.now(timezone.utc).isoformat()
        schema_cls = FacultyExplanationOutput if audience == "faculty" else StudentExplanationOutput
        json_schema = schema_cls.model_json_schema() if self.config.response_format_mode == "json_schema" else None

        rejected_validation: LlmValidationResult | None = None
        fallback_reason: str | None = None
        attempts = 0
        latency_ms: float | None = None
        usage: dict[str, int] | None = None
        rate_limit_events: list[dict[str, Any]] = []
        requested_model = self.provider.requested_model or (self.config.model or "")
        resolved_model = requested_model
        json_mode_used: bool | None = None
        provider_name = self.provider.provider_name

        try:
            completion = self.provider.generate_json(
                system_prompt=built.system_prompt,
                user_prompt=built.user_prompt,
                json_schema=json_schema,
            )
            attempts = completion.attempts
            latency_ms = completion.latency_ms
            usage = completion.usage
            rate_limit_events = list(completion.rate_limit_events)
            resolved_model = completion.model
            requested_model = getattr(completion, "requested_model", None) or requested_model
            json_mode_used = getattr(completion, "json_mode_used", True)
            provider_name = getattr(completion, "provider", None) or provider_name

            parsed_obj, val_res = validate_raw_response(
                completion.content,
                payload=payload,
                audience=audience,
                forbidden_student_ids=forbidden_student_ids,
            )
            if parsed_obj is not None and val_res.is_valid:
                source_label = (
                    "openrouter_api" if provider_name == "openrouter" else "groq_api"
                )
                meta = PromptMetadata(
                    prompt_version=built.prompt_version,
                    audience=audience,
                    provider=provider_name,
                    requested_model=requested_model or None,
                    model=resolved_model,
                    temperature=self.config.temperature,
                    max_tokens=self.config.max_tokens,
                    response_format_mode=self.config.response_format_mode,
                    json_mode_used=json_mode_used,
                    system_prompt_sha256=built.system_prompt_sha256,
                    user_prompt_sha256=built.user_prompt_sha256,
                    generated_at_utc=now_iso,
                    source=source_label,  # type: ignore[arg-type]
                    used_fallback=False,
                    fallback_reason=None,
                    attempts=attempts,
                    latency_ms=latency_ms,
                    token_usage=usage,
                    rate_limit_events=rate_limit_events,
                    calibration_status=CALIBRATION_STATUS,
                    calibration_warning=CALIBRATION_WARNING,
                    student_demographics_redacted=(audience == "student"),
                )
                return GeneratedExplanation(
                    enrollment_ref=payload.enrollment_ref,
                    audience=audience,
                    explanation=parsed_obj,
                    validation=val_res,
                    metadata=meta,
                    original_shap_payload=payload.model_copy(deep=True),
                    rejected_llm_validation=None,
                )

            rejected_validation = val_res
            codes = sorted({i.code for i in val_res.issues})
            fallback_reason = f"llm_validation_failed:{','.join(codes)}"
            logger.warning(
                "LLM explanation failed validation for %s (%s, provider=%s): %s",
                payload.enrollment_ref,
                audience,
                provider_name,
                fallback_reason,
            )
        except (ProviderConfigurationError, ProviderUnavailableError, ProviderResponseError) as exc:
            if isinstance(exc, ProviderUnavailableError):
                attempts = exc.attempts
                rate_limit_events = list(exc.rate_limit_events)
            fallback_reason = f"{type(exc).__name__}:{exc}"
            logger.warning(
                "LLM provider %r unavailable for %s (%s); using fallback=%s. Reason: %s",
                provider_name,
                payload.enrollment_ref,
                audience,
                self.config.allow_fallback,
                type(exc).__name__,
            )
            if not self.config.allow_fallback:
                raise

        if not self.config.allow_fallback:
            raise ProviderResponseError(
                f"LLM explanation rejected by validator for {payload.enrollment_ref} ({audience}, provider={provider_name}): {fallback_reason}"
            )

        fb_obj = build_deterministic_fallback(payload, audience=audience)
        fb_val = validate_explanation_object(
            fb_obj,
            payload=payload,
            forbidden_student_ids=forbidden_student_ids,
        )
        meta = PromptMetadata(
            prompt_version=built.prompt_version,
            audience=audience,
            provider=provider_name,
            requested_model=requested_model or None,
            model=resolved_model,
            temperature=self.config.temperature,
            max_tokens=self.config.max_tokens,
            response_format_mode=self.config.response_format_mode,
            json_mode_used=json_mode_used,
            system_prompt_sha256=built.system_prompt_sha256,
            user_prompt_sha256=built.user_prompt_sha256,
            generated_at_utc=now_iso,
            source="deterministic_fallback",
            used_fallback=True,
            fallback_reason=fallback_reason,
            attempts=attempts,
            latency_ms=latency_ms,
            token_usage=usage,
            rate_limit_events=rate_limit_events,
            calibration_status=CALIBRATION_STATUS,
            calibration_warning=CALIBRATION_WARNING,
            student_demographics_redacted=(audience == "student"),
        )
        return GeneratedExplanation(
            enrollment_ref=payload.enrollment_ref,
            audience=audience,
            explanation=fb_obj,
            validation=fb_val,
            metadata=meta,
            original_shap_payload=payload.model_copy(deep=True),
            rejected_llm_validation=rejected_validation,
        )

    def generate_pair(
        self,
        record: dict[str, Any],
        forbidden_student_ids: Iterable[str] | None = None,
    ) -> ExplanationPairResult:
        """Generate both faculty and student explanations while preserving the raw SHAP record untouched."""
        original_copy = copy.deepcopy(record)
        payload = build_payload_from_individual_record(record)
        faculty = self.generate(payload, audience="faculty", forbidden_student_ids=forbidden_student_ids)
        student = self.generate(payload, audience="student", forbidden_student_ids=forbidden_student_ids)
        return ExplanationPairResult(
            enrollment_ref=payload.enrollment_ref,
            cutoff_day=payload.cutoff_day,
            task=payload.task,
            model_name=payload.model_name,
            output_space=payload.output_space,
            faculty=faculty,
            student=student,
            original_shap_record=original_copy,
        )

