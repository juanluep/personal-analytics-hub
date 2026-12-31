"""Huella canónica y calidad (docs/database.md): deduplicación y marcadores."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.ingestion.fingerprint import canonical_fingerprint
from app.ingestion.quality import evaluate_quality, parse_numeric

MOMENT = datetime(2026, 12, 30, 23, 30, tzinfo=UTC)


def test_fingerprint_is_stable_and_content_sensitive():
    base = canonical_fingerprint(
        "home_assistant", "sensor.x", MOMENT, "12.5", {"state_class": "total_increasing"}
    )
    same = canonical_fingerprint(
        "home_assistant", "sensor.x", MOMENT, "12.5", {"state_class": "total_increasing"}
    )
    assert base == same

    assert base != canonical_fingerprint("home_assistant", "sensor.y", MOMENT, "12.5", {})
    assert base != canonical_fingerprint("home_assistant", "sensor.x", MOMENT, "12.6", {})
    assert base != canonical_fingerprint(
        "home_assistant", "sensor.x", MOMENT + timedelta(minutes=1), "12.5", {}
    )
    assert base != canonical_fingerprint("kiosk", "sensor.x", MOMENT, "12.5", {})


def test_fingerprint_ignores_cosmetic_attributes():
    a = canonical_fingerprint("s", "e", MOMENT, "1", {"friendly_name": "A", "state_class": "total"})
    b = canonical_fingerprint("s", "e", MOMENT, "1", {"friendly_name": "B", "state_class": "total"})
    assert a == b
    c = canonical_fingerprint(
        "s", "e", MOMENT, "1", {"friendly_name": "B", "state_class": "measurement"}
    )
    assert a != c


def test_parse_numeric_tolerant():
    assert parse_numeric("1421") == Decimal("1421")
    assert parse_numeric(" 3.5 ") == Decimal("3.5")
    assert parse_numeric("unavailable") is None
    assert parse_numeric("NaN") is None
    assert parse_numeric("Infinity") is None
    assert parse_numeric("") is None


def test_unavailable_is_missing_not_zero():
    # Regla de proyecto: la ausencia nunca se convierte en cero (T03/T07)
    assert evaluate_quality("unavailable", "energy_total", None) == ["missing"]


def test_unknown_is_invalid():
    assert evaluate_quality("unknown", "power", None) == ["invalid"]


def test_ordinary_state_is_observed():
    assert evaluate_quality("1421.0", "power", None) == ["observed"]


def test_counter_reset_flagged_on_total_increasing():
    # Reinicio de acumulado: discontinuidad marcada, no delta gigante
    flags = evaluate_quality("5.0", "energy_total", Decimal("350.76"))
    assert flags == ["observed", "counter_reset"]


def test_daily_counter_reset_is_not_an_error():
    # Los utility_meter diarios se reinician por diseño al cruzar el día
    flags = evaluate_quality("0.0", "energy_daily", Decimal("12.4"))
    assert flags == ["observed"]


def test_derived_series_may_decrease_without_reset_flag():
    # Hallazgo de la ingesta real: las plantillas de HA (p. ej.
    # energia_total_vivienda) se recalculan y pueden bajar sin ser un reinicio
    flags = evaluate_quality("13142.93", "energy_derived", Decimal("13144.86"))
    assert flags == ["observed"]


def test_non_numeric_roles_never_flagged_as_reset():
    flags = evaluate_quality("cool", "hvac_state", Decimal("350"))
    assert flags == ["observed"]
