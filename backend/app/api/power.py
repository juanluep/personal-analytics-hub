"""GET /api/v1/power: potencia instantánea S/R/hogar (docs/dashboard.md, F05).

Serie de los últimos N minutos a partir de ``state_events`` de las
entidades de potencia solar y medidor de red. El desglose usa la lectura
original del medidor (exportación positiva) y hogar = S - R; las muestras
no son atómicas y el desfase es el natural de HA (docs/energy.md).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.energy import power_breakdown
from app.analytics.keys import AnalyticsKeys
from app.api.deps import get_db, get_settings_dep, get_user_session
from app.core.config import Settings
from app.models import Entity, StateEvent, UserSession

router = APIRouter(prefix="/api/v1", tags=["power"])

MAX_MINUTES = 24 * 60


@router.get("/power")
async def power_series(
    minutes: int = Query(default=120, ge=5, le=MAX_MINUTES),
    db: AsyncSession = Depends(get_db),
    session: UserSession = Depends(get_user_session),
    settings: Settings = Depends(get_settings_dep),
) -> dict:
    del session
    from app.analytics.keys import load_analytics_keys

    keys: AnalyticsKeys = load_analytics_keys(settings.ha_entity_map)
    since = datetime.now(UTC) - timedelta(minutes=minutes)

    async def _series(entity_id: str) -> list[tuple[datetime, Decimal]]:
        stmt = (
            select(StateEvent.occurred_at, StateEvent.value_numeric)
            .join(Entity, StateEvent.entity_id == Entity.id)
            .where(
                Entity.entity_id == entity_id,
                StateEvent.occurred_at >= since,
                StateEvent.value_numeric.is_not(None),
            )
            .order_by(StateEvent.occurred_at.asc())
        )
        return [(row.occurred_at, row.value_numeric) for row in await db.execute(stmt)]

    solar = await _series(keys.solar_power)
    # La lectura original del medidor: exportación positiva (docs/energy.md)
    grid = await _series(keys.grid_power)

    points = []
    last_solar: Decimal | None = None
    last_grid: Decimal | None = None
    last_solar_at: datetime | None = None
    last_grid_at: datetime | None = None
    merged = sorted(
        [(at, "solar", value) for at, value in solar] + [(at, "grid", value) for at, value in grid],
        key=lambda item: item[0],
    )
    for at, kind, value in merged:
        if kind == "solar":
            last_solar, last_solar_at = value, at
        else:
            last_grid, last_grid_at = value, at
        if last_solar is None or last_grid is None:
            continue
        breakdown = power_breakdown(last_solar, last_grid)
        points.append(
            {
                "t": at.isoformat(),
                "solar_w": float(breakdown.solar_w),
                "grid_w": float(breakdown.grid_w),
                "import_w": float(breakdown.import_w),
                "export_w": float(breakdown.export_w),
                "home_w": float(breakdown.home_w),
            }
        )

    now = None
    if last_solar is not None and last_grid is not None:
        breakdown = power_breakdown(last_solar, last_grid)
        newest = max(last_solar_at, last_grid_at)
        now = {
            "t": newest.isoformat(),
            "age_seconds": int((datetime.now(UTC) - newest).total_seconds()),
            "solar_w": float(breakdown.solar_w),
            "grid_w": float(breakdown.grid_w),
            "import_w": float(breakdown.import_w),
            "export_w": float(breakdown.export_w),
            "home_w": float(breakdown.home_w),
        }

    return {"now": now, "series": points}
