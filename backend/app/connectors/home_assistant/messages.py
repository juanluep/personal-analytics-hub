"""Mensajes de la API de Home Assistant: muestras de estado e histórico.

Definiciones de docs/home-assistant.md:
- ``last_changed`` = cambio de estado; ``last_updated`` = cambio de estado o
  atributos. Ninguno garantiza una medición física nueva; PAH registra ambos.
- El histórico responde una lista por entidad solicitada.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from app.core.timeutil import parse_instant


@dataclass(frozen=True, slots=True)
class HaSample:
    """Una muestra de estado tal como llega de HA (sin saneo previo)."""

    entity_id: str
    state: str
    last_changed: datetime
    last_updated: datetime
    attributes: dict = field(default_factory=dict)


def parse_sample(payload: dict) -> HaSample:
    """Parsea un objeto de estado de HA con tolerancia a campos ausentes."""
    last_updated = payload.get("last_updated") or payload.get("last_changed")
    if last_updated is None:
        raise ValueError("Muestra sin marca de tiempo (last_changed/last_updated)")
    last_changed = payload.get("last_changed") or last_updated
    return HaSample(
        entity_id=payload["entity_id"],
        state=str(payload["state"]),
        last_changed=parse_instant(last_changed),
        last_updated=parse_instant(last_updated),
        attributes=dict(payload.get("attributes") or {}),
    )


def parse_history(payload: list) -> dict[str, list[HaSample]]:
    """Parsea la respuesta de ``/api/history/period/``: lista por entidad."""
    result: dict[str, list[HaSample]] = {}
    for entity_rows in payload:
        if not entity_rows:
            continue
        samples = [parse_sample(item) for item in entity_rows]
        # La respuesta agrupa por entidad; la clave real viene en cada fila.
        key = samples[0].entity_id
        result.setdefault(key, []).extend(samples)
    return result
