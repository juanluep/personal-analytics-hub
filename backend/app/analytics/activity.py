"""Clasificación diaria de actividad personal (docs/personal-activity.md).

Reglas del proyecto:
- Oficina: permanencia >=60 min (umbral propuesto) en la zona Trabajo,
  obtenida de los eventos del binary_sensor de presencia. No se registran
  horas laborales, solo la clasificación.
- Pilates: sesiones con estancia >=30 min, fusionando salidas breves por
  jitter; cada sesión se atribuye por su inicio.
- Teletrabajo: la señal ``juanlu_teletrabajando`` de HA ya incorpora la
  regla de 15 min consecutivos (presencia + cuenta profesional); un día es
  teletrabajo si hubo señal activa. El flag diario ``input_boolean`` solo
  corrobora: nunca es prueba única (T12: estado restaurado).
- Sin evidencia suficiente: desconocido (None), nunca "no fui".
- Manual prevalece sobre el cálculo y se conserva al recalcular.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

from app.analytics.climate import Interval, ModePoint, state_intervals

OFFICE_MIN_SECONDS = 60 * 60  # F01: >=60 min en zona Trabajo
PILATES_MIN_SECONDS = 30 * 60  # F02: >=30 min por sesión
PILATES_JITTER_MERGE_SECONDS = 2 * 60  # salidas breves por jitter se fusionan
PRESENCE_ON = frozenset({"on"})


@dataclass(slots=True)
class PresenceDay:
    """Presencia en una zona durante un día civil."""

    intervals: list[Interval]
    inside_seconds: int
    coverage: float
    observed: bool  # False si no hay ninguna lectura del sensor ese día
    quality: list[str] = field(default_factory=list)


def presence_day(
    before: ModePoint | None,
    inside: list[ModePoint],
    after: ModePoint | None,
    *,
    start: datetime,
    end: datetime,
) -> PresenceDay:
    """Estancia en zona a partir del binary_sensor de presencia."""
    intervals, coverage, quality = state_intervals(
        before, inside, after, start=start, end=end, on_values=PRESENCE_ON
    )
    inside_seconds = int(sum((i.end - i.start).total_seconds() for i in intervals))
    observed = bool(intervals) or bool(inside) or before is not None or after is not None
    return PresenceDay(
        intervals=intervals,
        inside_seconds=inside_seconds,
        coverage=coverage,
        observed=observed,
        quality=quality if observed else ["missing"],
    )


def office_day(presence: PresenceDay) -> bool | None:
    """F01: oficina solo con estancia suficiente; None si sin observación."""
    if not presence.observed:
        return None
    return presence.inside_seconds >= OFFICE_MIN_SECONDS


def merge_short_gaps(intervals: list[Interval], max_gap_seconds: int) -> list[Interval]:
    """Fusiona intervalos separados por huecos breves (jitter de zona)."""
    merged: list[Interval] = []
    for interval in sorted(intervals, key=lambda i: i.start):
        if merged and (interval.start - merged[-1].end).total_seconds() <= max_gap_seconds:
            merged[-1] = Interval(merged[-1].start, interval.end, merged[-1].mode)
        else:
            merged.append(interval)
    return merged


def pilates_sessions_of(
    presence: PresenceDay,
    *,
    jitter_merge_seconds: int = PILATES_JITTER_MERGE_SECONDS,
) -> list[Interval]:
    """Sesiones de Pilates: intervalos fusionados con duración >=30 min."""
    if not presence.observed:
        return []
    merged = merge_short_gaps(presence.intervals, jitter_merge_seconds)
    return [
        interval
        for interval in merged
        if (interval.end - interval.start).total_seconds() >= PILATES_MIN_SECONDS
    ]


def remote_work_day(
    before: ModePoint | None,
    inside: list[ModePoint],
    after: ModePoint | None,
    *,
    start: datetime,
    end: datetime,
    flag_today: bool | None = None,
) -> tuple[bool | None, list[str]]:
    """T11/T12: teletrabajo por señal validada; el flag solo corrobora.

    - Cualquier señal ``on`` de ``juanlu_teletrabajando`` (que HA emite tras
      15 min consecutivos) marca el día como teletrabajo.
    - Señal observada y siempre ``off``: día sin teletrabajo (False).
    - Sin señal alguna: no se atribuye (None); si solo existe el flag diario
      (p. ej. restaurado tras reinicio), la calidad queda provisional.
    """
    intervals, _coverage, quality = state_intervals(
        before, inside, after, start=start, end=end, on_values=PRESENCE_ON
    )
    observed = bool(intervals) or bool(inside) or before is not None or after is not None
    if observed:
        return bool(intervals), quality
    if flag_today is True:
        # T12: el flag restaurado no prueba nada por sí solo
        return None, ["provisional"]
    return None, ["missing"]


@dataclass(slots=True)
class ActivityDay:
    """Clasificación diaria completa (F01, F02, T13)."""

    office: bool | None
    remote_work: bool | None
    pilates: bool | None
    pilates_session_count: int | None
    quality: list[str] = field(default_factory=list)
    evidence: dict = field(default_factory=dict)


def classify_activity_day(
    *,
    office_presence: PresenceDay,
    pilates_presence: PresenceDay,
    remote: tuple[bool | None, list[str]],
    tz: ZoneInfo,
) -> ActivityDay:
    """Clasificación independiente de oficina y teletrabajo (T13).

    Ambos pueden ser True el mismo día (híbrido). Sin cobertura suficiente
    de presencia, la oficina queda desconocida, no "no fui".
    """
    del tz  # la zona horaria se aplica al construir los límites del día
    office = office_day(office_presence)
    remote_value, remote_quality = remote

    sessions: int | None = None
    pilates_value: bool | None = None
    if pilates_presence.observed:
        session_list = pilates_sessions_of(pilates_presence)
        pilates_value = bool(session_list)
        sessions = len(session_list)

    quality: list[str] = ["derived"]
    for flag in remote_quality:
        if flag != "derived" and flag not in quality:
            quality.append(flag)
    if not office_presence.observed or not pilates_presence.observed:
        # Sin cobertura de presencia: parcial, y None significa desconocido
        quality.append("partial")
    if remote_value is None and "provisional" not in remote_quality:
        quality.append("partial")

    return ActivityDay(
        office=office,
        remote_work=remote_value,
        pilates=pilates_value,
        pilates_session_count=sessions,
        quality=quality,
        evidence={
            "office_inside_seconds": office_presence.inside_seconds
            if office_presence.observed
            else None,
            "pilates_inside_seconds": pilates_presence.inside_seconds
            if pilates_presence.observed
            else None,
        },
    )
