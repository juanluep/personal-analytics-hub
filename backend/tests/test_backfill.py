"""Backfill contra BD desechable: idempotencia, cursores y DST (T02, T04).

Requisitos verificados:
- T02: reingesta solapada sin duplicados, cursor persistente y desorden
  reconciliado.
- T04: ventanas de 24 h, días de 25 h (fin de DST) y cruce de medianoche sin
  doble conteo.
- T03 (parcial): fallo de fuente registrado con error saneado.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from app.connectors.home_assistant.client_rest import HaRestClient
from app.connectors.home_assistant.errors import HaConnectorError, HaRateLimited
from app.connectors.home_assistant.mock_server import build_rest_transport
from app.core.timeutil import local_date_of, local_day_bounds_utc
from app.ingestion.backfill import BACKFILL_STREAM, run_backfill
from app.ingestion.entity_map import load_entity_map
from app.models import CollectionCursor, CollectionRun
from app.repositories.ingestion import count_state_events, get_cursor, list_state_events
from tests.conftest import MAP_PATH, make_test_settings
from tests.fixtures import hourly_energy_series

TZ = ZoneInfo("Europe/Madrid")

ENERGY_ENTITY = "sensor.cuartillo_inversor_rendimiento_total"
CLIMATE_ENTITY = "climate.aire_charo"


def make_rest(dataset, *, scenario: str = "ok") -> HaRestClient:
    transport = build_rest_transport(dataset, scenario=scenario)
    return HaRestClient(
        "http://ha.test.invalid", "test-token-synthetic", verify_tls=False, transport=transport
    )


def specs_by_entity():
    specs = load_entity_map(str(MAP_PATH))
    return {spec.entity_id: spec for spec in specs if spec.enabled}


async def test_backfill_seven_days_ingests_each_sample_once(catalog):
    """T01+T02: 7 días, ventanas de 24 h, deduplicación de solapes."""
    db = catalog.db
    dataset: dict = {}
    total = hourly_energy_series(
        dataset,
        ENERGY_ENTITY,
        datetime(2026, 12, 23, tzinfo=UTC),
        datetime(2026, 12, 30, tzinfo=UTC),
    )
    assert total == 168
    rest = make_rest(dataset)

    result = await run_backfill(
        rest,
        db,
        catalog.source.id,
        catalog.specs,
        start_utc=datetime(2026, 12, 23, tzinfo=UTC),
        end_utc=datetime(2026, 12, 30, tzinfo=UTC),
        chunk_hours=24,
        entity_pks=catalog.pks,
    )

    assert result.status == "success"
    # 168 muestras únicas; los límites de ventana se vuelven a pedir y se deduplican
    assert result.inserted == 168
    assert result.duplicated == 6  # una por cada frontera interior de ventana
    stored = await count_state_events(db, catalog.pks[ENERGY_ENTITY])
    assert stored == 168


async def test_backfill_reingest_overlap_no_duplicates_and_cursor_persists(catalog):
    """T02: repetir la ingesta con el cursor borrado no añade filas."""
    db = catalog.db
    dataset: dict = {}
    hourly_energy_series(
        dataset,
        ENERGY_ENTITY,
        datetime(2026, 12, 23, tzinfo=UTC),
        datetime(2026, 12, 30, tzinfo=UTC),
    )
    rest = make_rest(dataset)
    start = datetime(2026, 12, 23, tzinfo=UTC)
    end = datetime(2026, 12, 30, tzinfo=UTC)

    await run_backfill(
        rest,
        db,
        catalog.source.id,
        catalog.specs,
        start_utc=start,
        end_utc=end,
        chunk_hours=24,
        entity_pks=catalog.pks,
    )
    stored_after_first = await count_state_events(db, catalog.pks[ENERGY_ENTITY])

    # El cursor avanza hasta el final de la ventana: reanudar no repite trabajo
    cursor = await get_cursor(db, catalog.source.id, BACKFILL_STREAM)
    assert cursor is not None
    assert cursor.last_event_at == end

    resumed = await run_backfill(
        rest,
        db,
        catalog.source.id,
        catalog.specs,
        start_utc=start,
        end_utc=end,
        chunk_hours=24,
        entity_pks=catalog.pks,
    )
    assert resumed.inserted == 0
    assert resumed.chunks == 0

    # Con el cursor eliminado (solape forzado) todo es duplicado, sin nuevas filas
    await db.execute(
        CollectionCursor.__table__.delete().where(CollectionCursor.stream == BACKFILL_STREAM)
    )
    await db.commit()

    overlapped = await run_backfill(
        rest,
        db,
        catalog.source.id,
        catalog.specs,
        start_utc=start,
        end_utc=end,
        chunk_hours=24,
        entity_pks=catalog.pks,
    )
    assert overlapped.inserted == 0
    assert overlapped.duplicated == 174  # 168 únicas + 6 repeticiones de frontera
    stored_after_overlap = await count_state_events(db, catalog.pks[ENERGY_ENTITY])
    assert stored_after_overlap == stored_after_first


async def test_backfill_reconciles_out_of_order_samples(catalog):
    """T02: muestras desordenadas en la respuesta se ordenan antes de persistir."""
    db = catalog.db
    dataset: dict = {}
    hourly_energy_series(
        dataset,
        ENERGY_ENTITY,
        datetime(2026, 12, 24, tzinfo=UTC),
        datetime(2026, 12, 26, tzinfo=UTC),
    )
    # Desordenar la serie dentro del dataset del mock
    samples = dataset[ENERGY_ENTITY]
    samples.reverse()

    rest = make_rest(dataset)
    result = await run_backfill(
        rest,
        db,
        catalog.source.id,
        catalog.specs,
        start_utc=datetime(2026, 12, 24, tzinfo=UTC),
        end_utc=datetime(2026, 12, 26, tzinfo=UTC),
        chunk_hours=24,
        entity_pks=catalog.pks,
    )
    assert result.inserted == 48
    events = await list_state_events(db, catalog.pks[ENERGY_ENTITY])
    instants = [event.occurred_at for event in events]
    assert instants == sorted(instants)


async def test_backfill_dst_25h_day_no_double_count(catalog):
    """T04: día local de 25 h (fin de DST 25/10/2026) con muestreo de 30 min."""
    db = catalog.db
    dataset: dict = {}
    # 3 días UTC de muestras cada 30 min: 24/10 00:00Z -> 27/10 00:00Z
    total = hourly_energy_series(
        dataset,
        ENERGY_ENTITY,
        datetime(2026, 10, 24, tzinfo=UTC),
        datetime(2026, 10, 27, tzinfo=UTC),
        step_minutes=30,
    )
    assert total == 144
    rest = make_rest(dataset)

    result = await run_backfill(
        rest,
        db,
        catalog.source.id,
        catalog.specs,
        start_utc=datetime(2026, 10, 24, tzinfo=UTC),
        end_utc=datetime(2026, 10, 27, tzinfo=UTC),
        chunk_hours=24,
        entity_pks=catalog.pks,
    )
    assert result.inserted == 144

    events = await list_state_events(db, catalog.pks[ENERGY_ENTITY])
    assert len(events) == 144  # sin doble conteo en fronteras de ventana

    # El día local 25/10/2026 en Madrid dura 25 h: [24T22:00Z, 25T23:00Z)
    day_start, day_end = local_day_bounds_utc(date(2026, 10, 25), TZ)
    assert (day_end - day_start).total_seconds() == 25 * 3600
    in_day = [event for event in events if day_start <= event.occurred_at < day_end]
    assert len(in_day) == 50  # 25 h * 2 muestras/hora

    # Atribución por día local: la muestra de las 25T23:00Z es del día 26 local
    boundary = [event for event in events if event.occurred_at == day_end]
    assert len(boundary) == 1
    assert local_date_of(boundary[0].occurred_at, TZ) == date(2026, 10, 26)


async def test_backfill_error_recorded_sanitized_and_cursor_kept(catalog):
    """T03: fallo de fuente -> run en error, mensaje saneado, cursor sin avanzar."""
    db = catalog.db
    source_id = catalog.source.id  # antes de cualquier rollback (expira objetos)
    good: dict = {}
    hourly_energy_series(
        good, ENERGY_ENTITY, datetime(2026, 12, 23, tzinfo=UTC), datetime(2026, 12, 24, tzinfo=UTC)
    )
    rest_good = make_rest(good)
    await run_backfill(
        rest_good,
        db,
        source_id,
        catalog.specs,
        start_utc=datetime(2026, 12, 23, tzinfo=UTC),
        end_utc=datetime(2026, 12, 25, tzinfo=UTC),
        chunk_hours=24,
        entity_pks=catalog.pks,
    )
    cursor_before = await get_cursor(db, source_id, BACKFILL_STREAM)
    assert cursor_before is not None and cursor_before.last_event_at is not None

    rest_bad = make_rest({}, scenario="rate_limited")
    # Ventana con trabajo pendiente (cursor en 25T00): el nuevo chunk falla
    with pytest.raises(HaConnectorError) as excinfo:
        await run_backfill(
            rest_bad,
            db,
            source_id,
            catalog.specs,
            start_utc=datetime(2026, 12, 23, tzinfo=UTC),
            end_utc=datetime(2026, 12, 26, tzinfo=UTC),
            chunk_hours=24,
            entity_pks=catalog.pks,
        )
    assert isinstance(excinfo.value, HaRateLimited)

    runs = list(
        (await db.execute(select(CollectionRun).order_by(CollectionRun.id.desc()))).scalars()
    )
    failed = runs[0]
    assert failed.status == "error"
    assert failed.sanitized_error is not None
    assert "429" in failed.sanitized_error or "RateLimited" in failed.sanitized_error
    assert "test-token" not in failed.sanitized_error
    assert "ha.test.invalid" not in failed.sanitized_error

    cursor_after = await get_cursor(db, source_id, BACKFILL_STREAM)
    assert cursor_after.last_event_at == cursor_before.last_event_at


async def test_worker_lock_single_instance(db_session):
    """El advisory lock impide dos workers simultáneos (docs/architecture.md)."""
    from sqlalchemy import text

    from app.repositories.catalog import release_worker_lock, try_acquire_worker_lock

    # Clave distinta a la del worker real (42123) para no chocar con una
    # instancia en ejecución durante las pruebas.
    test_lock_key = 987654

    first = await try_acquire_worker_lock(db_session, test_lock_key)
    assert first is True
    # El mismo lock desde otra conexión no se puede adquirir
    from app.core.db import build_db_engine, build_session_factory

    engine = build_db_engine(make_test_settings(), timeout=5)
    factory = build_session_factory(engine)
    async with factory() as other:
        second = await try_acquire_worker_lock(other, test_lock_key)
        assert second is False
    await release_worker_lock(db_session, test_lock_key)
    async with factory() as other:
        third = await try_acquire_worker_lock(other, test_lock_key)
        assert third is True
        await other.execute(text("SELECT 1"))
    await engine.dispose()
