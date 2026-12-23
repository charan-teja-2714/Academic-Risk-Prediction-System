"""Configurable academic data schema endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.models.schemas import AcademicSchemaConfig
from app.services.schema_service import (
    get_active_schema,
    reset_schema_to_default,
    update_active_schema,
)

router = APIRouter(prefix="/api/schema", tags=["schema"])


@router.get("")
def read_schema():
    return get_active_schema()


@router.put("")
def save_schema(payload: AcademicSchemaConfig):
    try:
        return update_active_schema(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/reset")
def reset_schema():
    return reset_schema_to_default()

