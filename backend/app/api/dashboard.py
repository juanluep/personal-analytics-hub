"""GET /api/v1/dashboard: resumen diario agregado (docs/api.md, F10).

Forma equivalente a ``examples/daily-summary.example.json``: por día,
actividad, visitas, climatización, energía y meteorología, cada bloque con
su calidad. Las ausencias llegan como null, nunca como cero.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_settings_dep, get_user_session
from app.api.exceptions import ApiError
from app.core.config import Settings
from app.models import (
    ActivityDaily,
    ClimateDaily,
    EnergyDaily,
    UserSession,
    Visit,
    WeatherDaily,
)
from app.repositories.analytics import get_climate_intervals_range

router = APIRouter(prefix="/api/v1", tags=["dashboard"])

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


def _union_seconds_intervals(intervals) -> int:  # type: ignore[no-untyped-def]
    from app.analytics.climate import union_seconds

    return union_seconds(intervals)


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

    # Reagrupa energía por (día, métrica) directamente de la consulta
    energy_by_day: dict[date, dict[str, EnergyDaily]] = defaultdict(dict)
    for row in (
        await db.execute(
            select(EnergyDaily).where(
                EnergyDaily.local_date >= start_date,
                EnergyDaily.local_date <= end_date,
                EnergyDaily.metric_key.in_(
                    [
                        "production_kwh",
                        "import_kwh",
                        "export_kwh",
                        "home_kwh",
                        "self_consumed_kwh",
                        "self_consumption_pct",
                        "self_sufficiency_pct",
                    ]
                ),
            )
        )
    ).scalars():
        energy_by_day[row.local_date][row.metric_key] = row

    activity_rows = {
        row.local_date: row
        for row in (
            await db.execute(
                select(ActivityDaily).where(
                    ActivityDaily.local_date >= start_date,
                    ActivityDaily.local_date <= end_date,
                )
            )
        ).scalars()
    }

    climate_rows: dict[date, list[ClimateDaily]] = defaultdict(list)
    for row in (
        await db.execute(
            select(ClimateDaily).where(
                ClimateDaily.local_date >= start_date,
                ClimateDaily.local_date <= end_date,
            )
        )
    ).scalars():
        climate_rows[row.local_date].append(row)

    intervals_by_day: dict[date, list] = defaultdict(list)
    for row in await get_climate_intervals_range(db, start_date, end_date):
        from app.analytics.climate import Interval as ClimateIntervalValue

        intervals_by_day[row.local_date].append(
            ClimateIntervalValue(start=row.start_at, end=row.end_at, mode=row.mode)
        )

    visits_rows = list(
        await db.execute(
            select(Visit.local_date, Visit.status, Visit.place_id).where(
                Visit.local_date >= start_date, Visit.local_date <= end_date
            )
        )
    )
    visits_by_day: dict[date, dict[str, int]] = defaultdict(
        lambda: {"confirmed": 0, "probable": 0, "pending": 0, "discarded": 0}
    )
    places_by_day: dict[date, set[int | None]] = defaultdict(set)
    for local_date, status, place_id in visits_rows:
        visits_by_day[local_date][status] = visits_by_day[local_date].get(status, 0) + 1
        if status == "confirmed" and place_id is not None:
            places_by_day[local_date].add(place_id)

    weather_rows: dict[date, list[WeatherDaily]] = defaultdict(list)
    for row in (
        await db.execute(
            select(WeatherDaily)
            .where(
                WeatherDaily.local_date >= start_date,
                WeatherDaily.local_date <= end_date,
            )
            .order_by(WeatherDaily.local_date, WeatherDaily.provider)
        )
    ).scalars():
        weather_rows[row.local_date].append(row)

    days = []
    missing_days = []
    cursor = start_date
    while cursor <= end_date:
        energy = energy_by_day.get(cursor, {})
        activity = activity_rows.get(cursor)
        day_climate = climate_rows.get(cursor, [])
        day_visits = visits_by_day.get(cursor)
        day_weather = weather_rows.get(cursor, [])

        equipment_seconds = sum(row.on_seconds or 0 for row in day_climate)
        any_on = _union_seconds_intervals(intervals_by_day.get(cursor, []))
        climate_energy = [row.energy_kwh for row in day_climate if row.energy_kwh is not None]
        climate_quality: list[str] = []
        for row in day_climate:
            for flag in row.quality:
                if flag not in climate_quality:
                    climate_quality.append(flag)

        preferred_weather = None
        if day_weather:
            observations = [r for r in day_weather if r.dataset == OBSERVATION_DATASET]
            preferred_weather = observations[0] if observations else day_weather[0]

        has_any_data = bool(energy or activity or day_climate or day_visits or day_weather)
        if not has_any_data:
            missing_days.append(cursor.isoformat())

        days.append(
            {
                "date": cursor.isoformat(),
                "activity": {
                    "office": activity.office if activity else None,
                    "remote_work": activity.remote_work if activity else None,
                    "pilates": activity.pilates if activity else None,
                    "pilates_sessions": activity.pilates_sessions if activity else None,
                    "quality": activity.quality if activity else ["missing"],
                    "manual_override": activity.manual_override if activity else False,
                },
                "visits": {
                    **(day_visits or {}),
                    "unique_places": len(places_by_day.get(cursor, set())),
                },
                "climate": {
                    "equipment_seconds": equipment_seconds,
                    "any_on_seconds": any_on,
                    "energy_kwh": float(sum(climate_energy)) if climate_energy else None,
                    # F04: compresor sin validar -> NULL, no cero
                    "compressor_seconds": None,
                    "quality": climate_quality or ["missing"],
                },
                "energy": {
                    key: (float(row.value_kwh) if row.value_kwh is not None else None)
                    for key, row in energy.items()
                }
                or None,
                "weather": {
                    "mean_c": float(preferred_weather.mean_c)
                    if preferred_weather and preferred_weather.mean_c is not None
                    else None,
                    "source": preferred_weather.provider if preferred_weather else None,
                    "dataset": preferred_weather.dataset if preferred_weather else None,
                },
            }
        )
        cursor += timedelta(days=1)

    return {
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
        "timezone": settings.app_timezone,
        "days": days,
        "missing_days": missing_days,
    }
