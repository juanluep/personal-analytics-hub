"""Constructores de datos sintéticos (sin datos personales, docs/testing.md)."""

from __future__ import annotations

from datetime import datetime, timedelta

from app.connectors.home_assistant.mock_server import push_state


def hourly_energy_series(
    dataset: dict,
    entity_id: str,
    start_utc: datetime,
    end_utc: datetime,
    *,
    initial: float = 100.0,
    growth: float = 0.5,
    step_minutes: int = 60,
) -> int:
    """Contador ``total_increasing`` sintético de ``start`` a ``end`` (exclusivo).

    Devuelve el número de muestras añadidas.
    """
    count = 0
    value = initial
    cursor = start_utc
    step = timedelta(minutes=step_minutes)
    while cursor < end_utc:
        push_state(dataset, entity_id, cursor, f"{value:.3f}", {"state_class": "total_increasing"})
        value += growth
        cursor += step
        count += 1
    return count


def make_state_changed_event(
    entity_id: str,
    occurred_at: datetime,
    state: str,
    attributes: dict | None = None,
) -> dict:
    """Evento ``state_changed`` en el formato del WebSocket de HA."""
    from app.core.timeutil import format_ha_instant

    instant = format_ha_instant(occurred_at)
    return {
        "event_type": "state_changed",
        "data": {
            "entity_id": entity_id,
            "old_state": None,
            "new_state": {
                "entity_id": entity_id,
                "state": state,
                "last_changed": instant,
                "last_updated": instant,
                "attributes": attributes or {},
            },
        },
    }
