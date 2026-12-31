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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pah", description="Herramientas de PAH")
    subparsers = parser.add_subparsers(dest="command", required=True)

    admin = subparsers.add_parser("create-admin", help="Crea el usuario único")
    admin.add_argument("--username", required=True)

    subparsers.add_parser("sync-entities", help="Sincroniza el mapa declarativo con la BD")
    subparsers.add_parser("run-worker", help="Arranca el worker de adquisición")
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
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
