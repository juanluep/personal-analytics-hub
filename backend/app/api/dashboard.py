"""GET /api/v1/dashboard: resumen diario agregado (docs/api.md, F10).

El ensamblado vive en ``app.analytics.summary`` y lo comparte con los
informes de fase 6 (misma forma, una sola fuente de verdad).
"""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.summary import build_days_summary
from app.api.deps import get_db, get_settings_dep, get_user_session
from app.api.exceptions import ApiError
from app.core.config import Settings
from app.models import UserSession

router = APIRouter(prefix="/api/v1", tags=["dashboard"])

MAX_RANGE_DAYS = 400


def _parse_range(start: date | None, end: date | None) -> tuple[date, date]:
    if end is None:
        end = date.today() - timedelta(days=1)
    if start is None:
        start = end - timedelta(days=6)
    if start > end:
        raise ValueError("start no puede ser posterior a end")
    if (end - start).days + 1 > MAX_RANGE_DAYS:
        raise ValueError(f"rango máximo de {MAX_RANGE_DAYS} días")
    return start, end


@router.get("/dashboard")
async def dashboard_summary(
    start: date | None = Query(default=None),
    end: date | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    session: UserSession = Depends(get_user_session),
    settings: Settings = Depends(get_settings_dep),
) -> dict:
    del session  # basta la sesión válida para leer
    try:
        start_date, end_date = _parse_range(start, end)
    except ValueError as exc:
        raise ApiError(422, "invalid_range", str(exc)) from None
    return await build_days_summary(db, start_date, end_date, settings.app_timezone)
