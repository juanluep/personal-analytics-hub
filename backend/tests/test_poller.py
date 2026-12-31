"""Sondeo REST: filtro por allowlist, deduplicación y registro de éxito."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select

from app.connectors.home_assistant.client_rest import HaRestClient
from app.connectors.home_assistant.mock_server import build_rest_transport, push_state
from app.ingestion.poller import poll_once
from app.models import CollectionCursor, CollectionRun, DataSource
from app.repositories.ingestion import count_state_events

ENERGY_ENTITY = "sensor.cuartillo_inversor_rendimiento_total"
PERSONAL = "device_tracker.pixel_9_pro_xl"


def make_rest(dataset) -> HaRestClient:
    transport = build_rest_transport(dataset)
    return HaRestClient(
        "http://ha.test.invalid", "test-token-synthetic", verify_tls=False, transport=transport
    )


async def test_poll_filters_allowlist_and_deduplicates(catalog):
    db = catalog.db
    dataset: dict = {}
    for minute, value in ((0, "100.0"), (30, "101.5"), (45, "102.0")):
        push_state(
            dataset,
            ENERGY_ENTITY,
            datetime(2026, 12, 30, 9, minute, tzinfo=UTC),
            value,
        )
    # Tracker: coordenadas sintéticas públicas (centro de Sevilla), sin PII
    push_state(
        dataset,
        PERSONAL,
        datetime(2026, 12, 30, 9, 45, tzinfo=UTC),
        "casa",
        {"latitude": 37.3891, "longitude": -5.9845, "gps_accuracy": 25},
    )
    rest = make_rest(dataset)
    specs_by_entity = {spec.entity_id: spec for spec in catalog.specs_enabled}

    first = await poll_once(rest, db, catalog.source.id, specs_by_entity, catalog.pks)
    # Energía a state_events; tracker a location_samples (nunca state_events)
    assert first["inserted"] == 1
    assert first["tracker_inserted"] == 1
    assert first["skipped"] == 0

    from sqlalchemy import func, select

    from app.models import Entity, LocationSample, StateEvent

    gps_rows = await db.execute(select(func.count()).select_from(LocationSample))
    assert gps_rows.scalar_one() == 1
    tracker_events = (
        await db.execute(
            select(StateEvent)
            .join(Entity, StateEvent.entity_id == Entity.id)
            .where(Entity.entity_id == PERSONAL)
        )
    ).scalar_one_or_none()
    assert tracker_events is None  # GPS jamás en state_events

    # Muestra inalterada: el sondeo repetido no fabrica muestras nuevas
    second = await poll_once(rest, db, catalog.source.id, specs_by_entity, catalog.pks)
    assert second["inserted"] == 0
    assert second["duplicated"] == 1
    assert second["tracker_duplicated"] == 1
    assert await count_state_events(db, catalog.pks[ENERGY_ENTITY]) == 1

    # Nueva medición con marca de origen distinta sí se persiste
    push_state(dataset, ENERGY_ENTITY, datetime(2026, 12, 30, 10, 0, tzinfo=UTC), "103.0")
    third = await poll_once(rest, db, catalog.source.id, specs_by_entity, catalog.pks)
    assert third["inserted"] == 1
    assert await count_state_events(db, catalog.pks[ENERGY_ENTITY]) == 2


async def test_poll_records_run_success_and_source_timestamp(catalog):
    db = catalog.db
    dataset: dict = {}
    push_state(dataset, ENERGY_ENTITY, datetime(2026, 12, 30, 11, 0, tzinfo=UTC), "104.0")
    rest = make_rest(dataset)
    specs_by_entity = {spec.entity_id: spec for spec in catalog.specs_enabled}

    await poll_once(rest, db, catalog.source.id, specs_by_entity, catalog.pks)

    run = (
        await db.execute(select(CollectionRun).where(CollectionRun.job_key == "ha_poll"))
    ).scalar_one()
    assert run.status == "success"
    assert run.ended_at is not None
    assert run.counts["inserted"] == 1

    source = (
        await db.execute(select(DataSource).where(DataSource.id == catalog.source.id))
    ).scalar_one()
    assert source.last_success_at is not None

    cursor = (
        await db.execute(select(CollectionCursor).where(CollectionCursor.stream == "poll"))
    ).scalar_one()
    assert cursor.last_event_at == datetime(2026, 12, 30, 11, 0, tzinfo=UTC)
