"""Consolidación diaria de energía y climatización (fase 2).

Ejecutada por el worker a las 00:30 ``Europe/Madrid`` y por CLI. Es
idempotente: reconsolidar un día produce los mismos valores (upsert) sin
duplicar filas. Los datos brutos permanecen inmutables en ``state_events``.

Contraste con helpers de HA (docs/energy.md): los ``utility_meter`` diarios
(`energia_*_diaria`) se guardan como métricas ``helper_*`` con su propia
fuente para comparación, nunca se mezclan con los deltas propios.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.climate import (
    Interval,
    ModePoint,
    climate_day_intervals,
    compressor_seconds,
    sum_seconds,
    union_seconds,
)
from app.analytics.energy import (
    CounterDelta,
    Reading,
    choose_production_provider,
    counter_delta,
    derived_energy,
)
from app.analytics.keys import AnalyticsKeys
from app.core.timeutil import local_day_bounds_utc
from app.models import CollectionRun, StateEvent
from app.repositories.analytics import (
    replace_climate_intervals,
    upsert_climate_daily,
    upsert_energy_daily,
)
from app.repositories.ingestion import WindowEvents, get_events_window

logger = logging.getLogger("pah.consolidate")

METHOD_VERSION = "pah-2.1"


class DayConsolidator:
    """Consolida un día civil local leyendo ``state_events``."""

    def __init__(
        self,
        db: AsyncSession,
        pks: dict[str, int],
        keys: AnalyticsKeys,
        tz: ZoneInfo,
        *,
        kiosk_enabled: bool = False,
    ) -> None:
        self.db = db
        self.pks = pks
        self.keys = keys
        self.tz = tz
        self.kiosk_enabled = kiosk_enabled

    # -- Lecturas ---------------------------------------------------------

    async def _window(self, entity_id: str, start: datetime, end: datetime) -> WindowEvents:
        return await get_events_window(self.db, self.pks[entity_id], start, end)

    @staticmethod
    def _readings(window: WindowEvents) -> tuple[Reading | None, list[Reading], Reading | None]:
        """Convierte eventos en lecturas numéricas de contador."""

        def to_reading(event: StateEvent | None) -> Reading | None:
            if event is None or event.value_numeric is None:
                return None
            return Reading(at=event.occurred_at, value=Decimal(event.value_numeric))

        before = to_reading(window.before)
        inside = [r for r in (to_reading(e) for e in window.inside) if r is not None]
        after = to_reading(window.after)
        return before, inside, after

    async def _counter(self, entity_id: str, start: datetime, end: datetime) -> CounterDelta:
        window = await self._window(entity_id, start, end)
        before, inside, after = self._readings(window)
        return counter_delta(before, inside, after, start=start, end=end)

    # -- Energía ----------------------------------------------------------

    async def _consolidate_energy(self, day: date, start: datetime, end: datetime) -> dict:
        production = await self._counter(self.keys.solar_total, start, end)
        grid_import = await self._counter(self.keys.grid_import_total, start, end)
        grid_export = await self._counter(self.keys.grid_export_total, start, end)

        # T08: una sola producción por período (preferencia local, sin sumar)
        production_source, production_delta = choose_production_provider(production, None)
        if self.kiosk_enabled and self.keys.kiosk_day_energy and production_delta is None:
            kiosk_delta = await self._counter(self.keys.kiosk_day_energy, start, end)
            production_source, production_delta = choose_production_provider(None, kiosk_delta)

        derived = derived_energy(production_delta, grid_import, grid_export)

        cov_p = production_delta.coverage if production_delta else 0.0
        cov_i = grid_import.coverage
        cov_x = grid_export.coverage
        cov_px = min(cov_p, cov_x)
        cov_pix = min(cov_p, cov_i, cov_x)

        metrics: list[tuple[str, Decimal | None, float | None]] = [
            ("production_kwh", derived.production, cov_p),
            ("import_kwh", derived.grid_import, cov_i),
            ("export_kwh", derived.grid_export, cov_x),
            ("self_consumed_kwh", derived.self_consumed, cov_px),
            ("home_kwh", derived.home_consumption, cov_pix),
            ("self_consumption_pct", derived.self_consumption_pct, cov_px),
            ("self_sufficiency_pct", derived.self_sufficiency_pct, cov_pix),
        ]
        for metric_key, value, coverage in metrics:
            quality = list(derived.quality)
            if value is None and coverage == 0.0:
                quality = ["missing"]
            await upsert_energy_daily(
                self.db,
                local_date=day,
                metric_key=metric_key,
                value=value,
                coverage=coverage,
                quality=quality,
                source_key=production_source if metric_key == "production_kwh" else "huawei_local",
                method_version=METHOD_VERSION,
            )

        # Contraste con helpers HA (diagnóstico, fuente separada)
        helper_values: dict[str, Decimal | None] = {}
        for helper_key, entity_id in self.keys.helper_daily.items():
            window = await self._window(entity_id, start, end)
            numeric = [e for e in window.inside if e.value_numeric is not None]
            value = Decimal(numeric[-1].value_numeric) if numeric else None
            helper_values[helper_key] = value
            if value is not None:
                await upsert_energy_daily(
                    self.db,
                    local_date=day,
                    metric_key=f"helper_{helper_key}_kwh",
                    value=value,
                    coverage=None,
                    quality=["derived"],
                    source_key="ha_helper",
                    method_version=METHOD_VERSION,
                )
        return {
            "energy_metrics": len(metrics),
            "helper_values": len([v for v in helper_values.values() if v is not None]),
        }

    # -- Climatización ------------------------------------------------------

    async def _consolidate_climate(self, day: date, start: datetime, end: datetime) -> dict:
        house_intervals: list[Interval] = []
        equipment_seconds: dict[str, int] = {}
        for equipment_key, equipment in self.keys.climate.items():
            mode_window = await self._window(equipment.mode, start, end)

            def to_point(event: StateEvent | None) -> ModePoint | None:
                return ModePoint(at=event.occurred_at, mode=event.state_raw) if event else None

            before = to_point(mode_window.before)
            inside_points = [
                ModePoint(at=e.occurred_at, mode=e.state_raw) for e in mode_window.inside
            ]
            after = to_point(mode_window.after)
            intervals, coverage, quality = climate_day_intervals(
                before, inside_points, after, start=start, end=end
            )
            await replace_climate_intervals(
                self.db,
                local_date=day,
                equipment_key=equipment_key,
                intervals=intervals,
                method_version=METHOD_VERSION,
            )

            energy_delta = await self._counter(equipment.counter, start, end)
            if coverage == 0.0 and not intervals:
                # Sin observaciones: desconocido, no falso apagado
                was_on = None
                on_seconds = None
                quality = ["missing"]
            else:
                was_on = bool(intervals)
                on_seconds = sum_seconds(intervals)

            await upsert_climate_daily(
                self.db,
                local_date=day,
                equipment_key=equipment_key,
                on_seconds=on_seconds,
                energy_kwh=energy_delta.delta,
                was_on=was_on,
                # T10: compresor sin validar -> NULL siempre en fase 2
                compressor_seconds=compressor_seconds(
                    frequency_hz=None, power_w=None, current_a=None
                ),
                coverage=coverage if was_on is not None else None,
                quality=quality,
                method_version=METHOD_VERSION,
            )
            house_intervals.extend(intervals)
            if on_seconds is not None:
                equipment_seconds[equipment_key] = on_seconds

        return {
            "climate_equipments": len(self.keys.climate),
            "equipment_hours_sum": sum(equipment_seconds.values()),
            "house_any_on_seconds": union_seconds(house_intervals),
        }

    # -- Orquestación -------------------------------------------------------

    async def consolidate_day(self, day: date) -> dict:
        """Consolida un día y registra la ejecución. Idempotente."""
        start, end = local_day_bounds_utc(day, self.tz)
        run = CollectionRun(
            job_key="consolidate_day",
            counts={"date": day.isoformat()},
            status="running",
        )
        self.db.add(run)
        await self.db.flush()

        energy_report = await self._consolidate_energy(day, start, end)
        climate_report = await self._consolidate_climate(day, start, end)

        counts = {"date": day.isoformat(), **energy_report, **climate_report}
        run.status = "success"
        run.counts = counts
        await self.db.commit()
        logger.info(
            "Día %s consolidado: %s",
            day.isoformat(),
            counts,
            extra={"job_key": "consolidate_day", "status": "ok"},
        )
        return counts


def yesterday_local(now_utc: datetime, tz: ZoneInfo) -> date:
    """El día civil local anterior (para el job de las 00:30)."""
    return now_utc.astimezone(tz).date() - timedelta(days=1)
