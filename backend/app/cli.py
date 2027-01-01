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
    from app.ingestion.entity_map import load_entity_map, load_raw_map
    from app.repositories.catalog import (
        HOME_ASSISTANT_KEY,
        ensure_data_source,
        ensure_entities,
        entity_pks_by_id,
    )
    from app.repositories.mobility import ensure_known_zones

    specs = load_entity_map(settings.ha_entity_map, kiosk_enabled=settings.ha_kiosk_enabled)
    raw = load_raw_map(settings.ha_entity_map)
    zones = [
        (zone["id"], zone["radius_m"])
        for zone in raw.get("personal", {}).get("zones", {}).values()
        if zone.get("id") and zone.get("radius_m")
    ]
    engine = build_db_engine(settings)
    factory = build_session_factory(engine)
    async with factory() as db:
        source = await ensure_data_source(db, key=HOME_ASSISTANT_KEY, kind="home_assistant")
        counts = await ensure_entities(db, source.id, specs)
        zone_counts = await ensure_known_zones(db, zones)
        await db.commit()
        pks = await entity_pks_by_id(db, source.id)
    await engine.dispose()
    print(
        f"Catálogo sincronizado: {counts['entities_total']} entidades declaradas, "
        f"{counts['entities_created']} creadas, {len(pks)} en catálogo, "
        f"{zone_counts['known_zones_created']} zonas nuevas. "
        f"Habilitadas para ingesta: {sum(1 for s in specs if s.enabled)}."
    )
    return 0


async def command_detect_stops(settings: Settings, day_iso: str | None) -> int:
    """Detecta paradas y crea visitas de un día (por defecto ayer)."""
    from datetime import UTC as _UTC
    from zoneinfo import ZoneInfo

    from app.analytics.consolidate import yesterday_local
    from app.analytics.stops import detect_stops_for_day
    from app.core.db import build_db_engine, build_session_factory
    from app.core.timeutil import local_day_bounds_utc

    tz = ZoneInfo(settings.app_timezone)
    if day_iso:
        from datetime import date as date_type

        try:
            day = date_type.fromisoformat(day_iso)
        except ValueError:
            print(f"Fecha inválida: {day_iso!r} (se espera YYYY-MM-DD)", file=sys.stderr)
            return 2
    else:
        from datetime import datetime as dt

        day = yesterday_local(dt.now(_UTC), tz)
    start, end = local_day_bounds_utc(day, tz)
    engine = build_db_engine(settings)
    factory = build_session_factory(engine)
    async with factory() as db:
        counts = await detect_stops_for_day(
            db,
            day,
            tz,
            start_utc=start,
            end_utc=end,
            osm_lookup_enabled=settings.osm_lookup_enabled,
            overpass_url=settings.osm_overpass_url,
        )
    await engine.dispose()
    print(f"Paradas de {day.isoformat()}: {counts}")
    return 0


async def command_purge_location(settings: Settings) -> int:
    """T24: purga coordenadas crudas vencidas (TTL configurable)."""
    from app.analytics.stops import purge_expired_location_data
    from app.core.db import build_db_engine, build_session_factory

    engine = build_db_engine(settings)
    factory = build_session_factory(engine)
    async with factory() as db:
        counts = await purge_expired_location_data(
            db, retention_days=settings.location_retention_days
        )
    await engine.dispose()
    print(f"Purga de ubicaciones: {counts}")
    return 0


async def command_sync_weather(settings: Settings) -> int:
    """Fase 4: reanálisis Open-Meteo (+ AEMET si hay clave y estación)."""
    from datetime import UTC, datetime

    from app.analytics.weather import sync_weather
    from app.core.db import build_db_engine, build_session_factory

    engine = build_db_engine(settings)
    factory = build_session_factory(engine)
    async with factory() as db:
        counts = await sync_weather(db, settings, today=datetime.now(UTC).date())
    await engine.dispose()
    print(f"Meteorología sincronizada: {counts}")
    return 0


async def command_generate_report(settings: Settings, report_type: str, day_iso: str | None) -> int:
    """Fase 6: genera (sin enviar) un informe diario o semanal."""
    from datetime import UTC, datetime
    from datetime import date as date_type

    from app.core.db import build_db_engine, build_session_factory
    from app.reports.service import daily_period, generate_report, weekly_period

    day = (
        date_type.fromisoformat(day_iso)
        if day_iso
        else datetime.now(UTC).date() - __import__("datetime").timedelta(days=1)
    )
    if report_type == "daily":
        start, end_exclusive = daily_period(day)
    elif report_type == "weekly":
        start, end_exclusive = weekly_period(day)
    else:
        print(f"Tipo no soportado: {report_type!r} (daily|weekly)", file=sys.stderr)
        return 2
    engine = build_db_engine(settings)
    factory = build_session_factory(engine)
    async with factory() as db:
        report = await generate_report(
            db,
            settings,
            report_type=report_type,
            period_start=start,
            period_end_exclusive=end_exclusive,
        )
        await db.commit()
        print(
            f"Informe {report_type} de {start.isoformat()} generado: "
            f"revisión {report.revision}, estado {report.status} (sin envío)."
        )
    await engine.dispose()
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
    stops = subparsers.add_parser("detect-stops", help="Detecta paradas y crea visitas (fase 3b)")
    stops.add_argument("--date", default=None, help="YYYY-MM-DD; por defecto ayer")
    subparsers.add_parser("purge-location", help="Purga GPS vencido (TTL 7 días, T24)")
    subparsers.add_parser("sync-weather", help="Meteorología diaria (fase 4)")
    report_cmd = subparsers.add_parser(
        "generate-report", help="Genera un informe sin enviar (fase 6)"
    )
    report_cmd.add_argument("--type", default="daily", choices=["daily", "weekly"])
    report_cmd.add_argument("--date", default=None, help="YYYY-MM-DD; por defecto ayer")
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
    if args.command == "detect-stops":
        return asyncio.run(command_detect_stops(settings, args.date))
    if args.command == "purge-location":
        return asyncio.run(command_purge_location(settings))
    if args.command == "sync-weather":
        return asyncio.run(command_sync_weather(settings))
    if args.command == "generate-report":
        return asyncio.run(command_generate_report(settings, args.type, args.date))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
