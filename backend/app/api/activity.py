"""API de actividad (fase 3a): consulta y corrección manual (F01/F02, T13).

- GET /api/v1/activity?start=&end=: serie diaria con calidad y revisión.
- PATCH /api/v1/activity/{date}: corrección manual con revisión esperada;
  ``expected_revision`` obsoleto -> 409 (completa T23). No se registran horas
  laborales: solo los booleanos y el conteo de sesiones.
"""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_user_session, require_csrf
from app.api.exceptions import ApiError
from app.models import ActivityDaily, AuditEvent, UserSession
from app.repositories.analytics import get_activity_daily_range

router = APIRouter(prefix="/api/v1", tags=["activity"])

MAX_RANGE_DAYS = 400


class ActivityPatchRequest(BaseModel):
    """Corrección manual: solo los campos presentes se modifican."""

    office: bool | None = None
    remote_work: bool | None = None
    pilates: bool | None = None
    pilates_sessions: int | None = Field(default=None, ge=0)
    expected_revision: int | None = None
    reason: str | None = Field(default=None, max_length=200)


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


@router.get("/activity")
async def activity_series(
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

    rows = {row.local_date: row for row in await get_activity_daily_range(db, start_date, end_date)}
    days = []
    missing_days = []
    cursor = start_date
    while cursor <= end_date:
        row = rows.get(cursor)
        if row is None:
            missing_days.append(cursor.isoformat())
            days.append(
                {
                    "date": cursor.isoformat(),
                    "office": None,
                    "remote_work": None,
                    "pilates": None,
                    "pilates_sessions": None,
                    # NULL = desconocido, nunca "no fui" (F01)
                    "quality": ["missing"],
                    "manual_override": False,
                    "revision": 0,
                    "updated_at": None,
                }
            )
        else:
            days.append(
                {
                    "date": row.local_date.isoformat(),
                    "office": row.office,
                    "remote_work": row.remote_work,
                    "pilates": row.pilates,
                    "pilates_sessions": row.pilates_sessions,
                    "quality": row.quality,
                    "manual_override": row.manual_override,
                    "revision": row.revision,
                    "updated_at": row.computed_at.isoformat() if row.computed_at else None,
                }
            )
        cursor += timedelta(days=1)
    return {
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
        "days": days,
        "missing_days": missing_days,
    }


@router.patch("/activity/{day}")
async def patch_activity(
    day: date,
    payload: ActivityPatchRequest,
    db: AsyncSession = Depends(get_db),
    session: UserSession = Depends(require_csrf),
) -> dict:
    """Corrección manual: prevalece y se conserva al recalcular (F01, F11)."""
    del session
    provided = {
        key: getattr(payload, key)
        for key in ("office", "remote_work", "pilates", "pilates_sessions")
        if key in payload.model_fields_set
    }
    if not provided:
        raise ApiError(422, "empty_patch", "Indica al menos un campo a corregir")

    row = (
        await db.execute(select(ActivityDaily).where(ActivityDaily.local_date == day))
    ).scalar_one_or_none()

    if row is None:
        row = ActivityDaily(local_date=day, quality=["missing"], evidence={}, revision=0)
        db.add(row)
        await db.flush()

    if payload.expected_revision is not None and payload.expected_revision != row.revision:
        # T23: revisión obsoleta -> 409 con la revisión vigente; nada se pierde
        raise ApiError(
            409,
            "revision_conflict",
            "La revisión esperada no coincide; recarga y reintenta",
            details={"current_revision": row.revision},
        )

    before = {
        "office": row.office,
        "remote_work": row.remote_work,
        "pilates": row.pilates,
        "pilates_sessions": row.pilates_sessions,
    }
    for key, value in provided.items():
        setattr(row, key, value)
    row.manual_override = True
    row.revision += 1
    row.quality = ["corrected"]
    if row.computed_at is None:
        from datetime import UTC, datetime

        row.computed_at = datetime.now(UTC)

    db.add(
        AuditEvent(
            actor="user",
            action="activity_manual_patch",
            object_type="activity_daily",
            object_id=day.isoformat(),
            details={"before": before, "after": provided, "reason": payload.reason},
        )
    )
    await db.commit()
    return {
        "date": day.isoformat(),
        "office": row.office,
        "remote_work": row.remote_work,
        "pilates": row.pilates,
        "pilates_sessions": row.pilates_sessions,
        "manual_override": row.manual_override,
        "revision": row.revision,
    }
