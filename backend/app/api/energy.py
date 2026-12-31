"""GET /api/v1/energy: serie diaria de energía con calidad y cobertura.

Contrato de docs/api.md: cada métrica lleva valor (NULL si ausente, nunca 0),
unidad, calidad, cobertura, fuente y actualización. Los días sin datos se
listan aparte (docs/functional.md: no representar ausencia como cero).
"""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_user_session
from app.models import EnergyDaily, UserSession
from app.repositories.analytics import get_energy_daily_range

router = APIRouter(prefix="/api/v1", tags=["energy"])

MAX_RANGE_DAYS = 400

UNITS = {
    "production_kwh": "kWh",
    "import_kwh": "kWh",
    "export_kwh": "kWh",
    "self_consumed_kwh": "kWh",
    "home_kwh": "kWh",
    "self_consumption_pct": "%",
    "self_sufficiency_pct": "%",
    "helper_import_kwh": "kWh",
    "helper_export_kwh": "kWh",
    "helper_production_kwh": "kWh",
}


def _parse_range(start: date | None, end: date | None) -> tuple[date, date]:
    if end is None:
        end = date.today() - timedelta(days=1)
    if start is None:
        start = end - timedelta(days=6)
    if start > end:
        raise ValueError("start no puede ser posterior a end")
    if (end - start).days + 1 > MAX_RANGE_DAYS:
        raise ValueError(f"rango máximo de {MAX_RANGE_DAYS} días")
    return start, end


@router.get("/energy")
async def energy_series(
    start: date | None = Query(default=None),
    end: date | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    session: UserSession = Depends(get_user_session),
) -> dict:
    del session  # basta la sesión válida para leer
    try:
        start_date, end_date = _parse_range(start, end)
    except ValueError as exc:
        from app.api.exceptions import ApiError

        raise ApiError(422, "invalid_range", str(exc)) from None

    rows = await get_energy_daily_range(db, start_date, end_date)
    by_day: dict[date, list[EnergyDaily]] = {}
    for row in rows:
        by_day.setdefault(row.local_date, []).append(row)

    days = []
    missing_days = []
    cursor = start_date
    while cursor <= end_date:
        day_rows = sorted(by_day.get(cursor, []), key=lambda r: r.metric_key)
        if not day_rows:
            missing_days.append(cursor.isoformat())
        days.append(
            {
                "date": cursor.isoformat(),
                "metrics": [
                    {
                        "key": row.metric_key,
                        "value": float(row.value_kwh) if row.value_kwh is not None else None,
                        "unit": UNITS.get(row.metric_key, "kWh"),
                        "quality": row.quality,
                        "coverage": float(row.coverage) if row.coverage is not None else None,
                        "source": row.source_key,
                        "updated_at": row.computed_at.isoformat() if row.computed_at else None,
                    }
                    for row in day_rows
                ],
            }
        )
        cursor += timedelta(days=1)
    return {
        "start": start_date.isoformat(),
        "end": end_date.isoformat(),
        "days": days,
        "missing_days": missing_days,
    }
