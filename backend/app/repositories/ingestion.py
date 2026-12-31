"""Ingesta idempotente: inserción con deduplicación por huella canónica."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CollectionCursor, StateEvent


@dataclass(slots=True)
class WindowEvents:
    """Eventos de una entidad alrededor de una ventana semiabierta."""

    before: StateEvent | None
    inside: list[StateEvent]
    after: StateEvent | None


async def get_events_window(
    db: AsyncSession, entity_pk: int, start: datetime, end: datetime
) -> WindowEvents:
    """Lectura anterior, eventos en [start, end) y lectura posterior.

    La anterior y la posterior delimitan los deltas por día (docs/energy.md);
    sin ellas, la cobertura del día es parcial.
    """
    before = (
        await db.execute(
            select(StateEvent)
            .where(StateEvent.entity_id == entity_pk, StateEvent.occurred_at < start)
            .order_by(StateEvent.occurred_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    inside = list(
        (
            await db.execute(
                select(StateEvent)
                .where(
                    StateEvent.entity_id == entity_pk,
                    StateEvent.occurred_at >= start,
                    StateEvent.occurred_at < end,
                )
                .order_by(StateEvent.occurred_at.asc())
            )
        ).scalars()
    )
    after = (
        await db.execute(
            select(StateEvent)
            .where(StateEvent.entity_id == entity_pk, StateEvent.occurred_at >= end)
            .order_by(StateEvent.occurred_at.asc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return WindowEvents(before=before, inside=inside, after=after)


async def insert_state_event(db: AsyncSession, event: StateEvent) -> bool:
    """Inserta un evento si su huella no existe; devuelve False si era duplicado.

    Idempotencia por ``UNIQUE(entity_id, fingerprint)`` (docs/database.md):
    reintentos, solapes de backfill y repeticiones de WebSocket no duplican.
    Con psycopg3 ``rowcount`` no es fiable con ``ON CONFLICT``; se usa
    ``RETURNING`` (devuelve fila solo cuando se inserta de verdad).
    """
    stmt = (
        pg_insert(StateEvent)
        .values(
            entity_id=event.entity_id,
            occurred_at=event.occurred_at,
            received_at=datetime.now(UTC),
            state_raw=event.state_raw,
            value_numeric=event.value_numeric,
            unit=event.unit,
            attributes=event.attributes,
            quality=event.quality,
            fingerprint=event.fingerprint,
        )
        .on_conflict_do_nothing(index_elements=["entity_id", "fingerprint"])
        .returning(StateEvent.id)
    )
    result = await db.execute(stmt)
    return result.scalar_one_or_none() is not None


async def count_state_events(db: AsyncSession, entity_id: int | None = None) -> int:
    query = select(func.count()).select_from(StateEvent)
    if entity_id is not None:
        query = query.where(StateEvent.entity_id == entity_id)
    return int((await db.execute(query)).scalar_one())


async def list_state_events(
    db: AsyncSession, entity_id: int, *, start: datetime | None = None, end: datetime | None = None
) -> list[StateEvent]:
    """Eventos de una entidad ordenados por ``occurred_at`` (reconciliación de desorden)."""
    query = select(StateEvent).where(StateEvent.entity_id == entity_id)
    if start is not None:
        query = query.where(StateEvent.occurred_at >= start)
    if end is not None:
        query = query.where(StateEvent.occurred_at < end)
    query = query.order_by(StateEvent.occurred_at.asc())
    return list((await db.execute(query)).scalars())


async def get_cursor(db: AsyncSession, source_id: int, stream: str) -> CollectionCursor | None:
    stmt = select(CollectionCursor).where(
        CollectionCursor.source_id == source_id, CollectionCursor.stream == stream
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def set_cursor(
    db: AsyncSession, source_id: int, stream: str, last_event_at: datetime
) -> None:
    """Upsert del cursor de reanudación (T02: huecos tras desconexión)."""
    stmt = (
        pg_insert(CollectionCursor)
        .values(
            source_id=source_id,
            stream=stream,
            last_event_at=last_event_at,
            last_success_at=datetime.now(UTC),
            opaque_cursor={"last_event_at": last_event_at.isoformat()},
        )
        .on_conflict_do_update(
            index_elements=["source_id", "stream"],
            set_={
                "last_event_at": last_event_at,
                "last_success_at": datetime.now(UTC),
                "opaque_cursor": {"last_event_at": last_event_at.isoformat()},
            },
        )
    )
    await db.execute(stmt)
