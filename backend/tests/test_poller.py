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
    push_state(dataset, PERSONAL, datetime(2026, 12, 30, 9, 45, tzinfo=UTC), "casa")
    rest = make_rest(dataset)
    specs_by_entity = {spec.entity_id: spec for spec in catalog.specs_enabled}

    first = await poll_once(rest, db, catalog.source.id, specs_by_entity, catalog.pks)
    # /api/states devuelve el último estado por entidad: energía insertada y
    # tracker ENRUTADO a location_samples (fase 3b), nunca a state_events
    assert first["inserted"] == 1
    assert first["tracker_routed"] == 1
    assert first["skipped"] == 0

    # Muestra inalterada: el sondeo repetido no fabrica eventos nuevos
    second = await poll_once(rest, db, catalog.source.id, specs_by_entity, catalog.pks)
    assert second["inserted"] == 0
    assert second["duplicated"] == 1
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
