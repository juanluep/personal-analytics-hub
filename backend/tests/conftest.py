"""Fixtures comunes: ajustes de prueba, BD desechable, catálogo y cliente API.

Las pruebas de integración usan el PostgreSQL desechable de
``compose.dev.yaml``; si no está disponible se omiten (nunca se simula una
base de datos real, docs/testing.md).
"""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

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
    "collection_runs",
    "collection_cursors",
    "entities",
    "data_sources",
    "sessions",
    "users",
)


def make_test_settings(**overrides) -> Settings:
    """Ajustes aislados del entorno local (sin leer ``.env``)."""
    values: dict = {
        "app_env": "development",
        "app_timezone": "Europe/Madrid",
        "db_host": os.environ.get("PAH_TEST_DB_HOST", "127.0.0.1"),
        "db_port": int(os.environ.get("PAH_TEST_DB_PORT", "5432")),
        "db_name": os.environ.get("PAH_TEST_DB_NAME", "personal_analytics"),
        "db_user": os.environ.get("PAH_TEST_DB_USER", "pah_app"),
        "db_password": os.environ.get("PAH_TEST_DB_PASSWORD", "pah_dev_password"),
        "ha_entity_map": str(MAP_PATH),
        "log_level": "WARNING",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


@pytest_asyncio.fixture
async def db_session():
    """Sesión de BD con limpieza antes de cada prueba; omite si no hay BD."""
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
