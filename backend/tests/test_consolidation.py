"""Consolidación diaria contra BD desechable: idempotencia y resultados.

Verifica la cadena completa: state_events -> cálculos puros ->
energy_daily / climate_daily / climate_intervals, incluyendo el contraste
con helpers de HA, días parciales (T07 en persistencia) y días DST.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from app.analytics.consolidate import DayConsolidator
from app.analytics.keys import load_analytics_keys
from app.core.timeutil import day_length_seconds, local_day_bounds_utc
from app.models import ClimateDaily, ClimateInterval, EnergyDaily
from tests.conftest import MAP_PATH
from tests.seed_day import CHARO_COUNTER, DAY, seed_event

TZ = ZoneInfo("Europe/Madrid")
CONSOLIDATED_DAY = date(2026, 12, 15)


async def _energy_row(db, metric_key: str, day: date = CONSOLIDATED_DAY) -> EnergyDaily:
    stmt = select(EnergyDaily).where(
        EnergyDaily.local_date == day, EnergyDaily.metric_key == metric_key
    )
    return (await db.execute(stmt)).scalar_one()


def _assert_close(value: Decimal | None, expected: float, tolerance: float = 0.01) -> None:
    assert value is not None
    assert abs(float(value) - expected) <= tolerance


async def _make_consolidator(catalog, db_session) -> DayConsolidator:
    keys = load_analytics_keys(str(MAP_PATH))
    return DayConsolidator(db_session, catalog.pks, keys, TZ)


async def test_consolidation_energy_metrics(catalog, db_session):
    """T06 de extremo a extremo: deltas, ratios, cobertura y helpers."""
    from tests.seed_day import seed_full_day

    await seed_full_day(db_session, catalog.pks)
    consolidator = await _make_consolidator(catalog, db_session)
    counts = await consolidator.consolidate_day(CONSOLIDATED_DAY)

    production = await _energy_row(db_session, "production_kwh")
    assert float(production.value_kwh) == 12.8
    assert float(production.coverage) == 1.0
    assert production.source_key == "huawei_local"
    assert production.quality == ["derived"]

    _assert_close((await _energy_row(db_session, "import_kwh")).value_kwh, 5.2)
    _assert_close((await _energy_row(db_session, "export_kwh")).value_kwh, 3.2)
    _assert_close((await _energy_row(db_session, "home_kwh")).value_kwh, 14.8)
    _assert_close((await _energy_row(db_session, "self_consumed_kwh")).value_kwh, 9.6)
    _assert_close((await _energy_row(db_session, "self_consumption_pct")).value_kwh, 75.0)
    _assert_close((await _energy_row(db_session, "self_sufficiency_pct")).value_kwh, 64.86)

    # Contraste con helpers HA: fuente separada, sin mezclar
    helper = await _energy_row(db_session, "helper_import_kwh")
    _assert_close(helper.value_kwh, 5.19)
    assert helper.source_key == "ha_helper"
    assert counts["energy_metrics"] == 7


async def test_consolidation_climate(catalog, db_session):
    """T09 de extremo a extremo: equipos, horas y unión de la casa."""
    from tests.seed_day import seed_full_day

    await seed_full_day(db_session, catalog.pks)
    consolidator = await _make_consolidator(catalog, db_session)
    counts = await consolidator.consolidate_day(CONSOLIDATED_DAY)

    juanlu = (
        await db_session.execute(
            select(ClimateDaily).where(
                ClimateDaily.local_date == CONSOLIDATED_DAY,
                ClimateDaily.equipment_key == "juanlu",
            )
        )
    ).scalar_one()
    assert juanlu.on_seconds == 7200
    assert juanlu.was_on is True
    _assert_close(juanlu.energy_kwh, 1.0)
    # T10: compresor sin validación física -> NULL
    assert juanlu.compressor_seconds is None

    charo = (
        await db_session.execute(
            select(ClimateDaily).where(
                ClimateDaily.local_date == CONSOLIDATED_DAY,
                ClimateDaily.equipment_key == "charo",
            )
        )
    ).scalar_one()
    assert charo.on_seconds == 7200
    _assert_close(charo.energy_kwh, 0.05)

    # Equipos sin datos: desconocido (NULL), no falso apagado
    comedor = (
        await db_session.execute(
            select(ClimateDaily).where(
                ClimateDaily.local_date == CONSOLIDATED_DAY,
                ClimateDaily.equipment_key == "comedor",
            )
        )
    ).scalar_one()
    assert comedor.was_on is None
    assert comedor.on_seconds is None
    assert comedor.quality == ["missing"]

    # Tiempo de la casa: unión de intervalos (3 h), no suma (4 h)
    assert counts["house_any_on_seconds"] == 3 * 3600
    assert counts["equipment_hours_sum"] == 4 * 3600
    intervals = list(
        (
            await db_session.execute(
                select(ClimateInterval).where(ClimateInterval.local_date == CONSOLIDATED_DAY)
            )
        ).scalars()
    )
    assert len(intervals) == 2


async def test_consolidation_is_idempotent(catalog, db_session):
    """Reconsolidar no duplica filas ni cambia valores."""
    from tests.seed_day import seed_full_day

    await seed_full_day(db_session, catalog.pks)
    consolidator = await _make_consolidator(catalog, db_session)

    await consolidator.consolidate_day(CONSOLIDATED_DAY)
    energy_count = (
        await db_session.execute(select(func.count()).select_from(EnergyDaily))
    ).scalar_one()
    interval_count = (
        await db_session.execute(select(func.count()).select_from(ClimateInterval))
    ).scalar_one()
    first_home = (await _energy_row(db_session, "home_kwh")).value_kwh

    await consolidator.consolidate_day(CONSOLIDATED_DAY)
    assert (
        await db_session.execute(select(func.count()).select_from(EnergyDaily))
    ).scalar_one() == energy_count
    assert (
        await db_session.execute(select(func.count()).select_from(ClimateInterval))
    ).scalar_one() == interval_count
    assert (await _energy_row(db_session, "home_kwh")).value_kwh == first_home


async def test_consolidation_partial_day(catalog, db_session):
    """Día con hueco final: cobertura parcial y ausencias NULL, no cero."""
    day = date(2026, 12, 16)
    start, _end = local_day_bounds_utc(day, TZ)

    # Producción observada solo las 5 primeras horas; red sin datos
    await seed_event(
        db_session,
        catalog.pks["sensor.cuartillo_inversor_rendimiento_total"],
        start - timedelta(hours=1),
        "2000",
        "2000",
    )
    await seed_event(
        db_session,
        catalog.pks["sensor.cuartillo_inversor_rendimiento_total"],
        start + timedelta(hours=5),
        "2010",
        "2010",
    )
    consolidator = await _make_consolidator(catalog, db_session)
    await consolidator.consolidate_day(day)

    production = await _energy_row(db_session, "production_kwh", day)
    _assert_close(production.value_kwh, 10.0)
    # Cobertura almacenada a 4 decimales: 5/24 ≈ 0.2083
    assert abs(float(production.coverage) - 5 / 24) < 0.0001
    assert "partial" in production.quality

    # Sin lecturas de red: NULL con calidad missing, no cero artificial
    import_row = await _energy_row(db_session, "import_kwh", day)
    assert import_row.value_kwh is None
    assert import_row.quality == ["missing"]

    # home y autoconsumo requieren las tres fuentes; con red ausente por
    # completo, la calidad es missing (docs/energy.md: "missing/partial")
    home = await _energy_row(db_session, "home_kwh", day)
    assert home.value_kwh is None
    assert home.quality == ["missing"]


async def test_consolidation_dst_25h_day(catalog, db_session):
    """La ventana de un día DST de 25 h se maneja con la duración real."""
    day = date(2026, 10, 25)
    assert day_length_seconds(day, TZ) == 25 * 3600
    start, end = local_day_bounds_utc(day, TZ)

    await seed_event(
        db_session,
        catalog.pks["sensor.cuartillo_inversor_rendimiento_total"],
        start - timedelta(hours=1),
        "1000",
        "1000",
    )
    await seed_event(
        db_session,
        catalog.pks["sensor.cuartillo_inversor_rendimiento_total"],
        end + timedelta(hours=1),
        "1012.8",
        "1012.8",
    )
    consolidator = await _make_consolidator(catalog, db_session)
    await consolidator.consolidate_day(day)

    production = await _energy_row(db_session, "production_kwh", day)
    _assert_close(production.value_kwh, 12.8)
    # Cobertura completa sobre las 25 h reales del día local
    assert float(production.coverage) == 1.0


def test_keys_come_from_real_map():
    """Las claves del consolidador provienen del mapa real, no inventadas."""
    keys = load_analytics_keys(str(MAP_PATH))
    assert keys.solar_total == "sensor.cuartillo_inversor_rendimiento_total"
    assert keys.climate["charo"].counter == CHARO_COUNTER
    assert set(keys.helper_daily) == {"import", "export", "production"}
    assert datetime(2026, 12, 15) == DAY
