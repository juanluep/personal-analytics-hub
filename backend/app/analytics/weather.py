"""Sincronización meteorológica diaria (fase 4, docs/weather.md).

- Open-Meteo: ventana reconsultable de N días hasta ayer; cada día se
  etiqueta como reanálisis del modelo (``estimated``), guardando la rejilla
  real. Nunca se presenta como observación de estación (F06).
- AEMET: solo con clave y estación confirmadas por el usuario; sus días se
  almacenan con procedencia propia y coexisten con el reanálisis (T20).
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.connectors.weather.aemet import AemetClient, default_requery_window
from app.connectors.weather.errors import WeatherConnectorError
from app.connectors.weather.open_meteo import OpenMeteoArchiveClient
from app.core.config import Settings
from app.models import CollectionRun
from app.repositories.weather import upsert_weather_day

logger = logging.getLogger("pah.weather")

OPEN_METEO_PROVIDER = "open_meteo"
AEMET_PROVIDER = "aemet"


async def sync_open_meteo(
    db: AsyncSession,
    settings: Settings,
    client: OpenMeteoArchiveClient,
    *,
    today: date,
) -> dict:
    """Reconsulta la ventana configurable y hace upsert por día."""
    run = CollectionRun(job_key="weather_open_meteo", counts={}, status="running")
    db.add(run)
    await db.flush()

    start, end = default_requery_window(today, settings.weather_requery_days)
    response = await client.fetch_daily(
        start=start,
        end=end,
        latitude=settings.weather_lat,
        longitude=settings.weather_lon,
        timezone=settings.app_timezone,
        model=settings.open_meteo_model,
    )
    dataset = settings.open_meteo_model or "reanalysis_unspecified"
    reference = f"grid:{response.grid_latitude:.4f},{response.grid_longitude:.4f}"

    inserted = updated = unchanged = 0
    partial_days = 0
    for day in response.days:
        quality = ["estimated"]  # modelo/reanálisis, no estación (F06)
        values = (
            day.mean_c,
            day.min_c,
            day.max_c,
            day.precipitation_mm,
            day.sunshine_seconds,
            day.radiation_mj_m2,
        )
        if all(value is None for value in values):
            quality = ["missing"]
        elif any(value is None for value in values):
            quality.append("partial")
            partial_days += 1
        outcome = await upsert_weather_day(
            db,
            provider=OPEN_METEO_PROVIDER,
            dataset=dataset,
            reference_key=reference,
            quality=quality,
            day=day,
        )
        if outcome == "inserted":
            inserted += 1
        elif outcome == "updated":
            updated += 1
        else:
            unchanged += 1

    counts = {
        "provider": OPEN_METEO_PROVIDER,
        "window": f"{start.isoformat()}..{end.isoformat()}",
        "inserted": inserted,
        "updated": updated,
        "unchanged": unchanged,
        "missing_dates": len(response.missing_dates),
        "partial_days": partial_days,
        "reference": reference,
    }
    run.status = "success"
    run.counts = counts
    await db.commit()
    return counts


async def sync_aemet(
    db: AsyncSession,
    settings: Settings,
    *,
    today: date,
    client: AemetClient | None = None,
) -> dict | None:
    """Observaciones de estación; None si no está configurada (fase 4)."""
    if not settings.aemet_api_key or not settings.aemet_station_id:
        return None
    client = client or AemetClient(settings.aemet_api_key, settings.aemet_station_id)

    run = CollectionRun(job_key="weather_aemet", counts={}, status="running")
    db.add(run)
    await db.flush()

    start, end = default_requery_window(today, settings.weather_requery_days)
    response = await client.fetch_daily(start=start, end=end)
    inserted = updated = unchanged = 0
    for day in response.days:
        quality = ["observed"]  # estación instrumental (F06)
        values = (day.mean_c, day.min_c, day.max_c)
        if all(value is None for value in values):
            continue  # registro sin temperaturas: no inventar día
        if day.precipitation_mm is None or day.sunshine_seconds is None:
            quality.append("partial")
        outcome = await upsert_weather_day(
            db,
            provider=AEMET_PROVIDER,
            dataset="station_observation",
            reference_key=f"station:{response.station_id}",
            quality=quality,
            day=day,
        )
        if outcome == "inserted":
            inserted += 1
        elif outcome == "updated":
            updated += 1
        else:
            unchanged += 1

    counts = {
        "provider": AEMET_PROVIDER,
        "window": f"{start.isoformat()}..{end.isoformat()}",
        "inserted": inserted,
        "updated": updated,
        "unchanged": unchanged,
        "station": response.station_id,
    }
    run.status = "success"
    run.counts = counts
    await db.commit()
    return counts


async def sync_weather(db: AsyncSession, settings: Settings, *, today: date | None = None) -> dict:
    """Job diario: Open-Meteo siempre; AEMET solo si está configurado."""
    if today is None:
        today = datetime.now(UTC).date()
    client = OpenMeteoArchiveClient(settings.open_meteo_archive_url, timeout=20.0)
    try:
        counts = await sync_open_meteo(db, settings, client, today=today)
    finally:
        await client.aclose()
    try:
        aemet_counts = await sync_aemet(db, settings, today=today)
    except WeatherConnectorError as exc:
        logger.warning("AEMET falló: %s", type(exc).__name__, extra={"job_key": "weather_aemet"})
        aemet_counts = {"error": "connector"}
    counts["aemet"] = aemet_counts
    return counts
