"""Health endpoints (docs/api.md): sin detalles internos ni secretos."""

from __future__ import annotations

from fastapi import APIRouter, Request
from sqlalchemy import text

from app.api.exceptions import ApiError

router = APIRouter(tags=["health"])


@router.get("/health/live")
async def live() -> dict:
    """Liveness mínima."""
    return {"status": "ok"}


@router.get("/health/ready")
async def ready(request: Request) -> dict:
    """Readiness: comprueba la base de datos sin exponer detalles."""
    factory = request.app.state.session_factory
    try:
        async with factory() as session:
            await session.execute(text("SELECT 1"))
    except Exception:
        raise ApiError(503, "db_unavailable", "Base de datos no disponible") from None
    return {"status": "ok", "checks": {"database": "ok"}}
