"""Motor y sesiones asíncronas de SQLAlchemy 2 para la API y el worker."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings


def build_db_engine(settings: Settings, *, timeout: float | None = None) -> AsyncEngine:
    """Crea el motor asíncrono (psycopg) con ``pool_pre_ping``.

    El ``timeout`` permite probar la indisponibilidad de la base de datos de
    forma rápida (health ``ready`` y pruebas).
    """
    connect_args: dict[str, Any] = {}
    if timeout is not None:
        connect_args["connect_timeout"] = int(timeout)
    return create_async_engine(
        settings.sqlalchemy_async_url,
        pool_pre_ping=True,
        connect_args=connect_args,
    )


def build_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Fábrica de sesiones asíncronas."""
    return async_sessionmaker(engine, expire_on_commit=False)


async def session_dependency(
    factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Dependencia FastAPI: una sesión por petición con rollback final."""
    async with factory() as session:
        yield session
