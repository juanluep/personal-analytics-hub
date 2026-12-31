"""Detección diaria de paradas y purga de coordenadas (fase 3b, T14-T15, T24).

Se ejecuta tras la consolidación (worker, ~03:30) y por CLI. Es idempotente:
una parada se identifica por (inicio, fin, versión de algoritmo) y la visita
por parada es única. OSM permanece desactivado: los candidatos salen solo
del catálogo local (docs/openstreetmap.md).
"""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.mobility import (
    GpsSample,
    detect_stops,
    score_candidates,
    visit_status_for_candidates,
)
from app.core.timeutil import local_date_of
from app.models import CollectionRun
from app.repositories.mobility import (
    ensure_visit_for_stop,
    get_known_zone_keys,
    get_location_samples_range,
    insert_detected_stop,
    list_active_places,
    purge_location_samples,
    scrub_expired_stops,
    upsert_place_candidates,
)

STOPS_ALGORITHM_VERSION = "pah-stops-1"


async def detect_stops_for_day(
    db: AsyncSession,
    day: date,
    tz: ZoneInfo,
    *,
    start_utc: datetime,
    end_utc: datetime,
    retention_days: int | None = None,
) -> dict:
    """Detecta paradas del día ``[start_utc, end_utc)`` y crea visitas.

    ``start_utc``/``end_utc`` se reciben ya calculados para permitir ventanas
    de prueba; en producción son los límites locales del día.
    """
    run = CollectionRun(job_key="detect_stops", counts={"date": day.isoformat()}, status="running")
    db.add(run)
    await db.flush()

    rows = await get_location_samples_range(db, start_utc, end_utc)
    samples = [
        GpsSample(
            observed_at=row.observed_at,
            latitude=row.latitude,
            longitude=row.longitude,
            accuracy_m=row.accuracy_m,
            zone_keys=tuple(row.zone_keys or []),
        )
        for row in rows
    ]
    zone_keys = await get_known_zone_keys(db)
    # Coincidencia tolerante de nombres de zona (docs: verificar exactitud)
    effective_zones = frozenset(
        zone_keys | {key.split(".")[-1].lower() for key in zone_keys if "." in key}
    )
    places = await list_active_places(db)

    stops = detect_stops(samples, known_zone_keys=effective_zones)
    excluded = 0
    visits_created = 0
    candidates_stored = 0
    for stop in stops:
        stop_id = await insert_detected_stop(db, stop, STOPS_ALGORITHM_VERSION)
        if stop.excluded_zone is not None:
            excluded += 1
            continue
        scored = score_candidates(
            (stop.center_latitude, stop.center_longitude),
            stop.accuracy_m,
            places,
        )
        candidates_stored += await upsert_place_candidates(db, stop_id, scored)
        status, _reason = visit_status_for_candidates(scored)
        local_date = local_date_of(stop.started_at, tz)
        await ensure_visit_for_stop(
            db,
            stop_id=stop_id,
            local_date=local_date,
            started_at=stop.started_at,
            ended_at=stop.ended_at,
            status=status,
            confidence=stop.confidence,
            place_id=None,
        )
        visits_created += 1

    if retention_days:
        purged = await purge_location_samples(db, retention_days=retention_days)
        scrubbed = await scrub_expired_stops(db, retention_days=retention_days)
    else:
        purged = scrubbed = 0

    counts = {
        "date": local_date_of(start_utc, tz).isoformat(),
        "samples": len(samples),
        "stops": len(stops),
        "excluded_zones": excluded,
        "visits": visits_created,
        "candidates": candidates_stored,
        "purged_samples": purged,
        "scrubbed_stops": scrubbed,
    }
    run.status = "success"
    run.counts = counts
    await db.commit()
    return counts


async def purge_expired_location_data(db: AsyncSession, *, retention_days: int) -> dict:
    """T24: purga diaria de GPS crudo vencido y precisión de paradas."""
    purged = await purge_location_samples(db, retention_days=retention_days)
    scrubbed = await scrub_expired_stops(db, retention_days=retention_days)
    run = CollectionRun(
        job_key="purge_location",
        counts={"purged_samples": purged, "scrubbed_stops": scrubbed},
        status="success",
    )
    db.add(run)
    await db.commit()
    return {"purged_samples": purged, "scrubbed_stops": scrubbed}
