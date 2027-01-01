"""GET/PATCH /api/v1/settings (fase 6): resumen sin secretos + horarios.

GET: configuración vigente (entorno) + preferencias editables (BD).
PATCH: horarios de informes y activación de envíos; sin secretos jamás.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_settings_dep, get_user_session, require_csrf
from app.api.exceptions import ApiError
from app.core.config import Settings
from app.models import UserSession
from app.reports.service import get_setting, set_setting

router = APIRouter(prefix="/api/v1", tags=["settings"])


def _environment_summary(settings: Settings) -> dict:
    summary = settings.sanitized_summary()
    return {
        **summary,
        "location_retention_days": settings.location_retention_days,
        "weather_requery_days": settings.weather_requery_days,
        "aemet_configured": bool(settings.aemet_api_key and settings.aemet_station_id),
        "smtp_configured": bool(settings.smtp_host and settings.report_to),
        "ai_configured": bool(settings.ai_base_url and settings.ai_api_key and settings.ai_model),
        # Apagados por defecto hasta aprobación expresa (docs/dashboard.md)
        "osm_lookup_enabled": False,
        "notes": [
            "Los secretos (tokens, contraseñas) viven solo en el entorno.",
            "OSM permanece desactivado hasta aprobación de política.",
        ],
    }


@router.get("/settings")
async def read_settings(
    db: AsyncSession = Depends(get_db),
    session: UserSession = Depends(get_user_session),
    settings: Settings = Depends(get_settings_dep),
) -> dict:
    del session
    prefs = await get_setting(db, "reports")
    reports = {
        "enabled": bool(prefs.get("enabled", False)) if isinstance(prefs, dict) else False,
        "daily_local_time": (prefs or {}).get("daily_local_time", settings.report_daily_local_time)
        if isinstance(prefs, dict)
        else settings.report_daily_local_time,
        "weekly_enabled": (prefs or {}).get("weekly_enabled", True)
        if isinstance(prefs, dict)
        else True,
    }
    return {**_environment_summary(settings), "reports": reports}


class SettingsPatchRequest(BaseModel):
    daily_local_time: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    weekly_enabled: bool | None = None
    reports_enabled: bool | None = None


@router.patch("/settings")
async def patch_settings(
    payload: SettingsPatchRequest,
    db: AsyncSession = Depends(get_db),
    session: UserSession = Depends(require_csrf),
    settings: Settings = Depends(get_settings_dep),
) -> dict:
    """Preferencias de informes editables (F09: horarios editables)."""
    del session, settings
    provided = {
        key: getattr(payload, key)
        for key in ("daily_local_time", "weekly_enabled", "reports_enabled")
        if getattr(payload, key) is not None
    }
    if not provided:
        raise ApiError(422, "empty_patch", "Indica al menos una preferencia")
    current = (await get_setting(db, "reports")) or {
        "enabled": False,
        "daily_local_time": "06:00",
        "weekly_enabled": True,
    }
    updated = {**current, **provided}
    await set_setting(db, "reports", updated)
    await db.commit()
    return {"reports": updated}
