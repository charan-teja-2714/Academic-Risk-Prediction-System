"""FastAPI application entrypoint with separated API domains.

Domains:
1. OULAD Research Domain (/api/oulad/*, plus deprecated /api/* aliases when enabled)
2. Engineering College Domain (/api/engineering/* — strictly disabled/503 until validated)
3. Legacy Synthetic Demo Domain (/api/{schema,uploads,batches,students} — gated by ENABLE_LEGACY_DEMO_API)
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import config as app_config
from app.database import init_db
from app.routers import engineering_api, health

logger = logging.getLogger(__name__)

_LEGACY_OULAD_PREFIXES: tuple[str, ...] = (
    "/api/predict",
    "/api/bulk",
    "/api/history",
    "/api/model-info",
)
_LEGACY_DEMO_PREFIXES: tuple[str, ...] = (
    "/api/schema",
    "/api/uploads",
    "/api/batches",
    "/api/students",
)


def _is_path_match(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(prefix + "/")


def create_app(
    *,
    enable_oulad: bool | None = None,
    enable_oulad_aliases: bool | None = None,
    enable_legacy_demo: bool | None = None,
) -> FastAPI:
    oulad_enabled = app_config.ENABLE_OULAD_RESEARCH_API if enable_oulad is None else enable_oulad
    aliases_enabled = (
        app_config.ENABLE_LEGACY_OULAD_ROOT_ALIASES
        if enable_oulad_aliases is None
        else enable_oulad_aliases
    )
    legacy_demo_enabled = (
        app_config.ENABLE_LEGACY_DEMO_API if enable_legacy_demo is None else enable_legacy_demo
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if oulad_enabled or legacy_demo_enabled:
            init_db()
        if legacy_demo_enabled:
            from app.services.schema_service import ensure_schema_seeded

            ensure_schema_seeded()
        if oulad_enabled:
            # Warm up and cache all 8 saved OULAD model pipelines once at startup (no retraining).
            from app.services.oulad_prediction_service import (
                OuladModelLoadError,
                oulad_prediction_service,
            )

            try:
                oulad_prediction_service.ensure_loaded()
            except OuladModelLoadError as exc:
                logger.error("Failed to load OULAD models at startup: %s", exc)
        yield

    application = FastAPI(
        title="Academic Performance Prediction API",
        description=(
            "Backend API with separated domains: "
            "(1) OULAD Research Prototype (/api/oulad/* — uncalibrated UK online-learning models), "
            "(2) Engineering College (/api/engineering/* — disabled until validated on real institutional data), "
            "(3) Legacy Synthetic Demo (disabled unless ENABLE_LEGACY_DEMO_API=true)."
        ),
        version="2.1.0",
        lifespan=lifespan,
    )
    application.state.domain_flags = {
        "enable_oulad": oulad_enabled,
        "enable_oulad_aliases": aliases_enabled,
        "enable_legacy_demo": legacy_demo_enabled,
    }

    application.add_middleware(
        CORSMiddleware,
        allow_origins=app_config.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def domain_headers_middleware(request: Request, call_next):
        path = request.url.path
        response = await call_next(request)
        if _is_path_match(path, "/api/engineering"):
            response.headers.setdefault("X-Domain", "engineering-college")
        elif _is_path_match(path, "/api/oulad"):
            response.headers.setdefault("X-Domain", "oulad-research")
        elif any(_is_path_match(path, p) for p in _LEGACY_OULAD_PREFIXES):
            response.headers.setdefault("X-Domain", "oulad-research")
            response.headers["Deprecation"] = "true"
            successor = path.replace("/api/", "/api/oulad/", 1)
            response.headers["Link"] = f'<{successor}>; rel="successor-version"'
        elif any(_is_path_match(path, p) for p in _LEGACY_DEMO_PREFIXES):
            response.headers.setdefault("X-Domain", "legacy-synthetic-demo")
            response.headers["Deprecation"] = "true"
        return response

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "An internal server error occurred while processing the request."},
        )

    # Always mount unified health endpoint and isolated (fail-closed) engineering router.
    application.include_router(health.router)
    application.include_router(engineering_api.router)

    # Conditionally import and mount OULAD research router (and optional deprecated root aliases).
    if oulad_enabled:
        from app.routers import oulad_api

        application.include_router(oulad_api.router)
        if aliases_enabled:
            application.include_router(oulad_api.legacy_router)

    # Conditionally import and mount legacy synthetic demo routers only when explicitly enabled.
    if legacy_demo_enabled:
        from app.routers import batches, schema, students, uploads

        application.include_router(schema.router)
        application.include_router(uploads.router)
        application.include_router(batches.router)
        application.include_router(students.router)

    return application


app = create_app()
