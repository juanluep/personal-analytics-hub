"""Pruebas puras de tiempo: DST, medianoche e intervalos semiabiertos (T04)."""

from __future__ import annotations

import itertools
from datetime import date, datetime, timedelta, timezone

import pytest

from app.core.timeutil import (
    UTC,
    day_length_seconds,
    ensure_zone,
    format_ha_instant,
    iter_chunks,
    local_date_of,
    local_day_bounds_utc,
    local_month_bounds_utc,
    local_week_bounds_utc,
    midnight_crossing_test,
    parse_instant,
)

MADRID = ensure_zone("Europe/Madrid")


def test_day_bounds_madrid_winter():
    start, end = local_day_bounds_utc(date(2026, 12, 31), MADRID)
    assert start == datetime(2026, 12, 30, 23, 0, tzinfo=UTC)
    assert end == datetime(2026, 12, 31, 23, 0, tzinfo=UTC)


def test_day_is_25_hours_at_dst_end():
    # Último domingo de octubre de 2026: 03:00 -> 02:00 (25 horas civiles)
    assert day_length_seconds(date(2026, 10, 25), MADRID) == 25 * 3600


def test_day_is_23_hours_at_dst_start():
    # Último domingo de marzo de 2027: 02:00 -> 03:00 (23 horas civiles)
    assert day_length_seconds(date(2027, 3, 28), MADRID) == 23 * 3600


def test_day_is_24_hours_when_no_transition():
    assert day_length_seconds(date(2026, 6, 15), MADRID) == 24 * 3600


def test_dst_day_bounds_utc():
    start, end = local_day_bounds_utc(date(2026, 10, 25), MADRID)
    # 2026-10-25 00:00 CEST = 2026-10-24 22:00 UTC
    assert start == datetime(2026, 10, 24, 22, 0, tzinfo=UTC)
    # 2026-10-26 00:00 CET = 2026-10-25 23:00 UTC (25 h después)
    assert end == datetime(2026, 10, 25, 23, 0, tzinfo=UTC)
    assert (end - start).total_seconds() == 25 * 3600


def test_midnight_crossing_attribution():
    # 23:59 local del 31/12 frente a 00:01 local del 1/1: días distintos
    before = datetime(2026, 12, 31, 22, 59, tzinfo=UTC)
    after = datetime(2026, 12, 31, 23, 1, tzinfo=UTC)
    assert local_date_of(before, MADRID) == date(2026, 12, 31)
    assert local_date_of(after, MADRID) == date(2027, 1, 1)
    assert midnight_crossing_test(before, after, MADRID)
    assert not midnight_crossing_test(before, before, MADRID)


def test_week_bounds_are_monday_to_sunday():
    # Jueves 31/12/2026 -> semana del lunes 28/12 al domingo 3/1
    start, end = local_week_bounds_utc(date(2026, 12, 31), MADRID)
    assert start == local_day_bounds_utc(date(2026, 12, 28), MADRID)[0]
    assert end == local_day_bounds_utc(date(2027, 1, 3), MADRID)[1]


def test_month_bounds():
    start, end = local_month_bounds_utc(date(2026, 12, 15), MADRID)
    assert start == local_day_bounds_utc(date(2026, 12, 1), MADRID)[0]
    assert end == local_day_bounds_utc(date(2026, 12, 31), MADRID)[1]
    # El límite superior del mes es la medianoche del día 1 siguiente (semiabierto)
    assert end == local_day_bounds_utc(date(2027, 1, 1), MADRID)[0]


def test_iter_chunks_semiopen_and_partial_last():
    start = datetime(2026, 12, 1, tzinfo=UTC)
    end = datetime(2026, 12, 4, 6, tzinfo=UTC)
    chunks = list(iter_chunks(start, end, timedelta(hours=24)))
    assert len(chunks) == 4
    # Las ventanas son semiabiertas y consecutivas
    for (_s1, e1), (s2, _e2) in itertools.pairwise(chunks):
        assert e1 == s2
    assert chunks[-1] == (datetime(2026, 12, 4, tzinfo=UTC), datetime(2026, 12, 4, 6, tzinfo=UTC))


def test_iter_chunks_rejects_bad_step():
    start = datetime(2026, 12, 1, tzinfo=UTC)
    end = datetime(2026, 12, 2, tzinfo=UTC)
    with pytest.raises(ValueError):
        list(iter_chunks(start, end, timedelta(0)))
    with pytest.raises(ValueError):
        list(iter_chunks(end, start, timedelta(hours=1)))


def test_parse_instant_handles_z_suffix():
    parsed = parse_instant("2026-12-31T23:00:00Z")
    assert parsed == datetime(2026, 12, 31, 23, 0, tzinfo=UTC)
    assert parse_instant("2027-01-01T00:00:00Z") == datetime(2027, 1, 1, tzinfo=UTC)


def test_format_ha_instant_requires_aware():
    with pytest.raises(ValueError):
        format_ha_instant(datetime(2026, 1, 1))


def test_naive_instant_rejected_in_local_date():
    with pytest.raises(ValueError):
        local_date_of(datetime(2026, 1, 1), MADRID)


def test_utc_and_madrid_same_moment_same_instant():
    moment = datetime(2026, 12, 31, 12, 0, tzinfo=UTC)
    same = moment.astimezone(timezone(timedelta(hours=1)))
    assert local_date_of(moment, MADRID) == local_date_of(same, MADRID)
