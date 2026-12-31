"""Cálculos puros de energía (docs/energy.md).

Reglas del proyecto aplicadas aquí:
- Importación = max(-R, 0); exportación = max(R, 0) con R lectura original
  del medidor (exportación positiva).
- Hogar = S - R; solar autoconsumida = P - X; consumo C = P + I - X.
- Autoconsumo % = A/P (indefinido si P=0 -> NULL); autosuficiencia % = A/C
  (indefinido si C=0 -> NULL). No son medias: se calculan por día.
- Deltas de contadores con límites comunes: lecturas anterior y posterior al
  período; huecos sin datos no se atribuyen al día (T07); reinicios y caídas
  son discontinuidades marcadas, nunca deltas negativos gigantes.
- Una sola fuente de producción por período (T08): nunca se suma local+Kiosk.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from itertools import pairwise

DAY_MISSING = "missing"
DAY_PARTIAL = "partial"
DAY_INVALID = "invalid"


@dataclass(frozen=True, slots=True)
class Reading:
    """Lectura numérica de un contador en un instante."""

    at: datetime
    value: Decimal


@dataclass(slots=True)
class CounterDelta:
    """Resultado del cálculo de delta de un contador en una ventana."""

    delta: Decimal | None
    coverage: float  # 0..1 observado sobre la ventana
    quality: list[str] = field(default_factory=list)
    resets: int = 0


def counter_delta(
    before: Reading | None,
    inside: list[Reading],
    after: Reading | None,
    *,
    start: datetime,
    end: datetime,
) -> CounterDelta:
    """Delta de un contador ``total_increasing`` en ``[start, end)``.

    - Se suman los incrementos entre lecturas cuyo tramo solapa la ventana.
    - Una caída del contador es discontinuidad: no se resta (T07), el tramo
      queda sin observar y se marca.
    - Sin lecturas en la ventana: delta NULL y cobertura 0 (missing), nunca
      un cero artificial.
    """
    window_seconds = (end - start).total_seconds()
    readings = [r for r in ([before] if before else []) + inside + ([after] if after else [])]
    readings.sort(key=lambda r: r.at)
    # Deduplicar lecturas en el mismo instante (queda la última)
    deduped: list[Reading] = []
    for reading in readings:
        if deduped and deduped[-1].at == reading.at:
            deduped[-1] = reading
        else:
            deduped.append(reading)

    total = Decimal("0")
    observed = 0.0
    resets = 0
    for first, second in pairwise(deduped):
        seg_start = max(first.at, start)
        seg_end = min(second.at, end)
        if seg_end <= seg_start:
            continue
        seconds = (seg_end - seg_start).total_seconds()
        if second.value < first.value:
            # Reinicio o corrección: discontinuidad, el tramo no se atribuye.
            resets += 1
            continue
        total += second.value - first.value
        observed += seconds

    coverage = observed / window_seconds if window_seconds > 0 else 0.0
    quality = ["derived"]
    if resets:
        quality.append("invalid")
    if coverage <= 0.0:
        return CounterDelta(None, 0.0, ["missing"], resets)
    if coverage < 1.0:
        quality.append("partial")
    return CounterDelta(total, min(coverage, 1.0), quality, resets)


@dataclass(frozen=True, slots=True)
class PowerBreakdown:
    """Potencia instantánea en W con la convención de signos del medidor."""

    solar_w: Decimal
    grid_w: Decimal  # R: positivo = exportación
    import_w: Decimal
    export_w: Decimal
    home_w: Decimal


def power_breakdown(solar_w: Decimal, grid_w: Decimal) -> PowerBreakdown:
    """Desglose instantáneo a partir de S (solar) y R (medidor original)."""
    import_w = max(-grid_w, Decimal("0"))
    export_w = max(grid_w, Decimal("0"))
    home_w = solar_w - grid_w
    return PowerBreakdown(solar_w, grid_w, import_w, export_w, home_w)


@dataclass(slots=True)
class DerivedEnergy:
    """Métricas derivadas por día a partir de P, I, X (kWh)."""

    production: Decimal | None
    grid_import: Decimal | None
    grid_export: Decimal | None
    self_consumed: Decimal | None
    home_consumption: Decimal | None
    self_consumption_pct: Decimal | None
    self_sufficiency_pct: Decimal | None
    quality: list[str] = field(default_factory=list)


def derived_energy(
    production: CounterDelta,
    grid_import: CounterDelta,
    grid_export: CounterDelta,
) -> DerivedEnergy:
    """C = P + I - X y A = P - X con validaciones (docs/energy.md).

    Si falta X (u otra), C y A quedan NULL y la calidad lo refleja: nunca se
    presentan como cero.
    """
    p, i, x = production.delta, grid_import.delta, grid_export.delta
    quality: list[str] = ["derived"]
    for delta in (production, grid_import, grid_export):
        for flag in delta.quality:
            if flag != "derived" and flag not in quality:
                quality.append(flag)

    self_consumed = home = None
    self_pct = suff_pct = None
    if p is not None and x is not None:
        self_consumed = p - x
    if p is not None and i is not None and x is not None:
        home = p + i - x

    if p is not None and p > 0 and self_consumed is not None:
        self_pct = self_consumed / p * Decimal("100")
    if home is not None and home > 0 and self_consumed is not None:
        suff_pct = self_consumed / home * Decimal("100")

    if self_consumed is None or home is None:
        quality.append("partial")
    if self_consumed is not None and self_consumed < 0:
        # Exportación mayor que producción: incoherencia marcada (docs).
        quality.append("invalid")
    return DerivedEnergy(
        production=p,
        grid_import=i,
        grid_export=x,
        self_consumed=self_consumed,
        home_consumption=home,
        self_consumption_pct=self_pct,
        self_sufficiency_pct=suff_pct,
        quality=quality,
    )


def choose_production_provider(
    local: CounterDelta | None, kiosk: CounterDelta | None
) -> tuple[str, CounterDelta | None]:
    """T08: una única producción por período; preferencia local, nunca suma."""
    if local is not None and local.delta is not None:
        return "huawei_local", local
    if kiosk is not None and kiosk.delta is not None:
        return "kiosk", kiosk
    if local is not None:
        return "huawei_local", local
    return "kiosk", kiosk
