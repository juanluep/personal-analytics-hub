"""Pruebas puras de energía (docs/energy.md): T05, T06, T07, T08."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.analytics.energy import (
    CounterDelta,
    Reading,
    choose_production_provider,
    counter_delta,
    derived_energy,
    power_breakdown,
)

D = Decimal
START = datetime(2026, 12, 14, 23, 0, tzinfo=UTC)  # inicio local 15/12 Madrid
END = datetime(2026, 12, 15, 23, 0, tzinfo=UTC)


def reading(at: datetime, value: str) -> Reading:
    return Reading(at=at, value=D(value))


def full_window(before_value: str, after_value: str) -> tuple:
    return (
        reading(START - timedelta(hours=1), before_value),
        [],
        reading(END + timedelta(hours=2), after_value),
    )


def test_t05_power_breakdown_night():
    """T05: S=0 W, R=-1421 W -> importación 1421, exportación 0, hogar 1421."""
    breakdown = power_breakdown(D("0"), D("-1421"))
    assert breakdown.import_w == D("1421")
    assert breakdown.export_w == D("0")
    assert breakdown.home_w == D("1421")


def test_t05_power_breakdown_sunny_day():
    """S=1755 W, R=1543 W (exportación) -> hogar 212 W."""
    breakdown = power_breakdown(D("1755"), D("1543"))
    assert breakdown.import_w == D("0")
    assert breakdown.export_w == D("1543")
    assert breakdown.home_w == D("212")


def test_t06_daily_metrics_case():
    """T06: P=12.8, I=5.2, X=3.2 -> C=14.8, A=9.6, 75%, 64.86%."""
    p = counter_delta(*full_window("1000", "1012.8"), start=START, end=END)
    i = counter_delta(*full_window("500", "505.2"), start=START, end=END)
    x = counter_delta(*full_window("200", "203.2"), start=START, end=END)
    assert p.delta == D("12.8") and p.coverage == 1.0
    assert i.delta == D("5.2")
    assert x.delta == D("3.2")

    derived = derived_energy(p, i, x)
    assert derived.home_consumption == D("14.8")
    assert derived.self_consumed == D("9.6")
    assert round(float(derived.self_consumption_pct), 2) == 75.0
    assert round(float(derived.self_sufficiency_pct), 2) == 64.86
    assert derived.quality == ["derived"]


def test_night_case_autoconsumption_undefined():
    """Noche: P=0, I=4, X=0 -> autoconsumo % indefinido (NULL), autosuf. 0."""
    p = CounterDelta(D("0"), 1.0, ["derived"])
    i = CounterDelta(D("4"), 1.0, ["derived"])
    x = CounterDelta(D("0"), 1.0, ["derived"])
    derived = derived_energy(p, i, x)
    assert derived.home_consumption == D("4")
    assert derived.self_consumed == D("0")
    assert derived.self_consumption_pct is None  # P=0: indefinido, no cero
    assert derived.self_sufficiency_pct == D("0")


def test_missing_export_nulls_home_and_autoconsumption():
    """Si falta X, C y A quedan NULL (nunca cero) y la calidad es partial."""
    p = CounterDelta(D("12.8"), 1.0, ["derived"])
    i = CounterDelta(D("5.2"), 1.0, ["derived"])
    x = CounterDelta(None, 0.0, ["missing"])
    derived = derived_energy(p, i, x)
    assert derived.self_consumed is None
    assert derived.home_consumption is None
    assert "partial" in derived.quality


def test_negative_autoconsumption_flagged_invalid():
    """Exportación mayor que producción: incoherencia marcada, valor visible."""
    p = CounterDelta(D("1.0"), 1.0, ["derived"])
    i = CounterDelta(D("0"), 1.0, ["derived"])
    x = CounterDelta(D("3.0"), 1.0, ["derived"])
    derived = derived_energy(p, i, x)
    assert derived.self_consumed == D("-2.0")
    assert "invalid" in derived.quality


def test_t07_counter_reset_no_giant_delta():
    """T07: reinicio de contador -> sin delta gigante, discontinuidad marcada."""
    before = reading(START - timedelta(hours=1), "100")
    inside = [
        reading(START + timedelta(hours=2), "105"),
        reading(START + timedelta(hours=4), "2"),  # reinicio del equipo
        reading(START + timedelta(hours=6), "6"),
    ]
    after = reading(END + timedelta(hours=1), "8")
    result = counter_delta(before, inside, after, start=START, end=END)
    # Solo se suman tramos verificados: 5 + 4 + 2 = 11 (nunca -92 ni similar)
    assert result.delta == D("11")
    assert result.resets == 1
    assert "invalid" in result.quality
    assert "partial" in result.quality
    assert result.coverage == 22 / 24  # el tramo del reinicio no se observa


def test_t07_missing_tail_not_attributed():
    """Dato ausente al final: no se atribuye todo el día; cobertura parcial."""
    before = reading(START - timedelta(hours=1), "100")
    inside = [reading(START + timedelta(hours=5), "108")]
    result = counter_delta(before, inside, None, start=START, end=END)
    assert result.delta == D("8")
    assert result.coverage == 5 / 24
    assert "partial" in result.quality


def test_t07_no_readings_is_missing_not_zero():
    """Sin lecturas: delta NULL y calidad missing; jamás un cero artificial."""
    result = counter_delta(None, [], None, start=START, end=END)
    assert result.delta is None
    assert result.coverage == 0.0
    assert result.quality == ["missing"]


def test_t08_single_production_source_never_summed():
    """T08: una producción por período; preferencia local, nunca suma."""
    local = CounterDelta(D("12.8"), 1.0, ["derived"])
    kiosk = CounterDelta(D("13.1"), 1.0, ["derived"])
    source, chosen = choose_production_provider(local, kiosk)
    assert source == "huawei_local"
    assert chosen is local  # el valor de Kiosk no se suma ni se promedia

    source, chosen = choose_production_provider(None, kiosk)
    assert source == "kiosk" and chosen is kiosk

    source, chosen = choose_production_provider(local, None)
    assert source == "huawei_local" and chosen is local

    source, chosen = choose_production_provider(None, None)
    assert chosen is None
