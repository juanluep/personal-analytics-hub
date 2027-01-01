"""GET /api/v1/weather (fase 4): serie diaria con procedencia (F06).

La observación de estación (AEMET) tiene preferencia sobre el reanálisis
cuando existe; ambos se listan con su fuente y nunca se presenta el modelo
como observación. Sol en segundos; presentación en horas (s/3600).
"""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_user_session
from app.api.exceptions import ApiError
from app.models import UserSession, WeatherDaily
from app.repositories.weather import get_weather_daily_range

router = APIRouter(prefix="/api/v1", tags=["weather"])

MAX_RANGE_DAYS = 400
OBSERVATION_DATASET = "station_observation"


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


def _row_payload(row: WeatherDaily) -> dict:
    return {
        "provider": row.provider,
        "dataset": row.dataset,
        "reference": row.reference_key,
        "mean_c": float(row.mean_c) if row.mean_c is not None else None,
        "min_c": float(row.min_c) if row.min_c is not None else None,
        "max_c": float(row.max_c) if row.max_c is not None else None,
        "precipitation_mm": float(row.precipitation_mm)
        if row.precipitation_mm is not None
        else None,
        "sunshine_seconds": row.sunshine_seconds,
        # Presentación en horas (docs/weather.md); None se mantiene None
        "sunshine_hours": round(row.sunshine_seconds / 3600, 2)
        if row.sunshine_seconds is not None
        else None,
        "radiation_mj_m2": float(row.radiation_mj_m2) if row.radiation_mj_m2 is not None else None,
        "humidity_mean_pct": float(row.humidity_mean_pct)
        if row.humidity_mean_pct is not None
        else None,
        "quality": row.quality,
        "revision": row.revision,
        "fetched_at": row.fetched_at.isoformat() if row.fetched_at else None,
    }


@router.get("/weather")
async def weather_series(
    start: date | None = Query(default=None),
    end: date | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    session: UserSession = Depends(get_user_session),
) -> dict:
    del session  # basta la sesión válida para leer
    try:
        start_date, end_date = _parse_range(start, end)
    except ValueError as exc:
        raise ApiError(422, "invalid_range", str(exc)) from None

    rows = await get_weather_daily_range(db, start_date, end_date)
    by_day: dict[date, list[WeatherDaily]] = {}
    for row in rows:
        by_day.setdefault(row.local_date, []).append(row)

    days = []
    missing_days = []
    cursor = start_date
    while cursor <= end_date:
        day_rows = by_day.get(cursor, [])
        if not day_rows:
            missing_days.append(cursor.isoformat())
            days.append({"date": cursor.isoformat(), "weather": None, "sources": []})
        else:
            # Preferencia: observación de estación sobre reanálisis (F06/T20)
            observations = [r for r in day_rows if r.dataset == OBSERVATION_DATASET]
            preferred = (
                observations[0] if observations else sorted(day_rows, key=lambda r: r.provider)[0]
            )
            days.append(
                {
                    "date": cursor.isoformat(),
                    "weather": _row_payload(preferred),
                    "sources": [
                        _row_payload(row) for row in sorted(day_rows, key=lambda r: r.provider)
                    ],
                }
            )
        cursor += timedelta(days=1)
    return {
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
        "days": days,
        "missing_days": missing_days,
    }
