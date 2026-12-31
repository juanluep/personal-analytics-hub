"""Servicio común de ingesta: convierte muestras de HA en ``state_events``.

Lo comparten el sondeo REST, el listener WebSocket y el backfill, de modo que
la deduplicación por huella y la calidad se aplican igual en los tres caminos.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.connectors.home_assistant.messages import HaSample
from app.ingestion.entity_map import EntitySpec
from app.ingestion.fingerprint import canonical_fingerprint
from app.ingestion.quality import evaluate_quality, parse_numeric
from app.models import StateEvent
from app.repositories.ingestion import insert_state_event

# Atributos permitidos en ``state_events``; el GPS crudo nunca pasa por aquí.
ATTR_ALLOWLIST = frozenset(
    {
        "unit_of_measurement",
        "device_class",
        "state_class",
        "friendly_name",
        "hvac_mode",
        "hvac_modes",
    }
)

SOURCE_KEY = "home_assistant"


def filter_attributes(attributes: dict) -> dict:
    """Devuelve solo los atributos permitidos (allowlist antes de persistir)."""
    return {key: attributes[key] for key in ATTR_ALLOWLIST if key in attributes}


def build_state_event(
    entity_pk: int,
    spec: EntitySpec,
    sample: HaSample,
    *,
    prev_value: Decimal | None,
) -> StateEvent:
    """Construye el evento ORM sin persistir.

    ``occurred_at`` es el instante de origen (``last_changed``) y
    ``received_at`` el de recepción por PAH (docs/architecture.md).
    """
    occurred_at = sample.last_changed
    return StateEvent(
        entity_id=entity_pk,
        occurred_at=occurred_at,
        received_at=datetime.now(UTC),
        state_raw=sample.state,
        value_numeric=parse_numeric(sample.state),
        unit=spec.unit,
        attributes=filter_attributes(sample.attributes),
        quality=evaluate_quality(sample.state, spec.role, prev_value),
        fingerprint=canonical_fingerprint(
            SOURCE_KEY, spec.entity_id, occurred_at, sample.state, sample.attributes
        ),
    )


async def ingest_samples(
    db: AsyncSession,
    specs_by_entity: dict[str, EntitySpec],
    entity_pks: dict[str, int],
    samples: list[HaSample],
    *,
    prev_values: dict[str, Decimal | None] | None = None,
) -> dict[str, int]:
    """Ingere una tanda de muestras ya filtradas por allowlist.

    Mantiene el último valor numérico por entidad para detectar reinicios de
    contadores en secuencias ordenadas (backfill). Devuelve contadores de
    inserción y deduplicación.
    """
    prev_values = dict(prev_values or {})
    inserted = 0
    duplicated = 0
    skipped = 0
    tracker_routed = 0
    for sample in samples:
        spec = specs_by_entity.get(sample.entity_id)
        if spec is None or not spec.enabled:
            skipped += 1
            continue
        if spec.role == "tracker":
            # El tracker va a location_samples (fase 3b): jamás a state_events,
            # ni siquiera su estado textual con atributos de posición.
            tracker_routed += 1
            continue
        entity_pk = entity_pks.get(sample.entity_id)
        if entity_pk is None:
            skipped += 1
            continue
        event = build_state_event(
            entity_pk,
            spec,
            sample,
            prev_value=prev_values.get(sample.entity_id),
        )
        was_new = await insert_state_event(db, event)
        if was_new:
            inserted += 1
        else:
            duplicated += 1
        if event.value_numeric is not None:
            prev_values[sample.entity_id] = event.value_numeric
    return {
        "inserted": inserted,
        "duplicated": duplicated,
        "skipped": skipped,
        "tracker_routed": tracker_routed,
    }
