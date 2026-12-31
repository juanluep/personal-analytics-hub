"""Utilidades de tiempo puras (docs/functional.md y docs/database.md).

Reglas del proyecto:
- Los instantes se representan en UTC (``datetime`` consciente).
- Los días, semanas ISO (lunes a domingo) y meses son civiles, en la zona
  horaria local configurada (por defecto ``Europe/Madrid``).
- Los intervalos son semiabiertos ``[inicio, fin)``.
- Hay que contemplar los cambios de hora: un día local puede durar 23, 24 o
  25 horas.

Todas las funciones son puras y se prueban de forma aislada (T04).
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

UTC = UTC


def ensure_zone(name: str) -> ZoneInfo:
    """Carga una zona horaria por nombre IANA."""
    return ZoneInfo(name)


def local_day_bounds_utc(day: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    """Límites semiabiertos ``[inicio, fin)`` en UTC del día civil local.

    En España la transición horaria ocurre entre las 02:00 y las 03:00, por lo
    que la medianoche local siempre es un instante no ambiguo.
    """
    start_local = datetime.combine(day, time.min, tzinfo=tz)
    end_local = datetime.combine(day + timedelta(days=1), time.min, tzinfo=tz)
    return start_local.astimezone(UTC), end_local.astimezone(UTC)


def local_date_of(moment_utc: datetime, tz: ZoneInfo) -> date:
    """Día civil local al que pertenece un instante UTC."""
    if moment_utc.tzinfo is None:
        raise ValueError("El instante debe ser consciente (UTC)")
    return moment_utc.astimezone(tz).date()


def day_length_seconds(day: date, tz: ZoneInfo) -> int:
    """Duración real en segundos de un día civil local (23/24/25 h con DST)."""
    start, end = local_day_bounds_utc(day, tz)
    return int((end - start).total_seconds())


def local_week_bounds_utc(any_day: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    """Límites semiabiertos en UTC de la semana ISO (lunes a domingo) que contiene ``any_day``."""
    monday = any_day - timedelta(days=any_day.weekday())
    sunday = monday + timedelta(days=6)
    return (
        local_day_bounds_utc(monday, tz)[0],
        local_day_bounds_utc(sunday, tz)[1],
    )


def local_month_bounds_utc(any_day: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    """Límites semiabiertos en UTC del mes civil local que contiene ``any_day``."""
    first = any_day.replace(day=1)
    if first.month == 12:
        next_first = first.replace(year=first.year + 1, month=1)
    else:
        next_first = first.replace(month=first.month + 1)
    start_local = datetime.combine(first, time.min, tzinfo=tz)
    end_local = datetime.combine(next_first, time.min, tzinfo=tz)
    return start_local.astimezone(UTC), end_local.astimezone(UTC)


def iter_chunks(
    start_utc: datetime, end_utc: datetime, step: timedelta
) -> Iterator[tuple[datetime, datetime]]:
    """Divide ``[start, end)`` en ventanas semiabiertas de duración ``step``.

    La última ventana se recorta a ``end``. Útil para paginar el histórico de
    Home Assistant (docs/architecture.md, ingesta).
    """
    if step <= timedelta(0):
        raise ValueError("step debe ser positivo")
    if end_utc < start_utc:
        raise ValueError("end no puede ser anterior a start")
    cursor = start_utc
    while cursor < end_utc:
        chunk_end = min(cursor + step, end_utc)
        yield cursor, chunk_end
        cursor = chunk_end


def parse_instant(value: str) -> datetime:
    """Parsea un instante ISO 8601 de Home Assistant (con ``Z`` o desfase)."""
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def format_ha_instant(moment_utc: datetime) -> str:
    """Formatea un instante UTC para las rutas de la API de HA."""
    if moment_utc.tzinfo is None:
        raise ValueError("El instante debe ser consciente (UTC)")
    return moment_utc.astimezone(UTC).isoformat()


def midnight_crossing_test(before_utc: datetime, after_utc: datetime, tz: ZoneInfo) -> bool:
    """Indica si dos instantes consecutivos caen en días civiles locales distintos.

    Se usa al consolidar intervalos que cruzan la medianoche (T04): cada tramo
    se atribuye a su día local, sin doble conteo en el límite.
    """
    return local_date_of(before_utc, tz) != local_date_of(after_utc, tz)
