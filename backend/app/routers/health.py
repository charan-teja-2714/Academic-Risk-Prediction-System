"""Health check and OULAD model information endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.services.oulad_prediction_service import OuladModelLoadError, oulad_prediction_service

router = APIRouter(prefix="/api", tags=["health-and-model"])


@router.get("/health")
def health_check():
    if not oulad_prediction_service.is_loaded:
        try:
            oulad_prediction_service.ensure_loaded()
        except OuladModelLoadError:
            pass
    return oulad_prediction_service.get_health_status()


@router.get("/model-info")
def get_model_info():
    try:
        return oulad_prediction_service.get_model_info()
    except OuladModelLoadError as exc:
        raise HTTPException(status_code=503, detail=f"OULAD model artifacts unavailable: {exc}") from exc

