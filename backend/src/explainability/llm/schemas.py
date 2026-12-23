"""Pydantic v2 schemas for sanitized SHAP inputs, structured LLM outputs, and validation logs."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

OutputSpace = Literal["probability", "raw_margin"]
AudienceType = Literal["faculty", "student"]
TaskType = Literal["binary", "multiclass"]

SENSITIVE_DEMOGRAPHIC_FEATURES: frozenset[str] = frozenset(
    {
        "gender",
        "disability",
        "region",
        "imd_band",
        "age_band",
    }
)

PROHIBITED_INPUT_KEYS: frozenset[str] = frozenset(
    {
        "id_student",
        "student_id",
        "code_module",
        "code_presentation",
        "final_result",
        "target_binary_at_risk",
        "date_unregistration",
        "split_group_holdout",
        "split_group_kfold_5",
        "split_temporal_strict",
        "email",
        "phone",
        "name",
        "student_name",
    }
)


class _StrictBase(BaseModel):
    model_config = ConfigDict(extra="forbid", protected_namespaces=())


class LlmFactorInput(_StrictBase):
    """Single feature-level SHAP contribution sent to the LLM (no raw student identifiers)."""

    feature: str = Field(..., min_length=1)
    label: str = Field(..., min_length=1)
    raw_value: float | int | str | None = None
    shap_value: float
    direction: Literal["increases_target", "decreases_target"]
    was_missing: bool = False
    output_unit: str = Field(..., min_length=1)

    @field_validator("feature")
    @classmethod
    def _reject_prohibited_feature(cls, value: str) -> str:
        low = value.strip().lower()
        if low in PROHIBITED_INPUT_KEYS or "unreg" in low or "id_student" in low:
            raise ValueError(f"Prohibited identifier or target feature rejected: {value!r}")
        return value


class ClassExplanationInput(_StrictBase):
    """Per-class SHAP summary for multiclass explanations."""

    class_name: str = Field(..., min_length=1)
    predicted_class_probability: float | None = Field(default=None, ge=0.0, le=1.0)
    baseline_value: float
    actual_model_output: float | None = None
    reconstructed_output: float | None = None
    output_space: OutputSpace
    output_unit: str = Field(..., min_length=1)
    top_increasing_factors: list[LlmFactorInput] = Field(default_factory=list)
    top_decreasing_factors: list[LlmFactorInput] = Field(default_factory=list)


class LlmShapPayload(_StrictBase):
    """Sanitized, read-only structured SHAP input payload for LLM explanation generation."""

    enrollment_ref: str = Field(..., min_length=1)
    case_selection_tag: str | None = None
    cutoff_day: int = Field(..., ge=1)
    task: TaskType
    model_name: str = Field(..., min_length=1)
    output_space: OutputSpace
    output_unit: str = Field(..., min_length=1)
    predicted_outcome: str = Field(..., min_length=1)

    # Binary fields
    predicted_at_risk_probability: float | None = Field(default=None, ge=0.0, le=1.0)
    baseline_value: float | None = None
    actual_model_output: float | None = None
    reconstructed_output: float | None = None
    additivity_abs_error: float | None = None
    top_increasing_factors: list[LlmFactorInput] = Field(default_factory=list)
    top_decreasing_factors: list[LlmFactorInput] = Field(default_factory=list)

    # Multiclass fields
    predicted_probabilities: dict[str, float] | None = None
    class_explanations: dict[str, ClassExplanationInput] | None = None

    # Missingness context (None when source artifact did not record full missing count)
    missing_features_count: int | None = Field(default=None, ge=0)
    missing_features: list[str] = Field(default_factory=list)
    # Audit metadata: populated on sanitized student-facing views without exposing values
    omitted_demographic_features_count: int = Field(default=0, ge=0)

    @field_validator("enrollment_ref")
    @classmethod
    def _validate_anonymized_ref(cls, value: str) -> str:
        text = value.strip()
        low = text.lower()
        if "id_student" in low or text.isdigit():
            raise ValueError(
                "enrollment_ref must be an anonymized reference (e.g. ENROLL-D60-001), not a raw numeric student ID."
            )
        return text

    @field_validator("missing_features")
    @classmethod
    def _reject_prohibited_missing_feature(cls, items: list[str]) -> list[str]:
        for name in items:
            if name.strip().lower() in PROHIBITED_INPUT_KEYS:
                raise ValueError(f"Prohibited field in missing_features: {name!r}")
        return items

    def all_factor_inputs(self) -> list[LlmFactorInput]:
        factors: list[LlmFactorInput] = list(self.top_increasing_factors) + list(self.top_decreasing_factors)
        if self.class_explanations:
            for cls_exp in self.class_explanations.values():
                factors.extend(cls_exp.top_increasing_factors)
                factors.extend(cls_exp.top_decreasing_factors)
        return factors

    def allowed_feature_names(self) -> set[str]:
        names = {f.feature for f in self.all_factor_inputs()}
        names.update(self.missing_features)
        return names


class FacultyExplanationOutput(_StrictBase):
    """Structured natural-language explanation tailored for faculty."""

    predicted_outcome: str = Field(..., min_length=1)
    output_space: OutputSpace
    overall_academic_risk: str = Field(..., min_length=1)
    statistical_evidence_summary: str = Field(..., min_length=1)
    main_factors_increasing_risk: list[str] = Field(default_factory=list)
    factors_decreasing_risk: list[str] = Field(default_factory=list)
    important_missing_information: list[str] = Field(default_factory=list)
    suggested_monitoring_actions: list[str] = Field(default_factory=list)
    limitations_and_caveats: list[str] = Field(default_factory=list)


class StudentExplanationOutput(_StrictBase):
    """Structured natural-language explanation tailored for students."""

    predicted_outcome: str = Field(..., min_length=1)
    output_space: OutputSpace
    summary: str = Field(..., min_length=1)
    academic_strengths: list[str] = Field(default_factory=list)
    areas_requiring_attention: list[str] = Field(default_factory=list)
    missing_information_note: str = Field(..., min_length=1)
    practical_next_steps: list[str] = Field(default_factory=list)
    important_note: str = Field(..., min_length=1)


class ValidationIssue(_StrictBase):
    code: str
    severity: Literal["error", "warning"]
    message: str
    evidence: str | None = None


class LlmValidationResult(_StrictBase):
    """Result of deterministic factual and schema validation."""

    is_valid: bool
    issues: list[ValidationIssue] = Field(default_factory=list)
    checked_numbers_count: int = 0
    checked_features_count: int = 0
    missing_fields: list[str] = Field(default_factory=list)
    hallucinated_features: list[str] = Field(default_factory=list)
    numeric_mismatches: list[str] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    raw_margin_violations: list[str] = Field(default_factory=list)
    forbidden_claim_violations: list[str] = Field(default_factory=list)
    pii_violations: list[str] = Field(default_factory=list)
    demographic_violations: list[str] = Field(default_factory=list)
    contradictory_recommendations: list[str] = Field(default_factory=list)
    calibration_warning_present: bool = True
    untraced_evidence_items: list[str] = Field(default_factory=list)
    rejected_response_excerpt: str | None = None


class PromptMetadata(_StrictBase):
    """Reproducible metadata logged for every generated explanation."""

    prompt_version: str
    audience: AudienceType
    provider: str = "groq"
    requested_model: str | None = None
    model: str
    temperature: float
    max_tokens: int
    response_format_mode: str
    json_mode_used: bool | None = None
    system_prompt_sha256: str
    user_prompt_sha256: str
    generated_at_utc: str
    source: Literal["groq_api", "openrouter_api", "deterministic_fallback"]
    used_fallback: bool
    fallback_reason: str | None = None
    attempts: int = 0
    latency_ms: float | None = None
    token_usage: dict[str, int] | None = None
    rate_limit_events: list[dict[str, Any]] = Field(default_factory=list)
    calibration_status: Literal["uncalibrated"] = "uncalibrated"
    calibration_warning: str = (
        "Calibration limitation: the displayed model probabilities have not yet been independently "
        "calibrated and should be treated as relative model estimates rather than exact empirical frequencies."
    )
    student_demographics_redacted: bool = False


class GeneratedExplanation(_StrictBase):
    """Validated explanation paired with untouched SHAP input data and provenance metadata."""

    enrollment_ref: str
    audience: AudienceType
    explanation: FacultyExplanationOutput | StudentExplanationOutput
    validation: LlmValidationResult
    metadata: PromptMetadata
    original_shap_payload: LlmShapPayload
    rejected_llm_validation: LlmValidationResult | None = None


class ExplanationPairResult(_StrictBase):
    """Combined faculty + student explanations plus untouched original SHAP record."""

    enrollment_ref: str
    cutoff_day: int
    task: TaskType
    model_name: str
    output_space: OutputSpace
    faculty: GeneratedExplanation
    student: GeneratedExplanation
    original_shap_record: dict[str, Any]

