"""Listener WebSocket contra un mock local: allowlist, deduplicación y auth.

Nunca se abre una conexión a HA real; el servidor WebSocket sintético
implementa el handshake documentado (auth_required/auth_ok/subscribe_events).
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest

from app.connectors.home_assistant.client_ws import HaWebSocketClient, backoff_delay
from app.connectors.home_assistant.errors import HaAuthError
from app.connectors.home_assistant.mock_server import MockHaWebSocketServer
from app.core.db import build_db_engine, build_session_factory
from app.ingestion.listener import make_event_handler
from app.repositories.ingestion import count_state_events
from tests.conftest import make_test_settings
from tests.fixtures import make_state_changed_event

WS_TOKEN = "ws-test-token"
CLIMATE_ON = "binary_sensor.aire_juanlu_encendido"
PERSONAL = "device_tracker.pixel_9_pro_xl"


def test_backoff_strategy_bounded_and_growing():
    import random

    random.seed(20261231)
    first = backoff_delay(0)
    second = backoff_delay(1)
    assert 0.5 <= first <= 1.5
    assert 1.0 <= second <= 3.0
    capped = [backoff_delay(20) for _ in range(50)]
    assert all(delay <= 90.0 for delay in capped)  # cap 60 con jitter 0.5
    assert backoff_delay(0) <= backoff_delay(6)


async def test_ws_listener_ingests_allowlisted_events_once(catalog):
    db = catalog.db
    events = [
        make_state_changed_event(CLIMATE_ON, datetime(2026, 12, 30, 10, 0, tzinfo=UTC), "on"),
        # Repetición del mismo evento: debe deduplicarse por huella
        make_state_changed_event(CLIMATE_ON, datetime(2026, 12, 30, 10, 0, tzinfo=UTC), "on"),
        # Entidad personal excluida de la ingesta en fase 1
        make_state_changed_event(PERSONAL, datetime(2026, 12, 30, 10, 5, tzinfo=UTC), "casa"),
    ]
    server = MockHaWebSocketServer(WS_TOKEN, events)
    await server.start()

    engine = build_db_engine(make_test_settings(), timeout=5)
    factory = build_session_factory(engine)
    try:
        async with factory() as handler_db:
            specs_by_entity = {spec.entity_id: spec for spec in catalog.specs_enabled}
            handler = make_event_handler(
                handler_db, catalog.source.id, specs_by_entity, catalog.pks
            )
            client = HaWebSocketClient(server.url, WS_TOKEN, handler, connect_timeout=5)
            task = asyncio.create_task(client.listen_forever(asyncio.Event()))
            try:
                stored = 0
                for _ in range(100):
                    await asyncio.sleep(0.05)
                    stored = await count_state_events(db, catalog.pks[CLIMATE_ON])
                    if stored >= 1:
                        break
                assert stored == 1
                personal_stored = await count_state_events(db, catalog.pks.get(PERSONAL, -1))
                assert personal_stored == 0  # allowlist excluye personal (fase 1)
            finally:
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
    finally:
        await server.stop()
        await engine.dispose()


async def test_ws_listener_rejects_invalid_token(catalog):
    server = MockHaWebSocketServer(WS_TOKEN, [], scenario="auth_invalid")
    await server.start()

    async def noop(event: dict) -> None:
        return None

    client = HaWebSocketClient(server.url, "otro-token", noop, connect_timeout=5)
    try:
        with pytest.raises(HaAuthError):
            await asyncio.wait_for(client.listen_forever(asyncio.Event()), timeout=5)
    finally:
        await server.stop()
