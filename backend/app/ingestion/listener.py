"""Listener WebSocket: eventos ``state_changed`` -> ingesta con allowlist.

El filtro ocurre antes de persistir (docs/architecture.md, paso 2): cualquier
entidad fuera del mapa declarado se ignora sin almacenarse.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.connectors.home_assistant.messages import HaSample
from app.ingestion.entity_map import EntitySpec
from app.ingestion.service import ingest_samples

EventHandler = Callable[[dict], Awaitable[None]]


def state_changed_sample(event: dict) -> HaSample | None:
    """Extrae la muestra de ``new_state`` de un evento ``state_changed``."""
    if event.get("event_type") != "state_changed":
        return None
    new_state = (event.get("data") or {}).get("new_state")
    if not new_state:
        return None
    from app.connectors.home_assistant.messages import parse_sample

    return parse_sample(new_state)


def make_event_handler(
    db: AsyncSession,
    source_id: int,
    specs_by_entity: dict[str, EntitySpec],
    entity_pks: dict[str, int],
) -> EventHandler:
    """Crea el callback que el cliente WebSocket invoca por cada evento.

    Ante cualquier fallo se hace ``rollback``: sin ello la sesión queda en
    transacción abortada y todos los eventos posteriores fallarían en bucle
    (lección del incidente del 31/12/2026).
    """

    async def handle_event(event: dict) -> None:
        try:
            sample = state_changed_sample(event)
            if sample is None:
                return
            if sample.entity_id not in specs_by_entity:
                return
            counts = await ingest_samples(db, source_id, specs_by_entity, entity_pks, [sample])
            if counts["inserted"] or counts["duplicated"]:
                await db.commit()
        except Exception:
            await db.rollback()

    return handle_event
