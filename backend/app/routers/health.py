"""Unified multi-domain health endpoint.

Reports independent status for:
1. OULAD Research Domain
2. Engineering College Domain (always disabled/not validated in this increment)
3. Legacy Synthetic Demo Domain (controlled by ENABLE_LEGACY_DEMO_API)

Does NOT report OULAD model availability as engineering-college model availability.
"""

from __future__ import annotations

from fastapi import APIRouter, Request

from app import config as app_config
from app.routers.engineering_api import engineering_health

router = APIRouter(prefix="/api", tags=["health"])


def _get_oulad_domain_status(enable_oulad: bool) -> dict:
    if not enable_oulad:
        return {
            "domain": "oulad_research",
            "enabled": False,
            "status": "disabled",
            "models_loaded": False,
            "checkpoints": [],
            "binary_models_count": 0,
            "multiclass_models_count": 0,
            "feature_count": 0,
            "dataset": "OULAD",
            "is_research_prototype": True,
            "probabilities_calibrated": False,
            "load_error": None,
        }

    # Lazy import ensures OULAD service module is untouched when disabled.
    from app.services.oulad_prediction_service import OuladModelLoadError, oulad_prediction_service

    if not oulad_prediction_service.is_loaded:
        try:
            oulad_prediction_service.ensure_loaded()
        except OuladModelLoadError:
            pass
    return {
        "domain": "oulad_research",
        "enabled": True,
        **oulad_prediction_service.get_health_status(),
    }


def _get_legacy_demo_domain_status(enable_legacy_demo: bool) -> dict:
    if not enable_legacy_demo:
        return {
            "domain": "legacy_synthetic_demo",
            "enabled": False,
            "status": "disabled",
            "is_demo_model": True,
            "note": (
                "Legacy synthetic college demo API is disabled. Set ENABLE_LEGACY_DEMO_API=true "
                "to enable it. Synthetic outputs never represent real engineering-college predictions."
            ),
        }
    return {
        "domain": "legacy_synthetic_demo",
        "enabled": True,
        "status": "enabled_demo_only",
        "is_demo_model": True,
        "note": (
            "Synthetic demo prototype only (synthetic_college_demo_v1). Never use as real "
            "engineering-college predictions."
        ),
    }


@router.get("/health")
def health_check(request: Request):
    flags = getattr(request.app.state, "domain_flags", {})
    enable_oulad = bool(flags.get("enable_oulad", app_config.ENABLE_OULAD_RESEARCH_API))
    enable_legacy_demo = bool(flags.get("enable_legacy_demo", app_config.ENABLE_LEGACY_DEMO_API))
    oulad_status = _get_oulad_domain_status(enable_oulad)
    eng_status = engineering_health()
    legacy_status = _get_legacy_demo_domain_status(enable_legacy_demo)

    # Top-level server status reflects API process availability (and OULAD load health only when enabled).
    top_status = "ok"
    if oulad_status["enabled"] and not oulad_status["models_loaded"]:
        top_status = "degraded"

    return {
        "status": top_status,
        "domains": {
            "oulad_research": oulad_status,
            "engineering_college": eng_status,
            "legacy_synthetic_demo": legacy_status,
        },
        # Backward-compatible top-level OULAD research fields for existing scripts/tests
        # (explicitly scoped to dataset='OULAD', is_research_prototype=True; never engineering readiness).
        "models_loaded": oulad_status["models_loaded"],
        "checkpoints": oulad_status["checkpoints"],
        "binary_models_count": oulad_status["binary_models_count"],
        "multiclass_models_count": oulad_status["multiclass_models_count"],
        "feature_count": oulad_status["feature_count"],
        "dataset": "OULAD",
        "is_research_prototype": True,
        "probabilities_calibrated": False,
        "load_error": oulad_status["load_error"],
    }
