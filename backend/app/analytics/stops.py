"""Detección diaria de paradas y purga de coordenadas (fase 3b, T14-T15, T24).

Se ejecuta tras la consolidación (worker, ~03:30) y por CLI. Es idempotente:
una parada se identifica por (inicio, fin, versión de algoritmo) y la visita
por parada es única.

Fase 8: cuando ``osm_lookup_enabled`` está activo, las paradas sin
candidatos locales consultan Overpass (bares/cafeterías/etc. públicos
cerca del centro de la parada) y los resultados se guardan en el
catálogo local como ``source="osm"``, etiquetados con su identidad OSM.
"""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.mobility import (
    GpsSample,
    detect_stops,
    score_candidates,
    visit_status_for_candidates,
)
from app.connectors.osm.errors import OsmConnectorError
from app.connectors.osm.overpass import OverpassClient
from app.core.logging import sanitize_error
from app.core.timeutil import local_date_of
from app.models import CollectionRun, Place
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
OVERPASS_SEARCH_RADIUS_M = 100.0


async def _ensure_osm_place(db: AsyncSession, poi) -> int:  # type: ignore[no-untyped-def]
    """Crea o actualiza un Place a partir de un POI de Overpass.

    Los locales de OSM quedan en el catálogo con source="osm" y su
    identidad (osm_type, osm_id) preservada; el usuario puede corregirlos.
    """

    existing = (
        await db.execute(
            select(Place).where(Place.osm_type == poi.osm_type, Place.osm_id == poi.osm_id)
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing.id

    db.add(
        Place(
            name=poi.name or f"OSM {poi.category} {poi.osm_id}",
            category=poi.category,
            latitude=poi.latitude,
            longitude=poi.longitude,
            source="osm",
            osm_type=poi.osm_type,
            osm_id=poi.osm_id,
            tags={"name": poi.name, "amenity": poi.category}
            if poi.name
            else {"amenity": poi.category},
            active=True,
        )
    )
    await db.flush()
    # Recuperar el ID tras flush
    return (
        await db.execute(
            select(Place.id).where(Place.osm_type == poi.osm_type, Place.osm_id == poi.osm_id)
        )
    ).scalar_one()


async def _lookup_osm_candidates(
    db: AsyncSession,
    *,
    stop_center: tuple[float, float],
    stop_accuracy: float | None,
    overpass_url: str,
) -> list:
    """Consulta Overpass y guarda los POIs en el catálogo local.

    Devuelve la lista de Place activos que están cerca del centro de la
    parada (incluyendo locales de OSM recién creados).
    """
    client = OverpassClient(overpass_url)
    try:
        pois = await client.fetch_nearby(
            latitude=stop_center[0],
            longitude=stop_center[1],
            radius_m=OVERPASS_SEARCH_RADIUS_M,
        )
    finally:
        await client.aclose()

    # Guardar cada POI como Place (idempotente por osm_type + osm_id)
    for poi in pois:
        await _ensure_osm_place(db, poi)

    # Recargar el catálogo completo para puntuar
    places = await list_active_places(db)
    return places


async def detect_stops_for_day(
    db: AsyncSession,
    day: date,
    tz: ZoneInfo,
    *,
    start_utc: datetime,
    end_utc: datetime,
    retention_days: int | None = None,
    osm_lookup_enabled: bool = False,
    overpass_url: str = "https://overpass-api.de/api/interpreter",
) -> dict:
    """Detecta paradas del día ``[start_utc, end_utc)`` y crea visitas."""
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
    effective_zones = frozenset(
        zone_keys | {key.split(".")[-1].lower() for key in zone_keys if "." in key}
    )

    # Cargar catálogo local UNA vez; puede crecer con resultados de OSM
    places = await list_active_places(db)

    stops = detect_stops(samples, known_zone_keys=effective_zones)
    excluded = 0
    visits_created = 0
    candidates_stored = 0
    osm_queries = 0
    osm_errors = 0
    for stop in stops:
        stop_id = await insert_detected_stop(db, stop, STOPS_ALGORITHM_VERSION)
        if stop.excluded_zone is not None:
            excluded += 1
            continue

        # Puntuar candidatos del catálogo local
        scored = score_candidates(
            (stop.center_latitude, stop.center_longitude),
            stop.accuracy_m,
            places,
        )

        # Fase 8: si no hay candidatos locales y OSM está activo, consultar
        if not scored and osm_lookup_enabled and stop.center_latitude is not None:
            osm_queries += 1
            try:
                places = await _lookup_osm_candidates(
                    db,
                    stop_center=(stop.center_latitude, stop.center_longitude),
                    stop_accuracy=stop.accuracy_m,
                    overpass_url=overpass_url,
                )
                scored = score_candidates(
                    (stop.center_latitude, stop.center_longitude),
                    stop.accuracy_m,
                    places,
                )
            except OsmConnectorError as exc:
                osm_errors += 1
                # Sin OSM la parada sigue siendo evaluable, solo sin candidatos
                print(f"Overpass error (parada {stop_id}): {sanitize_error(exc)}")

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
        "osm_queries": osm_queries,
        "osm_errors": osm_errors,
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
