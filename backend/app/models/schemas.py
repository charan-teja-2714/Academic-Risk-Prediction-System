"""Strict Pydantic request/response schemas for the Academic Risk Prediction API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SchemaColumnConfig(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    name: str
    display_name: str
    role: Literal["identifier", "metadata", "feature"]
    data_type: Literal["string", "float", "int"]
    required: bool = False
    unique: bool = False
    is_attendance: bool = False
    integer_only: bool = False
    min_value: float | None = None
    max_value: float | None = None
    model_min: float | None = None
    model_max: float | None = None
    unit: str = ""
    aliases: list[str] = Field(default_factory=list)
    description: str = ""

    @field_validator("max_value")
    @classmethod
    def check_bounds(cls, v: float | None, info) -> float | None:
        min_v = info.data.get("min_value")
        if v is not None and min_v is not None and v <= min_v:
            raise ValueError(f"max_value ({v}) must be greater than min_value ({min_v})")
        return v


class AcademicSchemaConfig(BaseModel):
    schema_version: str = "1.0.0"
    schema_name: str = "Default College Academic Schema"
    description: str = ""
    max_file_size_mb: int = Field(default=10, ge=1, le=50)
    allowed_extensions: list[str] = Field(default_factory=lambda: [".xlsx"])
    max_missing_required_pct_warning: float = Field(default=20.0, ge=0.0, le=100.0)
    allow_imputation_for_missing_features: bool = True
    target_column: str = "final_exam_score"
    risk_labels: list[str] = Field(default_factory=lambda: ["Low", "Moderate", "High"])
    risk_thresholds_documentation: dict[str, Any] = Field(default_factory=dict)
    columns: list[SchemaColumnConfig]


class ValidationIssue(BaseModel):
    severity: Literal["error", "warning", "info"]
    rule: str
    column: str | None = None
    row: int | None = None  # 1-indexed Excel row number
    student_id: str | None = None
    value: str | None = None
    message: str


class ValidationCheckSummary(BaseModel):
    check_name: str
    rule_code: str
    status: Literal["passed", "warning", "failed"]
    issue_count: int
    summary: str


class ColumnMappingEntry(BaseModel):
    canonical_name: str
    display_name: str
    role: str
    required: bool
    matched_header: str | None
    match_type: Literal["exact", "alias", "override", "missing"]
    raw_range: str | None = None
    scale_conversion: str | None = None


class UploadValidationResponse(BaseModel):
    upload_id: str
    filename: str
    file_size_bytes: int
    available_sheets: list[str]
    selected_sheet: str | None
    is_demo: bool
    total_rows: int
    valid_row_count: int
    rows_with_errors: int
    rows_with_warnings: int
    error_count: int
    warning_count: int
    can_process: bool
    status: Literal["validated", "invalid", "processed"]
    checks: list[ValidationCheckSummary]
    column_mappings: list[ColumnMappingEntry]
    available_headers: list[str]
    extra_columns: list[str]
    scale_conversions: list[str]
    issues: list[ValidationIssue]
    issues_truncated: bool = False
    preview_rows: list[dict[str, Any]]
    schema_version: str
    created_at: str


class RevalidateRequest(BaseModel):
    sheet_name: str | None = None
    column_overrides: dict[str, str] = Field(default_factory=dict)


class ProcessUploadRequest(BaseModel):
    batch_label: str | None = None


class RiskDistributionCounts(BaseModel):
    Low: int
    Moderate: int
    High: int


class BatchSummaryResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    batch_id: str
    upload_id: str | None
    label: str
    filename: str
    model_version: str
    classifier_algorithm: str
    regressor_algorithm: str
    is_demo: bool
    academic_level: str
    dataset_source_label: str
    disclaimer: str
    schema_version: str
    student_count: int
    risk_counts: RiskDistributionCounts
    avg_predicted_score: float
    avg_attendance_pct: float | None
    imputed_cell_count: int
    score_histogram: list[dict[str, Any]]
    program_breakdown: list[dict[str, Any]]
    scatter_points: list[dict[str, Any]]
    mean_abs_shap_global: list[dict[str, Any]]
    created_at: str


class StudentListItem(BaseModel):
    record_id: int
    batch_id: str
    student_id: str
    student_name: str
    program: str | None
    semester: str | None
    section: str | None
    attendance_pct: float | None
    internal_assessment_1: float | None
    internal_assessment_2: float | None
    assignment_avg: float | None
    quiz_avg: float | None
    lab_score: float | None
    previous_gpa: float | None
    prior_backlogs: float | None
    predicted_final_score: float
    predicted_risk_category: Literal["Low", "Moderate", "High"]
    prob_low: float
    prob_moderate: float
    prob_high: float
    elevated_risk_prob: float
    top_risk_driver: str | None
    top_protective_driver: str | None
    has_imputed_values: bool


class PaginatedStudentsResponse(BaseModel):
    batch_id: str
    total: int
    page: int
    page_size: int
    available_programs: list[str]
    available_sections: list[str]
    items: list[StudentListItem]


class ShapFeatureContribution(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    feature: str
    display_name: str
    raw_value: float | None
    model_value: float | None
    unit: str
    was_imputed: bool
    shap_value: float
    direction: Literal["increases_risk", "reduces_risk", "increases_score", "reduces_score", "neutral"]


class StudentDetailResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    record_id: int
    batch_id: str
    batch_label: str
    filename: str
    is_demo: bool
    disclaimer: str
    model_version: str
    classifier_algorithm: str
    regressor_algorithm: str
    student_id: str
    student_name: str
    program: str | None
    semester: str | None
    section: str | None
    raw_features: dict[str, float | None]
    normalized_features: dict[str, float | None]
    feature_metadata: dict[str, dict[str, Any]]
    imputed_fields: list[str]
    predicted_final_score: float
    predicted_risk_category: Literal["Low", "Moderate", "High"]
    probabilities: dict[str, float]
    elevated_risk_prob: float
    classifier_explainer: str
    classifier_output_unit: str
    classifier_base_values: dict[str, float]
    classifier_contributions_by_class: dict[str, list[ShapFeatureContribution]]
    regressor_explainer: str
    regressor_output_unit: str
    regressor_base_value: float
    regressor_contributions: list[ShapFeatureContribution]
    risk_increasing_factors: list[ShapFeatureContribution]
    risk_reducing_factors: list[ShapFeatureContribution]
    created_at: str

