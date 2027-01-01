"""Fixtures comunes: ajustes de prueba, BD desechable, catálogo y cliente API.

Las pruebas de integración usan el PostgreSQL desechable de
``compose.dev.yaml``; si no está disponible se omiten (nunca se simula una
base de datos real, docs/testing.md).
"""

from __future__ import annotations

import os
from datetime import date as date_type
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text

from app.core.config import Settings
from app.core.db import build_db_engine, build_session_factory
from app.repositories.catalog import (
    HOME_ASSISTANT_KEY,
    ensure_data_source,
    ensure_entities,
    entity_pks_by_id,
)

MAP_PATH = Path(__file__).resolve().parents[2] / "config" / "entities.example.json"

# Tablas en orden inverso de dependencias para limpiar entre pruebas
TABLES_TO_CLEAN = (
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
    "entities",
    "data_sources",
    "known_zones",
    "places",
    "weather_daily",
    "reports",
    "app_settings",
    "sessions",
    "users",
)


TEST_DB_NAME = "personal_analytics_test"


def make_test_settings(**overrides) -> Settings:
    """Ajustes aislados del entorno local (sin leer ``.env``).

    Las pruebas usan una base propia (``personal_analytics_test``), jamás la
    BD de captura del worker, para no destruir datos reales.
    """
    values: dict = {
        "app_env": "development",
        "app_timezone": "Europe/Madrid",
        "db_host": os.environ.get("PAH_TEST_DB_HOST", "127.0.0.1"),
        "db_port": int(os.environ.get("PAH_TEST_DB_PORT", "5432")),
        "db_name": os.environ.get("PAH_TEST_DB_NAME", TEST_DB_NAME),
        "db_user": os.environ.get("PAH_TEST_DB_USER", "pah_app"),
        "db_password": os.environ.get("PAH_TEST_DB_PASSWORD", "pah_dev_password"),
        "ha_entity_map": str(MAP_PATH),
        "log_level": "WARNING",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


@pytest.fixture(scope="session")
def test_database():
    """Crea (si falta) la BD de pruebas y aplica las migraciones una vez.

    Con ``PAH_DATABASE_URL`` el entorno de Alembic apunta a esta BD, nunca a
    la de captura.
    """
    import psycopg

    settings = make_test_settings()
    admin_dsn = (
        f"host={settings.db_host} port={settings.db_port} "
        f"user={settings.db_user} password={settings.db_password} dbname=postgres"
    )
    try:
        with psycopg.connect(admin_dsn, connect_timeout=5) as connection:
            connection.autocommit = True
            connection.execute(f'CREATE DATABASE "{settings.db_name}"')
    except psycopg.errors.DuplicateDatabase:
        pass  # ya existe de ejecuciones anteriores

    os.environ["PAH_DATABASE_URL"] = settings.sqlalchemy_url
    from alembic import command
    from alembic.config import Config

    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    alembic_cfg = Config(str(alembic_ini))
    alembic_cfg.set_main_option("script_location", "migrations")
    command.upgrade(alembic_cfg, "head")
    yield settings.db_name
    os.environ.pop("PAH_DATABASE_URL", None)


@pytest_asyncio.fixture
async def db_session(test_database):
    """Sesión de BD de pruebas con limpieza antes de cada prueba; omite si no hay BD."""
    settings = make_test_settings()
    engine = build_db_engine(settings, timeout=5)
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception as exc:
        await engine.dispose()
        pytest.skip(f"PostgreSQL de desarrollo no disponible ({type(exc).__name__})")
        return
    factory = build_session_factory(engine)
    async with factory() as session:
        for table in TABLES_TO_CLEAN:
            await session.execute(text(f"DELETE FROM {table}"))
        await session.commit()
        yield session
        await session.rollback()
    await engine.dispose()


@pytest_asyncio.fixture
async def catalog(db_session):
    """Catálogo sincronizado con el mapa declarativo real."""
    from app.ingestion.entity_map import load_entity_map

    specs = load_entity_map(str(MAP_PATH), kiosk_enabled=False)
    source = await ensure_data_source(db_session, key=HOME_ASSISTANT_KEY, kind="home_assistant")
    await ensure_entities(db_session, source.id, specs)
    await db_session.commit()
    pks = await entity_pks_by_id(db_session, source.id)
    return SimpleNamespace(
        db=db_session,
        source=source,
        specs=specs,
        pks=pks,
        specs_enabled=[s for s in specs if s.enabled],
    )


@pytest_asyncio.fixture
async def api_client(db_session):
    """Cliente HTTP contra la app con estado inicializado manualmente."""
    from app.api.rate_limit import LoginRateLimiter
    from app.main import create_app

    settings = make_test_settings()
    app = create_app(settings)
    engine = build_db_engine(settings, timeout=5)
    app.state.settings = settings
    app.state.session_factory = build_session_factory(engine)
    app.state.login_rate_limiter = LoginRateLimiter()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield SimpleNamespace(client=client, app=app, settings=settings)
    await engine.dispose()


@pytest_asyncio.fixture
async def consolidated_day(catalog, db_session):
    """Día 2026-12-15 sembrado con datos sintéticos y ya consolidado."""
    from app.analytics.consolidate import DayConsolidator
    from app.analytics.keys import load_analytics_keys
    from tests.seed_day import seed_full_day

    keys = load_analytics_keys(str(MAP_PATH))
    await seed_full_day(db_session, catalog.pks)
    consolidator = DayConsolidator(db_session, catalog.pks, keys, ZoneInfo("Europe/Madrid"))
    await consolidator.consolidate_day(date_type(2026, 12, 15))
    return date_type(2026, 12, 15)
