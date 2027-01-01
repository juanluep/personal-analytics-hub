"""API de visitas (fase 3b): bandeja, detalle y revisión (F07).

- GET /api/v1/visits: filtros por estado y fechas, paginación por cursor.
- GET /api/v1/visits/{id}: punto aproximado (redondeado), precisión, hora,
  duración, candidatos y razones de incertidumbre.
- PATCH /api/v1/visits/{id}: confirmar/descartar/asociar con revisión
  esperada; ``expected_revision`` obsoleto -> 409. Auditoría en
  ``place_corrections`` sin sobrescribir historia.

OSM permanece desactivado: los candidatos provienen del catálogo local.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_user_session, require_csrf
from app.api.exceptions import ApiError
from app.models import DetectedStop, Place, PlaceCorrection, UserSession, Visit
from app.repositories.mobility import get_stop_candidates

router = APIRouter(prefix="/api/v1", tags=["visits"])

ALLOWED_STATUSES = ("pending", "probable", "confirmed", "discarded")
MAX_RANGE_DAYS = 400
DEFAULT_LIMIT = 50


def _round_point(value: float | None) -> float | None:
    """Punto aproximado para la bandeja: ~11 m de resolución."""
    return round(value, 4) if value is not None else None


def _duration_seconds(visit: Visit) -> int | None:
    if visit.started_at is None or visit.ended_at is None:
        return None
    return int((visit.ended_at - visit.started_at).total_seconds())


async def _load_visit(db: AsyncSession, visit_id: int) -> tuple[Visit, DetectedStop | None]:
    visit = (await db.execute(select(Visit).where(Visit.id == visit_id))).scalar_one_or_none()
    if visit is None:
        raise ApiError(404, "not_found", "Visita no encontrada")
    stop = None
    if visit.stop_id is not None:
        stop = (
            await db.execute(select(DetectedStop).where(DetectedStop.id == visit.stop_id))
        ).scalar_one_or_none()
    return visit, stop


async def _candidates_payload(db: AsyncSession, stop_id: int) -> list[dict]:
    rows = await get_stop_candidates(db, stop_id)
    places = {
        place.id: place
        for place in (
            await db.execute(select(Place).where(Place.id.in_([r.place_id for r in rows] or [0])))
        ).scalars()
    }
    payload = []
    for row in rows:
        place = places.get(row.place_id)
        payload.append(
            {
                "place_id": row.place_id,
                "name": place.name if place else None,
                "category": place.category if place else None,
                "distance_m": round(row.distance_m, 1),
                "score": row.score,
                "rank": row.rank,
                "reasons": row.reasons or {},
                "source": row.source,
            }
        )
    return payload


def _visit_payload(
    visit: Visit,
    stop: DetectedStop | None,
    candidates: list[dict],
    id_edit_url: str | None = None,
) -> dict:
    return {
        "id": visit.id,
        "local_date": visit.local_date.isoformat(),
        "started_at": visit.started_at.isoformat() if visit.started_at else None,
        "ended_at": visit.ended_at.isoformat() if visit.ended_at else None,
        "duration_seconds": _duration_seconds(visit),
        "status": visit.status,
        "confidence": visit.confidence,
        "manual_override": visit.manual_override,
        "revision": visit.revision,
        "place_id": visit.place_id,
        # Punto aproximado y precisión; NULL si ya se purgó (T24)
        "approx_latitude": _round_point(stop.center_latitude) if stop else None,
        "approx_longitude": _round_point(stop.center_longitude) if stop else None,
        "accuracy_m": stop.accuracy_m if stop else None,
        "excluded_zone": stop.excluded_zone if stop else None,
        "candidates": candidates,
        # F08: abrir iD en la ubicación del establecimiento (no en el GPS)
        "id_edit_url": id_edit_url,
    }


class VisitPatchRequest(BaseModel):
    status: str | None = None
    place_id: int | None = None
    expected_revision: int | None = None
    reason: str | None = Field(default=None, max_length=200)


@router.get("/visits")
async def list_visits(
    status: str | None = Query(default=None),
    start: date | None = Query(default=None),
    end: date | None = Query(default=None),
    limit: int = Query(default=DEFAULT_LIMIT, ge=1, le=200),
    cursor: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    session: UserSession = Depends(get_user_session),
) -> dict:
    del session
    if status is not None and status not in ALLOWED_STATUSES:
        raise ApiError(422, "invalid_status", f"estado no válido: {status}")
    if start is None:
        start = date.today() - timedelta(days=13)
    if end is None:
        end = date.today()
    if start > end:
        raise ApiError(422, "invalid_range", "start no puede ser posterior a end")
    if (end - start).days + 1 > MAX_RANGE_DAYS:
        raise ApiError(422, "invalid_range", f"rango máximo de {MAX_RANGE_DAYS} días")

    query = (
        select(Visit)
        .where(Visit.local_date >= start, Visit.local_date <= end)
        .order_by(Visit.local_date.desc(), Visit.id.desc())
        .offset(cursor)
        .limit(limit + 1)
    )
    if status is not None:
        query = query.where(Visit.status == status)
    rows = list((await db.execute(query)).scalars())
    has_more = len(rows) > limit
    rows = rows[:limit]

    stop_ids = [row.stop_id for row in rows if row.stop_id is not None]
    stops = {
        stop.id: stop
        for stop in (
            await db.execute(select(DetectedStop).where(DetectedStop.id.in_(stop_ids or [0])))
        ).scalars()
    }
    visits = []
    for row in rows:
        stop = stops.get(row.stop_id) if row.stop_id else None
        candidates = await _candidates_payload(db, row.stop_id) if row.stop_id else []
        visits.append(_visit_payload(row, stop, candidates))

    return {
        "visits": visits,
        "next_cursor": cursor + len(rows) if has_more else None,
    }


async def _compute_id_edit_url(db: AsyncSession, place_id: int | None) -> str | None:
    """F08: URL del editor iD centrado en el establecimiento (no en el GPS)."""
    if place_id is None:
        return None
    from app.connectors.osm.overpass import id_editor_url

    place = (await db.execute(select(Place).where(Place.id == place_id))).scalar_one_or_none()
    if place and place.latitude is not None and place.longitude is not None:
        return id_editor_url(place.latitude, place.longitude)
    return None


@router.get("/visits/{visit_id}")
async def visit_detail(
    visit_id: int,
    db: AsyncSession = Depends(get_db),
    session: UserSession = Depends(get_user_session),
) -> dict:
    del session
    visit, stop = await _load_visit(db, visit_id)
    candidates = await _candidates_payload(db, visit.stop_id) if visit.stop_id else []
    id_edit_url = await _compute_id_edit_url(db, visit.place_id)
    return _visit_payload(visit, stop, candidates, id_edit_url)


@router.patch("/visits/{visit_id}")
async def patch_visit(
    visit_id: int,
    payload: VisitPatchRequest,
    db: AsyncSession = Depends(get_db),
    session: UserSession = Depends(require_csrf),
) -> dict:
    """Confirmar/descartar/asociar local, con revisión esperada (F07)."""
    del session
    visit, _stop = await _load_visit(db, visit_id)
    if payload.status is None and payload.place_id is None:
        raise ApiError(422, "empty_patch", "Indica status o place_id")
    if payload.status is not None and payload.status not in ALLOWED_STATUSES:
        raise ApiError(422, "invalid_status", f"estado no válido: {payload.status}")
    if payload.place_id is not None and payload.place_id <= 0:
        raise ApiError(422, "invalid_place", "place_id no válido")

    if payload.expected_revision is not None and payload.expected_revision != visit.revision:
        raise ApiError(
            409,
            "revision_conflict",
            "La revisión esperada no coincide; recarga y reintenta",
            details={"current_revision": visit.revision},
        )

    if payload.place_id is not None:
        place = (
            await db.execute(select(Place).where(Place.id == payload.place_id))
        ).scalar_one_or_none()
        if place is None or not place.active:
            raise ApiError(404, "place_not_found", "Local no encontrado o inactivo")

    before = {"status": visit.status, "place_id": visit.place_id}
    if payload.status is not None:
        visit.status = payload.status
    if payload.place_id is not None:
        visit.place_id = payload.place_id
    visit.manual_override = True
    visit.revision += 1
    visit.updated_at = datetime.now(UTC)
    db.add(
        PlaceCorrection(
            visit_id=visit.id,
            place_id=visit.place_id,
            before=before,
            after={"status": visit.status, "place_id": visit.place_id},
            actor="user",
            reason=payload.reason,
        )
    )
    await db.commit()
    visit, stop = await _load_visit(db, visit_id)
    candidates = await _candidates_payload(db, visit.stop_id) if visit.stop_id else []
    id_edit_url = await _compute_id_edit_url(db, visit.place_id)
    return _visit_payload(visit, stop, candidates, id_edit_url)


async def count_visits_by_status(db: AsyncSession, day: date) -> dict:
    """Conteos por estado para un día (indicadores F03)."""
    rows = await db.execute(
        select(Visit.status, func.count()).where(Visit.local_date == day).group_by(Visit.status)
    )
    return {status: count for status, count in rows}
