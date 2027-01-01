"""GET /api/v1/settings: preferencias no secretas, solo lectura (F10)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_settings_dep, get_user_session
from app.core.config import Settings

router = APIRouter(prefix="/api/v1", tags=["settings"])


@router.get("/settings")
async def read_settings(
    session: Settings = Depends(get_user_session),  # type: ignore[assignment]
    settings: Settings = Depends(get_settings_dep),
) -> dict:
    """Vista de ajustes sin secretos: la edición llega con fases posteriores."""
    del session
    summary = settings.sanitized_summary()
    return {
        **summary,
        "location_retention_days": settings.location_retention_days,
        "weather_requery_days": settings.weather_requery_days,
        "aemet_configured": bool(settings.aemet_api_key and settings.aemet_station_id),
        # Apagados por defecto hasta aprobación explícita (docs/dashboard.md)
        "reports_enabled": False,
        "osm_lookup_enabled": False,
        "ai_enabled": False,
        "notes": [
            "La edición de umbrales y horarios llega con la fase de informes.",
            "Envíos, OSM e IA permanecen desactivados hasta aprobación expresa.",
        ],
    }
