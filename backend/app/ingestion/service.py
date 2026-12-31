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
    source_id: int,
    specs_by_entity: dict[str, EntitySpec],
    entity_pks: dict[str, int],
    samples: list[HaSample],
    *,
    prev_values: dict[str, Decimal | None] | None = None,
) -> dict[str, int]:
    """Ingere una tanda de muestras ya filtradas por allowlist.

    Mantiene el último valor numérico por entidad para detectar reinicios de
    contadores en secuencias ordenadas (backfill). El tracker (GPS) se enruta
    a ``location_samples`` con TTL: jamás llega a ``state_events``.
    """
    prev_values = dict(prev_values or {})
    inserted = 0
    duplicated = 0
    skipped = 0
    tracker_inserted = 0
    tracker_duplicated = 0
    tracker_skipped = 0
    for sample in samples:
        spec = specs_by_entity.get(sample.entity_id)
        if spec is None or not spec.enabled:
            skipped += 1
            continue
        if spec.role == "tracker":
            # GPS: tabla aparte con huella y TTL de 7 días (fase 3b)
            outcome = await _ingest_tracker_sample(db, source_id, spec, sample)
            if outcome is None:
                tracker_skipped += 1
            elif outcome:
                tracker_inserted += 1
            else:
                tracker_duplicated += 1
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
        "tracker_inserted": tracker_inserted,
        "tracker_duplicated": tracker_duplicated,
        "tracker_skipped": tracker_skipped,
    }


def _float_or_none(value: object) -> float | None:
    try:
        if value is None or value == "":
            return None
        parsed = float(value)  # type: ignore[arg-type]
        return parsed if parsed == parsed else None  # rechaza NaN
    except (TypeError, ValueError):
        return None


async def _ingest_tracker_sample(
    db: AsyncSession, source_id: int, spec: EntitySpec, sample: HaSample
) -> bool | None:
    """Convierte una muestra del tracker en ``location_samples``.

    Devuelve True (insertada), False (duplicada por huella) o None (sin
    coordenadas válidas: se descarta sin inventar posición).
    """
    from app.repositories.mobility import insert_location_sample

    latitude = _float_or_none(sample.attributes.get("latitude"))
    longitude = _float_or_none(sample.attributes.get("longitude"))
    if latitude is None or longitude is None:
        return None
    accuracy = _float_or_none(
        sample.attributes.get("gps_accuracy") or sample.attributes.get("accuracy")
    )
    speed = _float_or_none(sample.attributes.get("speed"))
    raw_zones = sample.attributes.get("in_zones") or []
    if isinstance(raw_zones, str):
        raw_zones = [raw_zones]
    zone_keys = [str(zone) for zone in raw_zones][:16]

    fingerprint = canonical_fingerprint(
        SOURCE_KEY,
        spec.entity_id,
        sample.last_updated,
        f"{latitude:.6f},{longitude:.6f}",
        {"accuracy": accuracy, "zones": zone_keys},
    )
    return await insert_location_sample(
        db,
        source_id=source_id,
        observed_at=sample.last_updated,
        latitude=latitude,
        longitude=longitude,
        accuracy_m=accuracy,
        speed_mps=speed,
        zone_keys=zone_keys,
        quality=["observed"],
        fingerprint=fingerprint,
    )
