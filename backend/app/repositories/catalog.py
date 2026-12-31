"""Catálogo: fuentes de datos, entidades y bloqueo de worker.

El mapa declarativo (``config/entities.example.json``) se sincroniza con las
tablas ``data_sources``/``entities`` al arrancar el worker o por CLI; nunca
se acciona nada en Home Assistant.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DataSource, Entity

HOME_ASSISTANT_KEY = "home_assistant"


async def ensure_data_source(db: AsyncSession, *, key: str, kind: str) -> DataSource:
    """Crea o devuelve la fila de ``data_sources`` por clave lógica."""
    stmt = select(DataSource).where(DataSource.key == key)
    existing = (await db.execute(stmt)).scalar_one_or_none()
    if existing is not None:
        return existing
    db.add(DataSource(key=key, kind=kind, enabled=True, config={}))
    await db.flush()
    return (await db.execute(stmt)).scalar_one()


async def ensure_entities(
    db: AsyncSession,
    source_id: int,
    specs: list,  # list[EntitySpec] - import diferido para evitar ciclo
) -> dict[str, int]:
    """Upsert del catálogo de entidades declaradas.

    ``specs`` son ``app.ingestion.entity_map.EntitySpec``; se acepta el tipo
    suelto para no crear dependencias circulares entre paquetes.
    """
    existing_ids = {
        row: pk
        for row, pk in await db.execute(
            select(Entity.entity_id, Entity.id).where(Entity.source_id == source_id)
        )
    }
    created = 0
    for spec in specs:
        if spec.entity_id in existing_ids:
            continue
        db.add(
            Entity(
                source_id=source_id,
                entity_id=spec.entity_id,
                role=spec.role,
                unit=spec.unit,
                kind=spec.kind,
            )
        )
        created += 1
    await db.flush()
    return {"entities_created": created, "entities_total": len(specs)}


async def entity_pks_by_id(db: AsyncSession, source_id: int) -> dict[str, int]:
    """Mapa ``entity_id -> id`` del catálogo persistido."""
    rows = await db.execute(
        select(Entity.entity_id, Entity.id).where(Entity.source_id == source_id)
    )
    return {entity_id: pk for entity_id, pk in rows}


async def touch_source_success(db: AsyncSession, source_id: int) -> None:
    """Registra ``last_success_at`` tras una ingesta correcta."""

    await db.execute(
        update(DataSource)
        .where(DataSource.id == source_id)
        .values(last_success_at=datetime.now(UTC))
    )


async def try_acquire_worker_lock(db: AsyncSession, lock_key: int) -> bool:
    """``pg_try_advisory_lock``: garantiza una única instancia del worker."""
    result = await db.execute(
        select(func.pg_try_advisory_lock(lock_key))  # type: ignore[attr-defined]
    )
    return bool(result.scalar_one())


async def release_worker_lock(db: AsyncSession, lock_key: int) -> None:
    await db.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": lock_key})
