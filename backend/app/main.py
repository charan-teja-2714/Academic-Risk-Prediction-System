"""FastAPI application entrypoint for Academic Performance Prediction Web Application."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import CORS_ORIGINS
from app.database import init_db
from app.routers import batches, health, oulad_api, schema, students, uploads
from app.services.oulad_prediction_service import OuladModelLoadError, oulad_prediction_service
from app.services.schema_service import ensure_schema_seeded

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    ensure_schema_seeded()
    # Warm up and cache all 8 saved OULAD model pipelines once at startup (no retraining).
    try:
        oulad_prediction_service.ensure_loaded()
    except OuladModelLoadError as exc:
        logger.error("Failed to load OULAD models at startup: %s", exc)
    yield


app = FastAPI(
    title="OULAD Academic Performance Prediction API",
    description=(
        "Web API for individual and bulk Excel/CSV academic risk and outcome prediction "
        "using pre-trained OULAD XGBoost and Balanced Random Forest pipelines. "
        "Research prototype — risk scores are uncalibrated; no external LLM or SHAP calls."
    ),
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred while processing the request."},
    )


app.include_router(health.router)
app.include_router(oulad_api.router)
app.include_router(schema.router)
app.include_router(uploads.router)
app.include_router(batches.router)
app.include_router(students.router)

