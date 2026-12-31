"""Backfill del histórico de Home Assistant (docs/architecture.md, ingesta).

- Ventanas de 24 h (configurable) semiabiertas, paginadas por ventanas.
- Incluye el estado inicial de cada ventana; deduplica solapes por huella.
- Cursor persistido por flujo ``history_backfill`` para reanudar tras huecos.
- ``end_time`` siempre explícito (T01).
- Registra ``collection_runs`` con contadores y error saneado (T03).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.connectors.home_assistant.client_rest import HaRestClient
from app.connectors.home_assistant.errors import HaConnectorError
from app.core.logging import sanitize_error
from app.ingestion.entity_map import EntitySpec
from app.ingestion.service import ingest_samples
from app.repositories.catalog import touch_source_success
from app.repositories.ingestion import get_cursor, set_cursor

BACKFILL_STREAM = "history_backfill"
BATCH_SIZE = 25  # límite de entidades por petición (longitud de URL razonable)


@dataclass(slots=True)
class BackfillResult:
    """Resumen saneado de una ejecución de backfill."""

    run_id: int
    status: str
    inserted: int = 0
    duplicated: int = 0
    skipped: int = 0
    entities_without_history: int = 0
    chunks: int = 0
    cursor_iso: str | None = None
    sanitized_error: str | None = None
    counts: dict = field(default_factory=dict)


async def run_backfill(
    rest: HaRestClient,
    db: AsyncSession,
    source_id: int,
    specs: list[EntitySpec],
    *,
    start_utc: datetime,
    end_utc: datetime,
    chunk_hours: int = 24,
    entity_pks: dict[str, int] | None = None,
) -> BackfillResult:
    """Ejecuta el backfill de todas las entidades habilitadas.

    Reanuda desde el cursor persistido si existe (nunca re-procesa ventanas
    ya cubiertas salvo que el cursor se haya borrado a propósito).
    """

    from app.models import CollectionRun

    if end_utc <= start_utc:
        raise ValueError("end_utc debe ser posterior a start_utc")

    started_at = datetime.now(UTC)
    run = CollectionRun(job_key="ha_backfill", started_at=started_at, status="running", counts={})
    db.add(run)
    await db.flush()
    run_id = run.id

    enabled = [spec for spec in specs if spec.enabled]
    specs_by_entity = {spec.entity_id: spec for spec in enabled}

    pks = entity_pks
    if pks is None:
        from app.repositories.catalog import entity_pks_by_id

        pks = await entity_pks_by_id(db, source_id)

    cursor_row = await get_cursor(db, source_id, BACKFILL_STREAM)
    resume_start = start_utc
    if cursor_row is not None and cursor_row.last_event_at is not None:
        resume_start = max(cursor_row.last_event_at, start_utc)

    result = BackfillResult(run_id=run_id, status="success")
    cursor_iso: str | None = None

    try:
        step = timedelta(hours=max(1, chunk_hours))
        entity_ids = list(specs_by_entity.keys())
        batches = [entity_ids[i : i + BATCH_SIZE] for i in range(0, len(entity_ids), BATCH_SIZE)]

        for chunk_start, chunk_end in _iter_chunks(resume_start, end_utc, step):
            result.chunks += 1
            for batch in batches:
                history = await rest.get_history(chunk_start, chunk_end, batch)
                samples: list = []
                for entity_id in batch:
                    entity_samples = history.get(entity_id, [])
                    if not entity_samples:
                        result.entities_without_history += 1
                        continue
                    # Reconciliación de desorden: ordenar por instante de origen
                    entity_samples.sort(key=lambda s: (s.last_changed, s.last_updated))
                    samples.extend(entity_samples)
                counts = await ingest_samples(db, source_id, specs_by_entity, pks, samples)
                result.inserted += counts["inserted"]
                result.duplicated += counts["duplicated"]
                result.skipped += counts["skipped"]
            await set_cursor(db, source_id, BACKFILL_STREAM, chunk_end)
            cursor_iso = chunk_end.isoformat()
            await db.commit()

        result.status = "success"
        result.cursor_iso = cursor_iso
        result.counts = {
            "inserted": result.inserted,
            "duplicated": result.duplicated,
            "skipped": result.skipped,
            "entities_without_history": result.entities_without_history,
            "chunks": result.chunks,
            "entities": len(enabled),
        }
        run.status = "success"
        run.counts = result.counts
        run.ended_at = datetime.now(UTC)
        run.cursor = {"last_chunk_end": cursor_iso}
        await touch_source_success(db, source_id)
        await db.commit()
        return result

    except HaConnectorError as exc:
        await db.rollback()  # la sesión no puede quedar en transacción abortada
        result.status = "error"
        result.sanitized_error = sanitize_error(exc)
        _record_failed_run(db, started_at, result)
        await db.commit()
        raise
    except Exception as exc:
        await db.rollback()
        result.status = "error"
        result.sanitized_error = sanitize_error(exc)
        _record_failed_run(db, started_at, result)
        await db.commit()
        raise


def _iter_chunks(start: datetime, end: datetime, step: timedelta):
    cursor = start
    while cursor < end:
        chunk_end = min(cursor + step, end)
        yield cursor, chunk_end
        cursor = chunk_end


def _record_failed_run(db: AsyncSession, started_at: datetime, result: BackfillResult) -> None:
    """Registra una fila nueva de run fallido tras el rollback.

    El rollback descarta la fila ``running`` insertada al empezar, así que
    se crea aquí una fila explícita con el resumen saneado (T03).
    """
    from app.models import CollectionRun

    db.add(
        CollectionRun(
            job_key="ha_backfill",
            started_at=started_at,
            ended_at=datetime.now(UTC),
            status="error",
            counts={
                "inserted": result.inserted,
                "duplicated": result.duplicated,
                "skipped": result.skipped,
                "chunks": result.chunks,
            },
            sanitized_error=result.sanitized_error,
        )
    )
