"""GET /api/v1/climate: equipos, energía, horas y calidad por día.

Incluye horas-equipo por separado y el tiempo de la casa como unión de
intervalos (T09). ``compressor_seconds`` es siempre NULL hasta validación
física (T10).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.climate import Interval, union_seconds
from app.api.deps import get_db, get_settings_dep, get_user_session
from app.api.exceptions import ApiError
from app.core.config import Settings
from app.models import ClimateDaily, UserSession
from app.repositories.analytics import get_climate_daily_range, get_climate_intervals_range

router = APIRouter(prefix="/api/v1", tags=["climate"])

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


@router.get("/climate")
async def climate_series(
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

    daily_rows = await get_climate_daily_range(db, start_date, end_date)
    interval_rows = await get_climate_intervals_range(db, start_date, end_date)

    daily_by_day: dict[date, list[ClimateDaily]] = defaultdict(list)
    for row in daily_rows:
        daily_by_day[row.local_date].append(row)

    intervals_by_day: dict[date, list[Interval]] = defaultdict(list)
    for row in interval_rows:
        intervals_by_day[row.local_date].append(
            Interval(start=row.start_at, end=row.end_at, mode=row.mode)
        )

    tz_name = settings.app_timezone
    days = []
    missing_days = []
    cursor = start_date
    while cursor <= end_date:
        day_rows = sorted(daily_by_day.get(cursor, []), key=lambda r: r.equipment_key)
        if not day_rows:
            missing_days.append(cursor.isoformat())
        days.append(
            {
                "date": cursor.isoformat(),
                "equipments": [
                    {
                        "key": row.equipment_key,
                        "on_seconds": row.on_seconds,
                        "was_on": row.was_on,
                        "energy_kwh": float(row.energy_kwh) if row.energy_kwh is not None else None,
                        "compressor_seconds": row.compressor_seconds,
                        "coverage": float(row.coverage) if row.coverage is not None else None,
                        "quality": row.quality,
                    }
                    for row in day_rows
                ],
                # Tiempo de la casa: unión de intervalos de todos los equipos
                "house_any_on_seconds": union_seconds(intervals_by_day.get(cursor, [])),
            }
        )
        cursor += timedelta(days=1)
    return {
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
        "timezone": tz_name,
        "days": days,
        "missing_days": missing_days,
    }
