"""Persistencia de movilidad (fase 3b): GPS con TTL, paradas y visitas."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    DetectedStop,
    KnownZone,
    LocationSample,
    Place,
    PlaceCandidate,
    Visit,
)


async def insert_location_sample(
    db: AsyncSession,
    *,
    source_id: int,
    observed_at: datetime,
    latitude: float,
    longitude: float,
    accuracy_m: float | None,
    speed_mps: float | None,
    zone_keys: list[str],
    quality: list[str],
    fingerprint: str,
) -> bool:
    """Inserta una muestra GPS si su huella no existe; False si duplicada.

    ``location_samples`` es la única tabla con coordenadas del tracker y
    vive bajo TTL de 7 días con purga diaria (docs/security.md).
    """
    stmt = (
        pg_insert(LocationSample)
        .values(
            observed_at=observed_at,
            received_at=datetime.now(UTC),
            latitude=latitude,
            longitude=longitude,
            accuracy_m=accuracy_m,
            speed_mps=speed_mps,
            zone_keys=zone_keys,
            quality=quality,
            source_id=source_id,
            fingerprint=fingerprint,
        )
        .on_conflict_do_nothing(index_elements=["fingerprint"])
        .returning(LocationSample.id)
    )
    result = await db.execute(stmt)
    return result.scalar_one_or_none() is not None


async def get_location_samples_range(
    db: AsyncSession, start: datetime, end: datetime
) -> list[LocationSample]:
    stmt = (
        select(LocationSample)
        .where(
            LocationSample.observed_at >= start,
            LocationSample.observed_at < end,
        )
        .order_by(LocationSample.observed_at.asc())
    )
    return list((await db.execute(stmt)).scalars())


async def purge_location_samples(db: AsyncSession, *, retention_days: int) -> int:
    """T24: elimina coordenadas crudas vencidas; devuelve las filas borradas."""
    cutoff = datetime.now(UTC) - timedelta(days=retention_days)
    result = await db.execute(delete(LocationSample).where(LocationSample.observed_at < cutoff))
    return result.rowcount or 0


async def scrub_expired_stops(db: AsyncSession, *, retention_days: int) -> int:
    """T24: paradas viejas sin visita confirmada pierden su precisión.

    Conservan fecha y duración para revisión; las visitas confirmadas
    mantienen el local y la fecha, no el recorrido (docs/security.md).
    """
    cutoff = datetime.now(UTC) - timedelta(days=retention_days)
    stmt = text(
        """
        UPDATE detected_stops
        SET center_latitude = NULL, center_longitude = NULL, accuracy_m = NULL
        WHERE ended_at < :cutoff
          AND center_latitude IS NOT NULL
          AND NOT EXISTS (
            SELECT 1 FROM visits v
            WHERE v.stop_id = detected_stops.id AND v.status = 'confirmed'
          )
        """
    )
    result = await db.execute(stmt, {"cutoff": cutoff})
    return result.rowcount or 0


async def ensure_known_zones(db: AsyncSession, zones: list[tuple[str, int]]) -> dict[str, int]:
    """Upsert de zonas conocidas por clave; sin coordenadas (privadas)."""
    created = 0
    for key, radius_m in zones:
        existing = (
            await db.execute(select(KnownZone).where(KnownZone.key == key))
        ).scalar_one_or_none()
        if existing is None:
            db.add(KnownZone(key=key, radius_m=radius_m, latitude=None, longitude=None))
            created += 1
        else:
            existing.radius_m = radius_m
    await db.flush()
    return {"known_zones_created": created, "known_zones_total": len(zones)}


async def get_known_zone_keys(db: AsyncSession) -> frozenset[str]:
    rows = await db.execute(select(KnownZone.key).where(KnownZone.enabled.is_(True)))
    return frozenset(row for row in rows.scalars())


async def insert_detected_stop(db: AsyncSession, stop, algorithm_version: str) -> int:  # type: ignore[no-untyped-def]
    """Inserta una parada y devuelve su id (idempotente por huella temporal)."""
    existing = (
        await db.execute(
            select(DetectedStop).where(
                DetectedStop.started_at == stop.started_at,
                DetectedStop.ended_at == stop.ended_at,
                DetectedStop.algorithm_version == algorithm_version,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing.id
    row = DetectedStop(
        started_at=stop.started_at,
        ended_at=stop.ended_at,
        center_latitude=stop.center_latitude,
        center_longitude=stop.center_longitude,
        accuracy_m=stop.accuracy_m,
        samples_count=stop.samples_count,
        coverage=stop.coverage,
        confidence=stop.confidence,
        status="excluded" if stop.excluded_zone else "pending",
        excluded_zone=stop.excluded_zone,
        algorithm_version=algorithm_version,
    )
    db.add(row)
    await db.flush()
    return row.id


async def upsert_place_candidates(db: AsyncSession, stop_id: int, candidates: list) -> int:  # type: ignore[no-untyped-def]
    """Reemplaza los candidatos de una parada por los puntuados."""
    await db.execute(delete(PlaceCandidate).where(PlaceCandidate.stop_id == stop_id))
    for candidate in candidates:
        db.add(
            PlaceCandidate(
                stop_id=stop_id,
                place_id=candidate.place_id,
                distance_m=candidate.distance_m,
                score=candidate.score,
                reasons=candidate.reasons,
                source="local_catalog",
                rank=candidate.rank,
            )
        )
    return len(candidates)


async def ensure_visit_for_stop(
    db: AsyncSession,
    *,
    stop_id: int,
    local_date: date,
    started_at: datetime,
    ended_at: datetime,
    status: str,
    confidence: str,
    place_id: int | None,
) -> int:
    """Crea la visita de una parada si no existe; devuelve su id."""
    existing = (
        await db.execute(select(Visit).where(Visit.stop_id == stop_id))
    ).scalar_one_or_none()
    if existing is not None:
        return existing.id
    row = Visit(
        stop_id=stop_id,
        place_id=place_id,
        local_date=local_date,
        started_at=started_at,
        ended_at=ended_at,
        status=status,
        confidence=confidence,
    )
    db.add(row)
    await db.flush()
    return row.id


async def list_active_places(db: AsyncSession) -> list[Place]:
    return list((await db.execute(select(Place).where(Place.active.is_(True)))).scalars())


async def get_stop_candidates(db: AsyncSession, stop_id: int) -> list[PlaceCandidate]:
    stmt = (
        select(PlaceCandidate)
        .where(PlaceCandidate.stop_id == stop_id)
        .order_by(PlaceCandidate.rank.asc())
    )
    return list((await db.execute(stmt)).scalars())
