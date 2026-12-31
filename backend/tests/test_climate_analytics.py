"""Pruebas puras de climatización (docs/climatization.md): T09 y T10."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.analytics.climate import (
    Interval,
    ModePoint,
    climate_day_intervals,
    compressor_seconds,
    sum_seconds,
    union_seconds,
)

START = datetime(2026, 12, 14, 23, 0, tzinfo=UTC)  # inicio local 15/12 Madrid
END = datetime(2026, 12, 15, 23, 0, tzinfo=UTC)


def point(hours: float, mode: str) -> ModePoint:
    return ModePoint(at=START + timedelta(hours=hours), mode=mode)


def test_t09_two_climates_on_simultaneously():
    """T09: horas-equipo (suma) != tiempo de la casa (unión de intervalos)."""
    # Juanlu encendido [1h, 3h); Charo encendido [0h, 2h): solapan 1 h
    juanlu = [Interval(START + timedelta(hours=1), START + timedelta(hours=3), "cool")]
    charo = [Interval(START, START + timedelta(hours=2), "cool")]
    all_intervals = juanlu + charo
    assert sum_seconds(all_intervals) == 4 * 3600  # horas-equipo
    assert union_seconds(all_intervals) == 3 * 3600  # tiempo de la casa


def test_t09_unavailable_is_not_off():
    """T09: unavailable/unknown no se interpreta como off; deja hueco."""
    before = point(-1, "off")
    inside = [
        point(1, "cool"),
        point(2, "unavailable"),  # hueco: ni encendido ni apagado
        point(4, "off"),
    ]
    after = point(25, "off")
    intervals, coverage, quality = climate_day_intervals(
        before, inside, after, start=START, end=END
    )
    # Solo el tramo encendido verificado cuenta: [1h, 2h)
    assert len(intervals) == 1
    assert intervals[0].start == START + timedelta(hours=1)
    assert intervals[0].end == START + timedelta(hours=2)
    # El hueco reduce la cobertura; no se infla el tiempo de encendido
    assert coverage == 22 / 24
    assert "partial" in quality


def test_previous_state_extends_from_day_start():
    """El estado previo al inicio del día se usa como estado inicial."""
    before = point(-2, "cool")
    inside = [point(2, "off")]
    after = point(25, "off")
    intervals, coverage, quality = climate_day_intervals(
        before, inside, after, start=START, end=END
    )
    assert len(intervals) == 1
    assert intervals[0].start == START  # encendido desde la medianoche local
    assert intervals[0].end == START + timedelta(hours=2)
    assert coverage == 1.0
    assert quality == ["derived"]


def test_no_later_reading_no_extension():
    """Sin lectura posterior, el estado no se prolonga por huecos."""
    before = point(-1, "off")
    inside = [point(1, "cool"), point(2, "off")]
    intervals, coverage, quality = climate_day_intervals(before, inside, None, start=START, end=END)
    assert len(intervals) == 1
    assert intervals[0].end == START + timedelta(hours=2)
    assert coverage == 2 / 24  # el resto del día queda sin verificar
    assert "partial" in quality


def test_unknown_before_leads_gap_until_first_reading():
    """Sin estado previo conocido, el inicio del día es hueco."""
    inside = [point(3, "cool"), point(5, "off")]
    after = point(25, "off")
    intervals, coverage, _quality = climate_day_intervals(None, inside, after, start=START, end=END)
    assert len(intervals) == 1
    assert intervals[0].start == START + timedelta(hours=3)
    assert coverage < 1.0


def test_all_off_full_coverage_no_intervals():
    """Día completo apagado: was_on falso con cobertura completa."""
    before = point(-1, "off")
    after = point(25, "off")
    intervals, coverage, quality = climate_day_intervals(before, [], after, start=START, end=END)
    assert intervals == []
    assert coverage == 1.0
    assert quality == ["derived"]


def test_t10_compressor_not_confirmed():
    """T10: Hz>0 con potencia/corriente a cero no confirma el compresor."""
    assert compressor_seconds(frequency_hz=56.0, power_w=0.0, current_a=0.0) is None
    # También con señales aparentemente válidas: pendiente de validación física
    assert compressor_seconds(frequency_hz=56.0, power_w=350.0, current_a=1.6) is None


def test_union_adjacent_and_disjoint():
    """La unión fusiona intervalos contiguos y separa los disjuntos."""
    a = Interval(START, START + timedelta(hours=1), "cool")
    b = Interval(START + timedelta(hours=1), START + timedelta(hours=2), "dry")
    c = Interval(START + timedelta(hours=4), START + timedelta(hours=5), "cool")
    assert union_seconds([a, b, c]) == 3 * 3600
    assert sum_seconds([a, b, c]) == 3 * 3600
