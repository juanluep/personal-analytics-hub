"""Persistencia de resultados diarios (fase 2) con upsert idempotente."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.climate import Interval
from app.models import ClimateDaily, ClimateInterval, EnergyDaily


async def upsert_energy_daily(
    db: AsyncSession,
    *,
    local_date: date,
    metric_key: str,
    value: Decimal | None,
    coverage: float | None,
    quality: list[str],
    source_key: str,
    method_version: str,
) -> None:
    """Upsert de una métrica diaria; ``value`` NULL significa ausencia."""
    stmt = (
        pg_insert(EnergyDaily)
        .values(
            local_date=local_date,
            metric_key=metric_key,
            value_kwh=value,
            coverage=_coverage_value(coverage),
            quality=quality,
            source_key=source_key,
            method_version=method_version,
            computed_at=datetime.now(UTC),
        )
        .on_conflict_do_update(
            index_elements=["local_date", "metric_key"],
            set_={
                "value_kwh": value,
                "coverage": _coverage_value(coverage),
                "quality": quality,
                "source_key": source_key,
                "method_version": method_version,
                "computed_at": datetime.now(UTC),
            },
        )
    )
    await db.execute(stmt)


def _coverage_value(coverage: float | None) -> Decimal | None:
    if coverage is None:
        return None
    return Decimal(f"{max(0.0, min(coverage, 1.0)):.4f}")


async def upsert_climate_daily(
    db: AsyncSession,
    *,
    local_date: date,
    equipment_key: str,
    on_seconds: int | None,
    energy_kwh: Decimal | None,
    was_on: bool | None,
    compressor_seconds: int | None,
    coverage: float | None,
    quality: list[str],
    method_version: str,
) -> None:
    stmt = (
        pg_insert(ClimateDaily)
        .values(
            local_date=local_date,
            equipment_key=equipment_key,
            on_seconds=on_seconds,
            energy_kwh=energy_kwh,
            was_on=was_on,
            compressor_seconds=compressor_seconds,
            coverage=_coverage_value(coverage),
            quality=quality,
            method_version=method_version,
            computed_at=datetime.now(UTC),
        )
        .on_conflict_do_update(
            index_elements=["local_date", "equipment_key"],
            set_={
                "on_seconds": on_seconds,
                "energy_kwh": energy_kwh,
                "was_on": was_on,
                "compressor_seconds": compressor_seconds,
                "coverage": _coverage_value(coverage),
                "quality": quality,
                "method_version": method_version,
                "computed_at": datetime.now(UTC),
            },
        )
    )
    await db.execute(stmt)


async def replace_climate_intervals(
    db: AsyncSession,
    *,
    local_date: date,
    equipment_key: str,
    intervals: list[Interval],
    method_version: str,
) -> None:
    """Reconstruye los intervalos de (equipo, día): borrado + inserción."""
    await db.execute(
        delete(ClimateInterval).where(
            ClimateInterval.local_date == local_date,
            ClimateInterval.equipment_key == equipment_key,
        )
    )
    for interval in intervals:
        db.add(
            ClimateInterval(
                equipment_key=equipment_key,
                local_date=local_date,
                start_at=interval.start,
                end_at=interval.end,
                mode=interval.mode,
                validity="observed",
                method_version=method_version,
            )
        )


async def get_energy_daily_range(db: AsyncSession, start: date, end: date) -> list[EnergyDaily]:
    stmt = (
        select(EnergyDaily)
        .where(EnergyDaily.local_date >= start, EnergyDaily.local_date <= end)
        .order_by(EnergyDaily.local_date.asc(), EnergyDaily.metric_key.asc())
    )
    return list((await db.execute(stmt)).scalars())


async def get_climate_daily_range(db: AsyncSession, start: date, end: date) -> list[ClimateDaily]:
    stmt = (
        select(ClimateDaily)
        .where(ClimateDaily.local_date >= start, ClimateDaily.local_date <= end)
        .order_by(ClimateDaily.local_date.asc(), ClimateDaily.equipment_key.asc())
    )
    return list((await db.execute(stmt)).scalars())


async def get_climate_intervals_range(
    db: AsyncSession, start: date, end: date
) -> list[ClimateInterval]:
    stmt = (
        select(ClimateInterval)
        .where(ClimateInterval.local_date >= start, ClimateInterval.local_date <= end)
        .order_by(ClimateInterval.equipment_key.asc(), ClimateInterval.start_at.asc())
    )
    return list((await db.execute(stmt)).scalars())
