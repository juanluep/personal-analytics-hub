"""Worker de adquisición (fase 1).

Una sola instancia protegida por advisory lock de PostgreSQL. Jobs:
- Sondeo REST cada ``HA_POLL_SECONDS`` (configurable).
- Backfill de histórico al arrancar y cada 6 horas, reanudado por cursor.
- Listener WebSocket ``state_changed`` con reconexión y backoff exponencial.

El worker nunca acciona dispositivos ni escribe en HA (solo lectura).
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.analytics.consolidate import DayConsolidator, yesterday_local
from app.analytics.keys import AnalyticsKeys, load_analytics_keys
from app.connectors.home_assistant.client_rest import HaRestClient
from app.connectors.home_assistant.client_ws import HaWebSocketClient
from app.core.config import Settings
from app.ingestion.backfill import run_backfill
from app.ingestion.entity_map import EntitySpec, load_entity_map
from app.ingestion.listener import make_event_handler
from app.ingestion.poller import poll_once
from app.repositories.catalog import (
    HOME_ASSISTANT_KEY,
    ensure_data_source,
    ensure_entities,
    entity_pks_by_id,
    release_worker_lock,
    try_acquire_worker_lock,
)

logger = logging.getLogger("pah.worker")

WORKER_LOCK_KEY = 42123  # clave fija del advisory lock de PAH
BACKFILL_INTERVAL_HOURS = 6
CONSOLIDATION_CRON = {"hour": 0, "minute": 30}  # Europe/Madrid (docs/architecture.md)
STOPS_CRON = {"hour": 3, "minute": 30}  # tras la consolidación del día
PURGE_CRON = {"hour": 4, "minute": 30}  # TTL de coordenadas (T24)
WEATHER_CRON = {"hour": 5, "minute": 30}  # reconsulta antes del informe 06:00
DAILY_REPORT_CRON = {"hour": 6, "minute": 0}  # generación (sin envío) del día anterior


def ws_url_from(base_url: str) -> str:
    """Deriva la URL de WebSocket de la URL REST de HA."""
    url = base_url.rstrip("/")
    if url.startswith("https://"):
        return url.replace("https://", "wss://", 1) + "/api/websocket"
    if url.startswith("http://"):
        return url.replace("http://", "ws://", 1) + "/api/websocket"
    raise ValueError("HA_URL debe empezar por http:// o https://")


class IngestionContext:
    """Estado compartido por los jobs: catálogo, specs y cliente REST."""

    def __init__(self, settings: Settings, factory: async_sessionmaker[AsyncSession]) -> None:
        self.settings = settings
        self.factory = factory
        self.specs: list[EntitySpec] = load_entity_map(
            settings.ha_entity_map, kiosk_enabled=settings.ha_kiosk_enabled
        )
        self.specs_by_entity = {spec.entity_id: spec for spec in self.specs if spec.enabled}
        self.source_id: int | None = None
        self.entity_pks: dict[str, int] = {}
        self.tz = ZoneInfo(settings.app_timezone)
        self.analytics_keys: AnalyticsKeys = load_analytics_keys(settings.ha_entity_map)
        # Sin HA_URL el worker arranca en modo pasivo (desarrollo): catálogo
        # sincronizado, pero sin jobs de adquisición ni llamadas externas.
        self.rest: HaRestClient | None = (
            HaRestClient(
                settings.ha_url,
                settings.ha_token,
                verify_tls=settings.ha_verify_tls,
                timeout=settings.ha_timeout_seconds,
            )
            if settings.ha_url
            else None
        )

    async def sync_catalog(self) -> None:
        """Sincroniza data_sources/entities/zonas con el mapa declarativo."""
        async with self.factory() as db:
            source = await ensure_data_source(db, key=HOME_ASSISTANT_KEY, kind="home_assistant")
            counts = await ensure_entities(db, source.id, self.specs)
            self.source_id = source.id
            self.entity_pks = await entity_pks_by_id(db, source.id)
            # Zonas conocidas (fase 3b): sin coordenadas, solo clave y radio
            from app.ingestion.entity_map import load_raw_map
            from app.repositories.mobility import ensure_known_zones

            raw = load_raw_map(self.settings.ha_entity_map)
            zones = [
                (zone["id"], zone["radius_m"])
                for zone in raw.get("personal", {}).get("zones", {}).values()
                if zone.get("id") and zone.get("radius_m")
            ]
            await ensure_known_zones(db, zones)
            await db.commit()
        logger.info(
            "Catálogo sincronizado: %s", counts, extra={"job_key": "sync_catalog", "status": "ok"}
        )

    async def poll_job(self) -> None:
        if self.rest is None:
            return
        assert self.source_id is not None
        async with self.factory() as db:
            try:
                counts = await poll_once(
                    self.rest, db, self.source_id, self.specs_by_entity, self.entity_pks
                )
                logger.info(
                    "Sondeo completado",
                    extra={"job_key": "ha_poll", "status": "ok", **counts},
                )
            except Exception as exc:
                logger.warning(
                    "Sondeo fallido: %s",
                    type(exc).__name__,
                    extra={"job_key": "ha_poll", "status": "error"},
                )
                if self._looks_like_stale_catalog(exc):
                    # El catálogo cambió (p. ej. BD recreada): re-sincronizar
                    # en lugar de fallar en bucle con claves huérfanas
                    # (lección del incidente del 31/12/2026).
                    await self.sync_catalog()

    @staticmethod
    def _looks_like_stale_catalog(exc: Exception) -> bool:
        """Detecta violaciones de FK del catálogo en el mensaje de error."""
        message = str(exc).lower()
        return "foreign key" in message or "not present in table" in message

    async def backfill_job(self) -> None:
        if self.rest is None:
            return
        assert self.source_id is not None
        end_utc = datetime.now(UTC)
        start_utc = end_utc - timedelta(days=self.settings.ha_backfill_days)
        async with self.factory() as db:
            try:
                result = await run_backfill(
                    self.rest,
                    db,
                    self.source_id,
                    self.specs,
                    start_utc=start_utc,
                    end_utc=end_utc,
                    chunk_hours=self.settings.ha_history_chunk_hours,
                    entity_pks=self.entity_pks,
                )
                logger.info(
                    "Backfill completado: inserted=%d duplicated=%d chunks=%d",
                    result.inserted,
                    result.duplicated,
                    result.chunks,
                    extra={"job_key": "ha_backfill", "status": result.status},
                )
            except Exception as exc:
                logger.warning(
                    "Backfill fallido: %s",
                    type(exc).__name__,
                    extra={"job_key": "ha_backfill", "status": "error"},
                )

    async def consolidation_job(self) -> None:
        """Consolida el día local anterior a las 00:30 (Europe/Madrid)."""
        day = yesterday_local(datetime.now(UTC), self.tz)
        async with self.factory() as db:
            try:
                consolidator = DayConsolidator(
                    db,
                    self.entity_pks,
                    self.analytics_keys,
                    self.tz,
                    kiosk_enabled=self.settings.ha_kiosk_enabled,
                )
                counts = await consolidator.consolidate_day(day)
                logger.info(
                    "Consolidación de %s completada",
                    day.isoformat(),
                    extra={"job_key": "consolidate_day", "status": "ok", **counts},
                )
            except Exception as exc:
                await db.rollback()
                logger.warning(
                    "Consolidación de %s fallida: %s",
                    day.isoformat(),
                    type(exc).__name__,
                    extra={"job_key": "consolidate_day", "status": "error"},
                )

    async def stops_job(self) -> None:
        """Detecta paradas y crea visitas del día anterior (~03:30 local)."""
        from app.analytics.stops import detect_stops_for_day
        from app.core.timeutil import local_day_bounds_utc

        day = yesterday_local(datetime.now(UTC), self.tz)
        start, end = local_day_bounds_utc(day, self.tz)
        async with self.factory() as db:
            try:
                counts = await detect_stops_for_day(
                    db,
                    day,
                    self.tz,
                    start_utc=start,
                    end_utc=end,
                    osm_lookup_enabled=self.settings.osm_lookup_enabled,
                    overpass_url=self.settings.osm_overpass_url,
                )
                logger.info(
                    "Paradas de %s detectadas",
                    day.isoformat(),
                    extra={"job_key": "detect_stops", "status": "ok", **counts},
                )
            except Exception as exc:
                await db.rollback()
                logger.warning(
                    "Detección de paradas de %s fallida: %s",
                    day.isoformat(),
                    type(exc).__name__,
                    extra={"job_key": "detect_stops", "status": "error"},
                )

    async def purge_job(self) -> None:
        """T24: purga diaria de GPS vencido (~04:30 local)."""
        from app.analytics.stops import purge_expired_location_data

        async with self.factory() as db:
            try:
                counts = await purge_expired_location_data(
                    db, retention_days=self.settings.location_retention_days
                )
                logger.info(
                    "Purga de ubicaciones completada",
                    extra={"job_key": "purge_location", "status": "ok", **counts},
                )
            except Exception as exc:
                await db.rollback()
                logger.warning(
                    "Purga de ubicaciones fallida: %s",
                    type(exc).__name__,
                    extra={"job_key": "purge_location", "status": "error"},
                )

    async def weather_job(self) -> None:
        """Meteorología diaria: reanálisis + observación si está configurada."""
        from app.analytics.weather import sync_weather

        async with self.factory() as db:
            try:
                counts = await sync_weather(db, self.settings)
                logger.info(
                    "Meteorología sincronizada",
                    extra={"job_key": "weather_sync", "status": "ok", **counts},
                )
            except Exception as exc:
                await db.rollback()
                logger.warning(
                    "Sincronización meteorológica fallida: %s",
                    type(exc).__name__,
                    extra={"job_key": "weather_sync", "status": "error"},
                )

    async def daily_report_job(self) -> None:
        """Informe diario del día anterior: SOLO generación, sin envío."""
        from app.reports.service import daily_period, generate_report

        day = yesterday_local(datetime.now(UTC), self.tz)
        async with self.factory() as db:
            try:
                start, end_exclusive = daily_period(day)
                report = await generate_report(
                    db,
                    self.settings,
                    report_type="daily",
                    period_start=start,
                    period_end_exclusive=end_exclusive,
                )
                logger.info(
                    "Informe diario %s generado (revisión %d, sin envío)",
                    day.isoformat(),
                    report.revision,
                    extra={"job_key": "report_daily", "status": "ok"},
                )
            except Exception as exc:
                await db.rollback()
                logger.warning(
                    "Informe diario de %s fallido: %s",
                    day.isoformat(),
                    type(exc).__name__,
                    extra={"job_key": "report_daily", "status": "error"},
                )

    async def weekly_report_job(self) -> None:
        """Informe semanal (semana ISO anterior): SOLO generación, sin envío."""
        from app.reports.service import generate_report, weekly_period

        monday = datetime.now(UTC).astimezone(self.tz).date()
        start, end_exclusive = weekly_period(monday - timedelta(days=7))
        async with self.factory() as db:
            try:
                report = await generate_report(
                    db,
                    self.settings,
                    report_type="weekly",
                    period_start=start,
                    period_end_exclusive=end_exclusive,
                )
                logger.info(
                    "Informe semanal %s generado (revisión %d, sin envío)",
                    start.isoformat(),
                    report.revision,
                    extra={"job_key": "report_weekly", "status": "ok"},
                )
            except Exception as exc:
                await db.rollback()
                logger.warning(
                    "Informe semanal de %s fallido: %s",
                    start.isoformat(),
                    type(exc).__name__,
                    extra={"job_key": "report_weekly", "status": "error"},
                )


async def run_worker(settings: Settings) -> None:
    """Arranca el worker único (o termina si otra instancia tiene el lock)."""
    from app.core.db import build_db_engine, build_session_factory

    engine = build_db_engine(settings)
    factory = build_session_factory(engine)

    async with factory() as db:
        locked = await try_acquire_worker_lock(db, WORKER_LOCK_KEY)
    if not locked:
        logger.error("Otra instancia del worker está activa; saliendo.")
        return

    context = IngestionContext(settings, factory)
    await context.sync_catalog()

    scheduler = AsyncIOScheduler(timezone=settings.app_timezone)
    scheduler.add_job(
        context.poll_job,
        "interval",
        seconds=max(10, settings.ha_poll_seconds),
        id="ha_poll",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        context.backfill_job,
        "interval",
        hours=BACKFILL_INTERVAL_HOURS,
        id="ha_backfill",
        max_instances=1,
        coalesce=True,
        next_run_time=datetime.now(UTC),
    )
    scheduler.add_job(
        context.consolidation_job,
        "cron",
        **CONSOLIDATION_CRON,
        timezone=settings.app_timezone,
        id="consolidate_day",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        context.stops_job,
        "cron",
        **STOPS_CRON,
        timezone=settings.app_timezone,
        id="detect_stops",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        context.purge_job,
        "cron",
        **PURGE_CRON,
        timezone=settings.app_timezone,
        id="purge_location",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        context.weather_job,
        "cron",
        **WEATHER_CRON,
        timezone=settings.app_timezone,
        id="weather_sync",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        context.daily_report_job,
        "cron",
        **DAILY_REPORT_CRON,
        timezone=settings.app_timezone,
        id="report_daily",
        max_instances=1,
        coalesce=True,
    )
    scheduler.add_job(
        context.weekly_report_job,
        "cron",
        day_of_week="mon",
        hour=6,
        minute=0,
        timezone=settings.app_timezone,
        id="report_weekly",
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    logger.info(
        "Worker iniciado: poll=%ds backfill=%dh", settings.ha_poll_seconds, BACKFILL_INTERVAL_HOURS
    )

    stop = asyncio.Event()
    listener: HaWebSocketClient | None = None
    listener_task: asyncio.Task | None = None
    if not settings.ha_url or not settings.ha_token:
        logger.warning("HA_URL/HA_TOKEN sin configurar: worker en modo pasivo (sin adquisición).")
    if settings.ha_url and settings.ha_token:
        async with factory() as db:
            handler = make_event_handler(
                db, context.source_id or 0, context.specs_by_entity, context.entity_pks
            )
        listener = HaWebSocketClient(
            ws_url_from(settings.ha_url),
            settings.ha_token,
            handler,
            connect_timeout=settings.ha_timeout_seconds,
        )
        listener_task = asyncio.create_task(listener.listen_forever(stop))

    try:
        await asyncio.Event().wait()  # hasta que llegue una señal de fin
    except asyncio.CancelledError:
        pass
    finally:
        stop.set()
        scheduler.shutdown(wait=False)
        if listener_task is not None:
            listener_task.cancel()
        await context.rest.aclose()
        async with factory() as db:
            await release_worker_lock(db, WORKER_LOCK_KEY)
        await engine.dispose()
        logger.info("Worker detenido")
