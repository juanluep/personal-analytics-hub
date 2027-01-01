"""Persistencia meteorológica (fase 4): upsert idempotente con revisión.

T20: re-fetch de un día actualiza los valores y sube ``revision`` solo si
cambian; la procedencia (proveedor/dataset/referencia) se conserva siempre.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.connectors.weather.open_meteo import DailyWeather
from app.models import WeatherDaily

VALUE_FIELDS = (
    "mean_c",
    "min_c",
    "max_c",
    "precipitation_mm",
    "sunshine_seconds",
    "radiation_mj_m2",
    "humidity_mean_pct",
)


def _row_values(day: DailyWeather) -> dict:
    return {
        "mean_c": day.mean_c,
        "min_c": day.min_c,
        "max_c": day.max_c,
        "precipitation_mm": day.precipitation_mm,
        "sunshine_seconds": day.sunshine_seconds,
        "radiation_mj_m2": day.radiation_mj_m2,
        "humidity_mean_pct": day.humidity_mean_pct,
    }


async def upsert_weather_day(
    db: AsyncSession,
    *,
    provider: str,
    dataset: str,
    reference_key: str,
    quality: list[str],
    day: DailyWeather,
) -> str:
    """Inserta o actualiza un día meteorológico. Devuelve inserted/updated/unchanged."""
    values = _row_values(day)
    stmt = select(WeatherDaily).where(
        WeatherDaily.local_date == day.local_date,
        WeatherDaily.provider == provider,
        WeatherDaily.dataset == dataset,
        WeatherDaily.reference_key == reference_key,
    )
    existing = (await db.execute(stmt)).scalar_one_or_none()
    if existing is None:
        db.add(
            WeatherDaily(
                local_date=day.local_date,
                provider=provider,
                dataset=dataset,
                reference_key=reference_key,
                quality=quality,
                revision=0,
                **values,
            )
        )
        await db.flush()
        return "inserted"

    changed = any(getattr(existing, field) != values[field] for field in VALUE_FIELDS)
    for field, value in values.items():
        setattr(existing, field, value)
    existing.quality = quality
    existing.fetched_at = datetime.now(UTC)
    if changed:
        # T20: la observación que llega después actualiza métrica y revisión
        existing.revision += 1
        await db.flush()
        return "updated"
    await db.flush()
    return "unchanged"


async def get_weather_daily_range(db: AsyncSession, start: date, end: date) -> list[WeatherDaily]:
    stmt = (
        select(WeatherDaily)
        .where(WeatherDaily.local_date >= start, WeatherDaily.local_date <= end)
        .order_by(WeatherDaily.local_date.asc(), WeatherDaily.provider.asc())
    )
    return list((await db.execute(stmt)).scalars())
