"""Pruebas del conector REST de HA (T01) y de errores saneados (T03).

Usan el mock sintético: nunca se contacta con HA real ni datos personales.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.connectors.home_assistant.client_rest import HaRestClient
from app.connectors.home_assistant.errors import (
    HaAuthError,
    HaRateLimited,
    HaTimeout,
    HaUnavailable,
)
from app.connectors.home_assistant.mock_server import build_rest_transport
from tests.fixtures import hourly_energy_series

BASE = "http://ha.test.invalid"
TOKEN = "test-token-synthetic"


def make_client(dataset, *, scenario: str = "ok", timeout: float = 5.0) -> HaRestClient:
    transport = build_rest_transport(dataset, scenario=scenario)
    return HaRestClient(BASE, TOKEN, verify_tls=False, timeout=timeout, transport=transport)


@pytest.fixture
def week_dataset() -> dict:
    dataset: dict = {}
    hourly_energy_series(
        dataset,
        "sensor.sintetico_rendimiento_total",
        datetime(2026, 12, 23, tzinfo=UTC),
        datetime(2026, 12, 30, tzinfo=UTC),
    )
    return dataset


async def test_api_status_ok(week_dataset):
    client = make_client(week_dataset)
    payload = await client.api_status()
    assert payload == {"message": "API running."}
    await client.aclose()


async def test_get_state_current_sample(week_dataset):
    client = make_client(week_dataset)
    sample = await client.get_state("sensor.sintetico_rendimiento_total")
    assert sample.entity_id == "sensor.sintetico_rendimiento_total"
    assert sample.last_changed == datetime(2026, 12, 29, 23, 0, tzinfo=UTC)
    await client.aclose()


async def test_get_state_missing_entity_is_unavailable(week_dataset):
    client = make_client(week_dataset)
    with pytest.raises(HaUnavailable):
        await client.get_state("sensor.no_existe")
    await client.aclose()


async def test_history_requires_explicit_end_time(week_dataset):
    """T01: sin ``end_time`` HA recorta la ventana; el cliente lo detecta."""
    client = make_client(week_dataset)
    with pytest.raises(ValueError, match="end"):
        await client.get_history(
            datetime(2026, 12, 23, tzinfo=UTC), None, ["sensor.sintetico_rendimiento_total"]
        )
    with pytest.raises(ValueError):
        await client.get_history(
            datetime(2026, 12, 24, tzinfo=UTC),
            datetime(2026, 12, 23, tzinfo=UTC),
            ["sensor.sintetico_rendimiento_total"],
        )
    await client.aclose()


async def test_history_parses_all_days_with_end_time(week_dataset):
    """T01: 7 días completos con ``end_time`` explícito."""
    client = make_client(week_dataset)
    history = await client.get_history(
        datetime(2026, 12, 23, tzinfo=UTC),
        datetime(2026, 12, 30, tzinfo=UTC),
        ["sensor.sintetico_rendimiento_total"],
    )
    samples = history["sensor.sintetico_rendimiento_total"]
    assert len(samples) == 168
    assert samples[0].last_changed == datetime(2026, 12, 23, 0, 0, tzinfo=UTC)
    assert samples[-1].last_changed == datetime(2026, 12, 29, 23, 0, tzinfo=UTC)
    await client.aclose()


async def test_history_includes_initial_state_of_window(week_dataset):
    """La respuesta incluye el estado previo al inicio de la ventana."""
    client = make_client(week_dataset)
    history = await client.get_history(
        datetime(2026, 12, 25, tzinfo=UTC),
        datetime(2026, 12, 26, tzinfo=UTC),
        ["sensor.sintetico_rendimiento_total"],
    )
    samples = history["sensor.sintetico_rendimiento_total"]
    # estado inicial (muestra en el límite) + 24 muestras dentro de (start, end]
    assert len(samples) == 25
    assert samples[0].last_changed == datetime(2026, 12, 25, 0, 0, tzinfo=UTC)
    await client.aclose()


async def test_history_entities_without_data_are_absent(week_dataset):
    client = make_client(week_dataset)
    history = await client.get_history(
        datetime(2026, 12, 25, tzinfo=UTC),
        datetime(2026, 12, 26, tzinfo=UTC),
        ["sensor.sintetico_rendimiento_total", "sensor.sin_historico"],
    )
    assert "sensor.sin_historico" not in history
    await client.aclose()


async def test_auth_error_is_sanitized(week_dataset):
    """T03: 401 -> HaAuthError; el mensaje no contiene token ni URL."""
    client = make_client(week_dataset, scenario="auth_invalid")
    with pytest.raises(HaAuthError) as excinfo:
        await client.api_status()
    message = str(excinfo.value)
    assert TOKEN not in message
    assert BASE not in message
    await client.aclose()


async def test_rate_limit_reports_retry_after(week_dataset):
    client = make_client(week_dataset, scenario="rate_limited")
    with pytest.raises(HaRateLimited) as excinfo:
        await client.api_status()
    assert excinfo.value.retry_after == 30
    await client.aclose()


async def test_timeout_does_not_produce_false_zeroes(week_dataset):
    """T03: el timeout se reporta; nunca se genera un valor por defecto."""
    client = make_client(week_dataset, scenario="timeout", timeout=0.05)
    with pytest.raises(HaTimeout):
        await client.api_status()
    await client.aclose()


async def test_boundary_sample_fetched_by_overlapping_windows(week_dataset):
    """El mock devuelve la muestra límite en dos ventanas: deduplica la ingesta."""
    client = make_client(week_dataset)
    first = await client.get_history(
        datetime(2026, 12, 24, tzinfo=UTC),
        datetime(2026, 12, 25, tzinfo=UTC),
        ["sensor.sintetico_rendimiento_total"],
    )
    second = await client.get_history(
        datetime(2026, 12, 25, tzinfo=UTC),
        datetime(2026, 12, 26, tzinfo=UTC),
        ["sensor.sintetico_rendimiento_total"],
    )
    boundary_first = first["sensor.sintetico_rendimiento_total"][-1]
    boundary_second = second["sensor.sintetico_rendimiento_total"][0]
    assert boundary_first.last_changed == datetime(2026, 12, 25, 0, 0, tzinfo=UTC)
    assert boundary_second.last_changed == datetime(2026, 12, 25, 0, 0, tzinfo=UTC)
    assert boundary_first.state == boundary_second.state
    await client.aclose()
