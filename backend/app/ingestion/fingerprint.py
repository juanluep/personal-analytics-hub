"""Huella canónica de eventos (docs/database.md).

La deduplicación no se hace solo por valor: la huella combina fuente, entidad,
instante de origen, estado y atributos relevantes.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

# Atributos que participan en la huella; ``friendly_name`` se excluye porque
# su cambio no implica una medición distinta.
FINGERPRINT_ATTR_KEYS = ("unit_of_measurement", "device_class", "state_class", "hvac_mode")


def _canonical_attributes(attributes: dict) -> dict:
    return {key: attributes[key] for key in FINGERPRINT_ATTR_KEYS if key in attributes}


def canonical_fingerprint(
    source_key: str,
    entity_id: str,
    occurred_at: datetime,
    state_raw: str,
    attributes: dict,
) -> str:
    """SHA-256 del contenido canónico de una muestra."""
    moment = occurred_at.astimezone(UTC) if occurred_at.tzinfo else occurred_at.replace(tzinfo=UTC)
    payload = json.dumps(
        {
            "source": source_key,
            "entity_id": entity_id,
            "occurred_at": moment.isoformat(),
            "state": state_raw,
            "attributes": _canonical_attributes(attributes),
        },
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
