"""Marcadores de calidad (docs/database.md).

Estados: observed (medición o estado fuente), derived, estimated,
provisional, partial, missing (sin dato), invalid (incoherencia), corrected.

Reglas clave:
- ``unavailable``/``unknown`` de HA NO se convierten en cero ni en falso:
  se marcan ``missing``/``invalid`` respectivamente.
- Un reinicio de contador total creciente se marca ``counter_reset``; los
  contadores diarios/mensuales/anuales se reinician por diseño y no se marcan.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

TOTAL_INCREASING_ROLES = frozenset({"energy_total"})
PERIOD_ROLES = frozenset({"energy_daily", "energy_monthly", "energy_yearly"})

HA_MISSING_STATES = frozenset({"unavailable"})
HA_INVALID_STATES = frozenset({"unknown", "none"})


def parse_numeric(state_raw: str) -> Decimal | None:
    """Convierte el estado a Decimal; None si no es numérico (sin lanzar)."""
    try:
        value = Decimal(state_raw.strip())
    except (InvalidOperation, AttributeError):
        return None
    if not value.is_finite():
        return None
    return value


def evaluate_quality(state_raw: str, role: str, prev_value: Decimal | None) -> list[str]:
    """Marcadores combinables de una muestra según su rol y la anterior."""
    lowered = (state_raw or "").strip().lower()
    if lowered in HA_MISSING_STATES:
        return ["missing"]
    flags = ["observed"]
    if lowered in HA_INVALID_STATES:
        return ["invalid"]
    value = parse_numeric(state_raw)
    if (
        role in TOTAL_INCREASING_ROLES
        and value is not None
        and prev_value is not None
        and value < prev_value
    ):
        # Reinicio o corrección: discontinuidad, no se suma como delta normal.
        flags.append("counter_reset")
    if role in PERIOD_ROLES:
        # Los utility_meter de ciclo se reinician por diseño; no es error.
        pass
    return flags
