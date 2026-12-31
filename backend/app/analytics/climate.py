"""Cálculos puros de climatización (docs/climatization.md).

- Encendido si modo en ``ON_MODES`` (auto, cool, dry, heat, fan_only);
  apagado solo si ``off``; ``unavailable``/``unknown`` NO se interpretan
  como off (T09): dejan un hueco sin observar.
- Un estado persiste hasta su siguiente lectura; sin lectura posterior al
  final del día, el tramo final no se prolonga (hueco no verificado).
- Horas-equipo = suma por equipo; tiempo de la casa = unión de intervalos
  (sin doble conteo simultáneo).
- Tiempo de compresor: NULL hasta validación física (T10); la frecuencia o
  el ventilador no son prueba.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

ON_MODES = frozenset({"auto", "cool", "dry", "heat", "fan_only"})
UNKNOWN_MODES = frozenset({"unavailable", "unknown", "none"})


@dataclass(frozen=True, slots=True)
class ModePoint:
    """Estado de modo de un equipo en un instante."""

    at: datetime
    mode: str


@dataclass(frozen=True, slots=True)
class Interval:
    """Tramo encendido, semiabierto, dentro de un día local."""

    start: datetime
    end: datetime
    mode: str


def _is_known(mode: str) -> bool:
    return mode not in UNKNOWN_MODES


def state_intervals(
    before: ModePoint | None,
    inside: list[ModePoint],
    after: ModePoint | None,
    *,
    start: datetime,
    end: datetime,
    on_values: frozenset[str],
) -> tuple[list[Interval], float, list[str]]:
    """Intervalos ``on`` de una serie de estados binarios en ``[start, end)``.

    Semántica compartida por climatización y presencia (fase 3):
    - Un estado persiste hasta su siguiente lectura; sin lectura posterior
      al cierre del día, el tramo final no se prolonga (hueco no verificado).
    - ``unavailable``/``unknown`` dejan hueco: ni encendido ni apagado
      (T09/T13).
    """
    events = sorted(inside, key=lambda p: p.at)
    if after is not None:
        events.append(after)
    # Deduplicar instantes idénticos (gana la última escritura)
    deduped: list[ModePoint] = []
    for point in events:
        if deduped and deduped[-1].at == point.at:
            deduped[-1] = point
        else:
            deduped.append(point)

    current_mode: str | None = None
    if before is not None and _is_known(before.mode):
        current_mode = before.mode
    current_at = start

    known_seconds = 0.0
    intervals: list[Interval] = []
    window_seconds = (end - start).total_seconds()

    for point in deduped:
        segment_start = max(current_at, start)
        segment_end = min(point.at, end)
        if current_mode is not None and segment_end > segment_start:
            known_seconds += (segment_end - segment_start).total_seconds()
            if current_mode in on_values:
                intervals.append(Interval(segment_start, segment_end, current_mode))
        current_mode = point.mode if _is_known(point.mode) else None
        current_at = point.at

    # Tramo final: solo con evidencia de lectura posterior al cierre del día
    # (el estado persiste hasta su siguiente lectura; sin ella, hueco).
    if after is not None and current_mode is not None and current_at < end:
        segment_start = max(current_at, start)
        known_seconds += (end - segment_start).total_seconds()
        if current_mode in on_values:
            intervals.append(Interval(segment_start, end, current_mode))

    quality = ["derived"]
    coverage = known_seconds / window_seconds if window_seconds > 0 else 0.0
    if coverage <= 0.0 and not intervals:
        quality = ["missing"]
    elif coverage < 1.0:
        quality.append("partial")
    return intervals, min(coverage, 1.0), quality


def climate_day_intervals(
    before: ModePoint | None,
    inside: list[ModePoint],
    after: ModePoint | None,
    *,
    start: datetime,
    end: datetime,
) -> tuple[list[Interval], float, list[str]]:
    """Intervalos de encendido de un equipo de climatización (T09)."""
    return state_intervals(before, inside, after, start=start, end=end, on_values=ON_MODES)


def union_seconds(intervals: list[Interval]) -> int:
    """Duración de la unión de intervalos (tiempo de la casa, T09)."""
    if not intervals:
        return 0
    ordered = sorted(intervals, key=lambda i: i.start)
    total = 0.0
    current_start = ordered[0].start
    current_end = ordered[0].end
    for interval in ordered[1:]:
        if interval.start <= current_end:
            current_end = max(current_end, interval.end)
        else:
            total += (current_end - current_start).total_seconds()
            current_start, current_end = interval.start, interval.end
    total += (current_end - current_start).total_seconds()
    return int(total)


def sum_seconds(intervals: list[Interval]) -> int:
    """Suma simple de duraciones = horas-equipo."""
    return int(sum((i.end - i.start).total_seconds() for i in intervals))


def compressor_seconds(
    *,
    frequency_hz: float | None,
    power_w: float | None,
    current_a: float | None,
) -> int | None:
    """T10: el compresor queda sin confirmar hasta validación física.

    Frecuencia > 0 con potencia/corriente a cero no prueba funcionamiento
    efectivo; activarlo exige medición con carga validada por el usuario.
    """
    # Validación pendiente (docs/climatization.md): siempre NULL en fase 2.
    del frequency_hz, power_w, current_a
    return None
