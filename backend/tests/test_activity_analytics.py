"""Pruebas puras de clasificación de actividad (docs/personal-activity.md).

T11: la señal de 15 min (ya aplicada por HA) marca el día; una señal
perdida antes del umbral no. T12: el flag diario restaurado no prueba nada
por sí solo. T13: oficina y teletrabajo son independientes.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from app.analytics.activity import (
    classify_activity_day,
    merge_short_gaps,
    office_day,
    pilates_sessions_of,
    presence_day,
    remote_work_day,
)
from app.analytics.climate import Interval, ModePoint

TZ = ZoneInfo("Europe/Madrid")
START = datetime(2026, 12, 14, 23, 0, tzinfo=UTC)  # inicio local 15/12 Madrid
END = datetime(2026, 12, 15, 23, 0, tzinfo=UTC)


def pt(hours: float, mode: str) -> ModePoint:
    return ModePoint(at=START + timedelta(hours=hours), mode=mode)


def _presence(points_inside: list[ModePoint], before=None, after=None) -> object:
    return presence_day(before, points_inside, after, start=START, end=END)


def test_office_requires_60_minutes():
    """F01: oficina solo con >=60 min de permanencia en Trabajo."""
    short = _presence([pt(1.0, "on"), pt(1.9, "off")])  # 54 min
    assert office_day(short) is False
    enough = _presence([pt(1.0, "on"), pt(2.0, "off")])  # 60 min exactos
    assert office_day(enough) is True
    long_day = _presence([pt(1.0, "on"), pt(5.0, "off")])
    assert office_day(long_day) is True


def test_office_unknown_without_observation():
    """Sin cobertura de presencia: desconocido (None), no "no fui"."""
    empty = _presence([], before=None, after=None)
    assert office_day(empty) is None


def test_presence_unavailable_is_gap_not_off():
    """unavailable en el sensor de zona deja hueco y reduce cobertura."""
    day = _presence([pt(1.0, "on"), pt(2.0, "unavailable"), pt(6.0, "off")])
    # Solo cuenta [1h, 2h) como estancia; el hueco no es "fuera"
    assert day.inside_seconds == 3600
    assert day.coverage < 1.0
    assert "partial" in day.quality


def test_pilates_sessions_with_jitter_merge():
    """F02: salidas breves por jitter se fusionan; cuenta sesiones >=30 min."""
    inside = [
        pt(1.0, "on"),
        pt(1.4, "off"),  # salida de 1 min (jitter)
        pt(1.4167, "on"),
        pt(1.9, "off"),
    ]
    day = presence_day(None, inside, pt(25, "off"), start=START, end=END)
    sessions = pilates_sessions_of(day)
    # Fusionado: [1h, 1.9h) = 54 min >= 30 min -> una sesión
    assert len(sessions) == 1
    assert (sessions[0].end - sessions[0].start).total_seconds() == 54 * 60


def test_pilates_short_stay_is_not_session():
    inside = [pt(1.0, "on"), pt(1.2, "off")]  # 12 min
    day = presence_day(None, inside, pt(25, "off"), start=START, end=END)
    assert pilates_sessions_of(day) == []


def test_t11_remote_work_only_with_validated_signal():
    """T11: la señal on (HA ya aplicó los 15 min) marca el día."""
    # Señal perdida (<15 min en HA) = sensor nunca llegó a on
    lost = remote_work_day(
        None,
        [pt(2.0, "off"), pt(3.0, "off")],
        pt(25, "off"),
        start=START,
        end=END,
        flag_today=False,
    )
    assert lost[0] is False
    # Luego 15 min de señal válida: sensor on
    ok = remote_work_day(
        None,
        [pt(2.0, "off"), pt(4.0, "on"), pt(10.0, "off")],
        pt(25, "off"),
        start=START,
        end=END,
    )
    assert ok[0] is True


def test_t12_restored_flag_alone_proves_nothing():
    """T12: flag diario on sin señal no atribuye el día; queda provisional."""
    value, quality = remote_work_day(None, [], None, start=START, end=END, flag_today=True)
    assert value is None
    assert "provisional" in quality
    # Sin señal ni flag: desconocido con missing
    value, quality = remote_work_day(None, [], None, start=START, end=END, flag_today=None)
    assert value is None
    assert "missing" in quality


def test_t13_office_and_remote_work_same_day_both_true():
    """T13: híbrido; independencia total de las dos señales."""
    office = presence_day(
        None, [pt(1.0, "on"), pt(3.0, "off")], pt(25, "off"), start=START, end=END
    )
    # Pilates observado y apagado todo el día: falso, no desconocido
    pilates = presence_day(pt(-1, "off"), [], pt(25, "off"), start=START, end=END)
    remote = remote_work_day(
        None, [pt(5.0, "on"), pt(9.0, "off")], pt(25, "off"), start=START, end=END
    )
    classified = classify_activity_day(
        office_presence=office, pilates_presence=pilates, remote=remote, tz=TZ
    )
    assert classified.office is True
    assert classified.remote_work is True
    assert classified.pilates is False
    assert classified.pilates_session_count == 0


def test_t13_no_coverage_means_unknown():
    office = presence_day(None, [], None, start=START, end=END)
    pilates = presence_day(None, [], None, start=START, end=END)
    remote = remote_work_day(None, [], None, start=START, end=END)
    classified = classify_activity_day(
        office_presence=office, pilates_presence=pilates, remote=remote, tz=TZ
    )
    assert classified.office is None
    assert classified.remote_work is None
    assert classified.pilates is None
    assert classified.pilates_session_count is None


def test_merge_short_gaps_respects_long_separations():
    a = Interval(START, START + timedelta(hours=1), "on")
    b = Interval(START + timedelta(hours=3), START + timedelta(hours=4), "on")
    merged = merge_short_gaps([a, b], max_gap_seconds=120)
    assert len(merged) == 2
    close = Interval(START + timedelta(hours=1, minutes=1), START + timedelta(hours=2), "on")
    merged = merge_short_gaps([a, close], max_gap_seconds=120)
    assert len(merged) == 1
    assert merged[0].end == close.end
