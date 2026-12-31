"""Sondeo periódico de estados (``GET /api/states`` + filtro por allowlist).

No fabrica muestras nuevas si la marca de origen no cambia: la deduplicación
por huella descarta los sondeos repetidos (docs/architecture.md, paso 5).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.connectors.home_assistant.client_rest import HaRestClient
from app.connectors.home_assistant.errors import HaConnectorError
from app.core.logging import sanitize_error
from app.ingestion.entity_map import EntitySpec
from app.ingestion.service import ingest_samples
from app.repositories.catalog import touch_source_success
from app.repositories.ingestion import set_cursor


async def poll_once(
    rest: HaRestClient,
    db: AsyncSession,
    source_id: int,
    specs_by_entity: dict[str, EntitySpec],
    entity_pks: dict[str, int],
) -> dict:
    """Un ciclo de sondeo: estados actuales -> eventos únicos + run registrado."""
    from app.models import CollectionRun

    started_at = datetime.now(UTC)
    run = CollectionRun(job_key="ha_poll", started_at=started_at, status="running", counts={})
    db.add(run)
    await db.flush()

    try:
        samples = await rest.get_all_states()
        allowed = [s for s in samples if s.entity_id in specs_by_entity]
        excluded = len(samples) - len(allowed)
        counts = await ingest_samples(db, source_id, specs_by_entity, entity_pks, allowed)
        # Muestras fuera del mapa declarado: se cuentan, no se almacenan
        counts["skipped"] = counts["skipped"] + excluded
        last_instant = max((s.last_updated for s in allowed), default=started_at)
        await set_cursor(db, source_id, "poll", last_instant)
        await touch_source_success(db, source_id)
        run.status = "success"
        run.ended_at = datetime.now(UTC)
        run.counts = counts
        run.cursor = {"last_instant": last_instant.isoformat()}
        await db.commit()
        return counts
    except HaConnectorError as exc:
        # rollback obligatorio: sin él la sesión quedaría abortada y los
        # ciclos siguientes fallarían en bucle (InFailedSqlTransaction)
        await db.rollback()
        _fail(run, sanitize_error(exc))
        await db.commit()
        raise
    except Exception as exc:
        await db.rollback()
        _fail(run, sanitize_error(exc))
        await db.commit()
        raise


def _fail(run, sanitized: str) -> None:  # type: ignore[no-untyped-def]
    run.status = "error"
    run.ended_at = datetime.now(UTC)
    run.sanitized_error = sanitized
