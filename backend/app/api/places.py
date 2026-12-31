"""API del catálogo local de locales (fase 3b, F07).

- POST /api/v1/places: crear local privado (manual), con coordenadas
  aproximadas del usuario (nunca el punto GPS exacto de la visita).
- PATCH /api/v1/places/{id}: corregir nombre/categoría/ubicación con
  auditoría (T17: la próxima visita puede reconocer el local corregido).
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_user_session, require_csrf
from app.api.exceptions import ApiError
from app.models import AuditEvent, Place, PlaceCorrection, UserSession

router = APIRouter(prefix="/api/v1", tags=["places"])

ALLOWED_CATEGORIES = {"restaurant", "cafe", "bar", "pub", "fast_food"}


class PlaceCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    category: str | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class PlacePatchRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    category: str | None = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    reason: str | None = Field(default=None, max_length=200)


def _validate_category(category: str | None, *, allow_none: bool) -> None:
    if category is None and allow_none:
        return
    if category is not None and category not in ALLOWED_CATEGORIES:
        raise ApiError(422, "invalid_category", f"categoría no válida: {category} (configurable)")


def _place_payload(place: Place) -> dict:
    return {
        "id": place.id,
        "name": place.name,
        "category": place.category,
        "latitude": place.latitude,
        "longitude": place.longitude,
        "source": place.source,
        "active": place.active,
        "created_at": place.created_at.isoformat() if place.created_at else None,
    }


@router.post("/places")
async def create_place(
    payload: PlaceCreateRequest,
    db: AsyncSession = Depends(get_db),
    session: UserSession = Depends(require_csrf),
) -> dict:
    del session
    _validate_category(payload.category, allow_none=True)
    place = Place(
        name=payload.name.strip(),
        category=payload.category,
        latitude=payload.latitude,
        longitude=payload.longitude,
        source="manual",
        active=True,
    )
    db.add(place)
    await db.flush()
    db.add(
        AuditEvent(
            actor="user",
            action="place_created",
            object_type="place",
            object_id=str(place.id),
            details={"name": place.name, "category": place.category},
        )
    )
    await db.commit()
    await db.refresh(place)
    return _place_payload(place)


@router.get("/places")
async def list_places(
    db: AsyncSession = Depends(get_db),
    session: UserSession = Depends(get_user_session),
) -> dict:
    del session
    rows = list((await db.execute(select(Place).order_by(Place.id))).scalars())
    return {"places": [_place_payload(row) for row in rows]}


@router.patch("/places/{place_id}")
async def patch_place(
    place_id: int,
    payload: PlacePatchRequest,
    db: AsyncSession = Depends(get_db),
    session: UserSession = Depends(require_csrf),
) -> dict:
    del session
    place = (await db.execute(select(Place).where(Place.id == place_id))).scalar_one_or_none()
    if place is None:
        raise ApiError(404, "not_found", "Local no encontrado")

    provided = {
        key: getattr(payload, key)
        for key in ("name", "category", "latitude", "longitude")
        if key in payload.model_fields_set
    }
    if not provided:
        raise ApiError(422, "empty_patch", "Indica al menos un campo")
    _validate_category(provided.get("category"), allow_none=True)

    before = {key: getattr(place, key) for key in provided}
    for key, value in provided.items():
        setattr(place, key, value)
    db.add(
        PlaceCorrection(
            place_id=place.id,
            before=before,
            after=provided,
            actor="user",
            reason=payload.reason,
        )
    )
    db.add(
        AuditEvent(
            actor="user",
            action="place_corrected",
            object_type="place",
            object_id=str(place.id),
            details={"fields": sorted(provided)},
        )
    )
    place.verified_at = datetime.now(UTC)
    await db.commit()
    return _place_payload(place)
