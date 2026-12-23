"""Isolated Engineering College API namespace (fail-closed until models are validated).

Strict domain isolation:
- NEVER imports OULAD schemas, OULAD prediction services, or legacy synthetic demo services.
- NEVER loads OULAD (.joblib) or synthetic demo (ml_pipeline/artifacts/) models.
- All prediction endpoints return HTTP 503 with error_code='MODEL_NOT_VALIDATED'.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from fastapi.responses import JSONResponse

DOMAIN_NAME = "engineering_college"
DOMAIN_HEADER = {"X-Domain": "engineering-college"}
NOT_VALIDATED_CODE = "MODEL_NOT_VALIDATED"
NOT_VALIDATED_MESSAGE = (
    "Engineering-college predictions are currently disabled. Real anonymized institutional "
    "data and a trained, validated engineering-college model are required before predictions "
    "can be generated. OULAD research models and legacy synthetic demo models are never used "
    "as fallbacks."
)

router = APIRouter(prefix="/api/engineering", tags=["engineering-college"])


def _blocked_prediction_response(scope: str) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        headers=DOMAIN_HEADER,
        content={
            "detail": {
                "error_code": NOT_VALIDATED_CODE,
                "domain": DOMAIN_NAME,
                "scope": scope,
                "message": NOT_VALIDATED_MESSAGE,
            }
        },
    )


@router.get("/health")
def engineering_health() -> dict[str, Any]:
    """Report engineering-college domain readiness (independent of OULAD and legacy demo)."""
    return {
        "domain": DOMAIN_NAME,
        "enabled": False,
        "status": "disabled",
        "error_code": NOT_VALIDATED_CODE,
        "models_validated": False,
        "models_loaded": False,
        "subject_level_ready": False,
        "semester_level_ready": False,
        "combined_analysis_ready": False,
        "bulk_prediction_ready": False,
        "message": NOT_VALIDATED_MESSAGE,
    }


@router.get("/status")
def engineering_status() -> dict[str, Any]:
    """Return capability gating status for future Indian engineering-college workflows."""
    return {
        "domain": DOMAIN_NAME,
        "status": "pending_institutional_validation",
        "error_code": NOT_VALIDATED_CODE,
        "models_validated": False,
        "real_institutional_data_available": False,
        "capabilities": {
            "subject_level_prediction": False,
            "semester_level_prediction": False,
            "combined_analysis": False,
            "bulk_prediction": False,
            "shap_explanations": False,
            "rule_based_recommendations": False,
        },
        "message": NOT_VALIDATED_MESSAGE,
    }


@router.get("/schema")
def engineering_schema() -> dict[str, Any]:
    """Return placeholder draft-status metadata (no finalized schema or OULAD fields)."""
    return {
        "domain": DOMAIN_NAME,
        "schema_status": "draft_not_finalized",
        "schema_version": None,
        "models_validated": False,
        "intended_scopes": ["subject_level", "semester_level", "combined"],
        "candidate_input_concepts": [
            "anonymous_student_id",
            "department",
            "academic_year",
            "semester",
            "subject",
            "subject_credits",
            "previous_semester_sgpa",
            "previous_backlogs",
            "attendance",
            "internal_assessment_marks",
            "assignment_performance",
            "quiz_performance",
            "laboratory_practical_performance",
        ],
        "fields": [],
        "notice": (
            "Engineering-college input schema is not finalized. Candidate concepts above are "
            "informational only and must not be mapped from OULAD or synthetic demo fields."
        ),
    }


@router.post("/subject/predict")
def predict_subject_blocked() -> JSONResponse:
    """Blocked until a subject-level engineering-college model is trained and validated."""
    return _blocked_prediction_response("subject_level")


@router.post("/semester/predict")
def predict_semester_blocked() -> JSONResponse:
    """Blocked until a semester-level engineering-college model is trained and validated."""
    return _blocked_prediction_response("semester_level")


@router.post("/combined/predict")
def predict_combined_blocked() -> JSONResponse:
    """Blocked until validated subject-level and semester-level models are available."""
    return _blocked_prediction_response("combined")


@router.post("/bulk/predict")
def predict_bulk_blocked() -> JSONResponse:
    """Blocked until validated engineering-college models and schema are finalized."""
    return _blocked_prediction_response("bulk")

