"""Semilla de datos sintéticos para las pruebas E2E (fase 5).

Crea el usuario e2e y un día completo de datos en la BD de pruebas
(personal_analytics_test), sin datos personales: coordenadas públicas
del centro de Sevilla. Ejecutado por Playwright antes de levantar servers.
"""

from __future__ import annotations

import asyncio
import sys
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text

from app.analytics.consolidate import DayConsolidator
from app.analytics.keys import load_analytics_keys
from app.api.auth import hash_password
from app.core.db import build_db_engine, build_session_factory
from app.models import User
from app.repositories.catalog import (
    ensure_data_source,
    ensure_entities,
    entity_pks_by_id,
)
from tests.conftest import MAP_PATH, make_test_settings
from tests.seed_day import seed_full_day

E2E_DAY = date(2026, 12, 15)


async def seed() -> None:
    settings = make_test_settings()
    engine = build_db_engine(settings, timeout=5)
    factory = build_session_factory(engine)
    async with factory() as db:
        for table in (
            "state_events",
            "location_samples",
            "place_candidates",
            "place_corrections",
            "visits",
            "detected_stops",
            "energy_daily",
            "climate_daily",
            "climate_intervals",
            "activity_daily",
            "pilates_sessions",
            "audit_events",
            "collection_runs",
            "collection_cursors",
            "weather_daily",
            "entities",
            "data_sources",
            "known_zones",
            "places",
            "sessions",
            "users",
        ):
            await db.execute(text(f"DELETE FROM {table}"))
        await db.commit()

        from app.ingestion.entity_map import load_entity_map

        specs = load_entity_map(str(MAP_PATH))
        source = await ensure_data_source(db, key="home_assistant", kind="home_assistant")
        await ensure_entities(db, source.id, specs)
        pks = await entity_pks_by_id(db, source.id)
        await seed_full_day(db, pks)

        consolidator = DayConsolidator(
            db, pks, load_analytics_keys(str(MAP_PATH)), ZoneInfo("Europe/Madrid")
        )
        await consolidator.consolidate_day(E2E_DAY)

        db.add(User(username="juanlu", password_hash=hash_password("correcto-caballo-13")))
        await db.commit()
    await engine.dispose()
    print(f"Semilla E2E lista para {E2E_DAY.isoformat()}")


if __name__ == "__main__":
    asyncio.run(seed())
