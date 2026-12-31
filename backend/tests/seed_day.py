"""Datos sintéticos de un día completo para las pruebas de fase 2.

Día 2026-12-15 (Madrid, UTC+1): [2026-12-14T23:00Z, 2026-12-15T23:00Z).
Energía diseñada para reproducir el caso T06 (P=12.8, I=5.2, X=3.2) y
climatización con dos equipos solapados (T09). Sin datos personales.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import StateEvent

DAY = datetime(2026, 12, 15)
START = datetime(2026, 12, 14, 23, 0, tzinfo=UTC)  # inicio local del día
END = datetime(2026, 12, 15, 23, 0, tzinfo=UTC)  # fin local del día

SOLAR = "sensor.cuartillo_inversor_rendimiento_total"
IMPORT = "sensor.salita_medidor_de_energia_consumo"
EXPORT = "sensor.salita_medidor_de_energia_energia_exportada"
HELPER_IMPORT = "sensor.energia_importada_diaria"
HELPER_EXPORT = "sensor.energia_exportada_diaria"
HELPER_PRODUCTION = "sensor.energia_producida_diaria"
JUANLU_MODE = "climate.estudio_juanlu_aire_juanlu"
JUANLU_COUNTER = "sensor.estudio_juanlu_aire_juanlu_consumo_total_de_energia"
CHARO_MODE = "climate.aire_charo"
CHARO_COUNTER = "sensor.aire_charo_consumo_total_de_energia"


async def seed_event(
    db: AsyncSession, pk: int, at: datetime, state: str, value: str | None = None
) -> None:
    """Inserta un evento sintético directo (fingerprint único por inserción)."""
    db.add(
        StateEvent(
            entity_id=pk,
            occurred_at=at,
            received_at=datetime.now(UTC),
            state_raw=state,
            value_numeric=Decimal(value) if value is not None else None,
            unit=None,
            attributes={},
            quality=["observed"],
            fingerprint=uuid4().hex,
        )
    )


async def seed_full_day(db: AsyncSession, pks: dict[str, int]) -> None:
    """Día con P=12.8, I=5.2, X=3.2 y dos aires solapados 2 h cada uno."""
    # Contadores: lectura anterior y posterior delimitan el día completo
    await seed_event(db, pks[SOLAR], START - _h(1), "1000", "1000")
    await seed_event(db, pks[SOLAR], END + _h(2), "1012.8", "1012.8")

    await seed_event(db, pks[IMPORT], START - _h(1), "500", "500")
    await seed_event(db, pks[IMPORT], END + _h(2), "505.2", "505.2")

    await seed_event(db, pks[EXPORT], START - _h(1), "200", "200")
    await seed_event(db, pks[EXPORT], END + _h(2), "203.2", "203.2")

    # Helpers HA (utility_meter diarios): último valor del día
    await seed_event(db, pks[HELPER_IMPORT], START + _h(23), "5.19", "5.19")
    await seed_event(db, pks[HELPER_EXPORT], START + _h(23), "3.15", "3.15")
    await seed_event(db, pks[HELPER_PRODUCTION], START + _h(23), "12.75", "12.75")

    # Juanlu: encendido 1 h -> 3 h (local 00:00 -> 02:00)
    await seed_event(db, pks[JUANLU_MODE], START - _h(2), "off")
    await seed_event(db, pks[JUANLU_MODE], START + _h(1), "cool")
    await seed_event(db, pks[JUANLU_MODE], START + _h(3), "off")
    await seed_event(db, pks[JUANLU_MODE], END + _h(1), "off")
    await seed_event(db, pks[JUANLU_COUNTER], START - _h(1), "448", "448")
    await seed_event(db, pks[JUANLU_COUNTER], END + _h(2), "449", "449")

    # Charo: encendido desde inicio del día hasta 2 h (solapa con Juanlu 1 h)
    await seed_event(db, pks[CHARO_MODE], START - _h(2), "cool")
    await seed_event(db, pks[CHARO_MODE], START + _h(2), "off")
    await seed_event(db, pks[CHARO_MODE], END + _h(1), "off")
    await seed_event(db, pks[CHARO_COUNTER], START - _h(1), "350.76", "350.76")
    await seed_event(db, pks[CHARO_COUNTER], END + _h(2), "350.81", "350.81")

    await db.commit()


def _h(hours: int):
    from datetime import timedelta

    return timedelta(hours=hours)
