"""Aplicación FastAPI de PAH (fase 1).

- Health público y rutas privadas bajo sesión + CSRF.
- Errores estructurados ``{code, message, details}`` sin datos privados.
- Registro por petición con identificador; nunca se registran secretos.
"""

from __future__ import annotations

import secrets
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api import (
    activity,
    auth,
    climate,
    dashboard,
    energy,
    health,
    places,
    power,
    reports,
    settings_api,
    sources,
    visits,
    weather,
)
from app.api.rate_limit import LoginRateLimiter
from app.core.config import Settings, get_settings
from app.core.db import build_db_engine, build_session_factory
from app.core.logging import configure_logging


def create_app(settings: Settings | None = None) -> FastAPI:
    """Fábrica de la aplicación; permite inyectar ajustes en pruebas."""
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = build_db_engine(settings)
        app.state.settings = settings
        app.state.session_factory = build_session_factory(engine)
        app.state.login_rate_limiter = LoginRateLimiter()
        try:
            yield
        finally:
            await engine.dispose()

    app = FastAPI(
        title="Personal Analytics Hub API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None,  # privado: sin superficie pública en fase 1
        redoc_url=None,
        openapi_url=None,
    )

    @app.middleware("http")
    async def request_logging(request: Request, call_next):  # type: ignore[no-untyped-def]
        request_id = secrets.token_hex(8)
        started = time.perf_counter()
        response = await call_next(request)
        duration_ms = int((time.perf_counter() - started) * 1000)
        # Sin query string: los tokens nunca viajan en URL, pero por prudencia
        # solo se registra método y ruta.
        import logging

        logging.getLogger("pah.api").info(
            "%s %s -> %s",
            request.method,
            request.url.path,
            response.status_code,
            extra={
                "run_id": request_id,
                "status": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        response.headers["X-Request-ID"] = request_id
        return response

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        if isinstance(exc.detail, dict):
            body = exc.detail
        else:
            body = {"code": "error", "message": str(exc.detail), "details": {}}
        return JSONResponse(status_code=exc.status_code, content=body)

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "code": "validation_error",
                "message": "Petición inválida",
                "details": {"errors": exc.errors()[:10]},
            },
        )

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(sources.router)
    app.include_router(energy.router)
    app.include_router(climate.router)
    app.include_router(activity.router)
    app.include_router(visits.router)
    app.include_router(places.router)
    app.include_router(weather.router)
    app.include_router(dashboard.router)
    app.include_router(power.router)
    app.include_router(settings_api.router)
    app.include_router(reports.router)
    return app


app = create_app()
