"""Herramientas de línea de comandos de PAH.

Uso (desde ``backend/``):
- ``uv run python -m app.cli create-admin --username <usuario>``
- ``uv run python -m app.cli sync-entities``
- ``uv run python -m app.cli run-worker``
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import sys

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging


async def command_create_admin(settings: Settings, username: str) -> int:
    from sqlalchemy import select

    from app.api.auth import hash_password
    from app.core.db import build_db_engine, build_session_factory
    from app.models import User

    password = settings.app_initial_admin_password
    if not password:
        password = getpass.getpass("Contraseña inicial para el usuario: ")
    if len(password) < 12:
        print("La contraseña debe tener al menos 12 caracteres.", file=sys.stderr)
        return 2

    engine = build_db_engine(settings)
    factory = build_session_factory(engine)
    async with factory() as db:
        existing = (
            await db.execute(select(User).where(User.username == username))
        ).scalar_one_or_none()
        if existing is not None:
            print(f"El usuario {username!r} ya existe; no se modifica.", file=sys.stderr)
            return 1
        db.add(User(username=username, password_hash=hash_password(password)))
        await db.commit()
    await engine.dispose()
    print(f"Usuario {username!r} creado.")
    return 0


async def command_sync_entities(settings: Settings) -> int:
    from app.core.db import build_db_engine, build_session_factory
    from app.ingestion.entity_map import load_entity_map
    from app.repositories.catalog import (
        HOME_ASSISTANT_KEY,
        ensure_data_source,
        ensure_entities,
        entity_pks_by_id,
    )

    specs = load_entity_map(settings.ha_entity_map, kiosk_enabled=settings.ha_kiosk_enabled)
    engine = build_db_engine(settings)
    factory = build_session_factory(engine)
    async with factory() as db:
        source = await ensure_data_source(db, key=HOME_ASSISTANT_KEY, kind="home_assistant")
        counts = await ensure_entities(db, source.id, specs)
        await db.commit()
        pks = await entity_pks_by_id(db, source.id)
    await engine.dispose()
    print(
        f"Catálogo sincronizado: {counts['entities_total']} entidades declaradas, "
        f"{counts['entities_created']} creadas, {len(pks)} en catálogo. "
        f"Habilitadas para ingesta: {sum(1 for s in specs if s.enabled)}."
    )
    return 0


async def command_run_worker(settings: Settings) -> int:
    from app.workers.scheduler import run_worker

    await run_worker(settings)
    return 0


async def command_consolidate(settings: Settings, day_iso: str | None) -> int:
    """Consolida un día (por defecto el anterior) en la BD configurada."""
    from datetime import UTC, datetime
    from zoneinfo import ZoneInfo

    from app.analytics.consolidate import DayConsolidator, yesterday_local
    from app.analytics.keys import load_analytics_keys
    from app.core.db import build_db_engine, build_session_factory
    from app.ingestion.entity_map import load_entity_map
    from app.repositories.catalog import (
        HOME_ASSISTANT_KEY,
        ensure_data_source,
        ensure_entities,
        entity_pks_by_id,
    )

    tz = ZoneInfo(settings.app_timezone)
    if day_iso:
        from datetime import date as date_type

        try:
            day = date_type.fromisoformat(day_iso)
        except ValueError:
            print(f"Fecha inválida: {day_iso!r} (se espera YYYY-MM-DD)", file=sys.stderr)
            return 2
    else:
        day = yesterday_local(datetime.now(UTC), tz)

    specs = load_entity_map(settings.ha_entity_map, kiosk_enabled=settings.ha_kiosk_enabled)
    keys = load_analytics_keys(settings.ha_entity_map)
    engine = build_db_engine(settings)
    factory = build_session_factory(engine)
    async with factory() as db:
        source = await ensure_data_source(db, key=HOME_ASSISTANT_KEY, kind="home_assistant")
        await ensure_entities(db, source.id, specs)
        await db.commit()
        pks = await entity_pks_by_id(db, source.id)
        consolidator = DayConsolidator(db, pks, keys, tz, kiosk_enabled=settings.ha_kiosk_enabled)
        counts = await consolidator.consolidate_day(day)
    await engine.dispose()
    print(f"Día {day.isoformat()} consolidado: {counts}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pah", description="Herramientas de PAH")
    subparsers = parser.add_subparsers(dest="command", required=True)

    admin = subparsers.add_parser("create-admin", help="Crea el usuario único")
    admin.add_argument("--username", required=True)

    subparsers.add_parser("sync-entities", help="Sincroniza el mapa declarativo con la BD")
    subparsers.add_parser("run-worker", help="Arranca el worker de adquisición")
    consolidate = subparsers.add_parser("consolidate", help="Consolida un día (analítica fase 2)")
    consolidate.add_argument("--date", default=None, help="YYYY-MM-DD; por defecto ayer")
    return parser


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    configure_logging(settings.log_level)
    args = build_parser().parse_args(argv)
    if args.command == "create-admin":
        return asyncio.run(command_create_admin(settings, args.username))
    if args.command == "sync-entities":
        return asyncio.run(command_sync_entities(settings))
    if args.command == "run-worker":
        return asyncio.run(command_run_worker(settings))
    if args.command == "consolidate":
        return asyncio.run(command_consolidate(settings, args.date))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
