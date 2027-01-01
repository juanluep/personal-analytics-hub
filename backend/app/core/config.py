"""Configuración central del backend de PAH.

Lee variables de entorno (y opcionalmente un fichero ``.env``) siguiendo la
plantilla ``.env.example`` del repositorio. Los secretos (``ha_token``,
``db_password``, contraseñas iniciales) nunca se registran en logs: los
mensajes de error se sanean en ``app.core.logging``.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Ajustes del backend. Ver ``.env.example`` para el contrato completo."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Aplicación
    app_env: str = "development"
    app_timezone: str = "Europe/Madrid"
    app_base_url: str = "http://localhost:3000"
    app_session_secret: str = ""
    app_initial_admin_password: str = ""

    # Base de datos (desarrollo: PostgreSQL desechable de compose.dev.yaml)
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "personal_analytics"
    db_user: str = "pah_app"
    db_password: str = ""

    # Home Assistant: solo lectura. En fase 1 no se contacta sin autorización.
    ha_url: str = ""
    ha_token: str = ""
    ha_verify_tls: bool = True
    ha_entity_map: str = "config/entities.example.json"
    ha_poll_seconds: int = 60
    ha_history_chunk_hours: int = 24
    ha_backfill_days: int = 7
    ha_timeout_seconds: float = 10.0
    # La nube Kiosk es fuente secundaria explícita; desactivada por defecto.
    ha_kiosk_enabled: bool = False

    # Visitas (fase 3b): TTL de coordenadas crudas con purga diaria (T24)
    location_retention_days: int = 7

    # Meteorología (fase 4): coordenadas públicas de referencia (no domicilio)
    weather_lat: float = 37.3891
    weather_lon: float = -5.9845
    open_meteo_archive_url: str = "https://archive-api.open-meteo.com/v1/archive"
    weather_requery_days: int = 10
    # Fijar tras comprobar cobertura de variables (docs/weather.md); vacío =
    # modelo por defecto de la API, etiquetado como reanálisis sin especificar
    open_meteo_model: str = ""
    # AEMET: desactivado hasta clave y estación confirmadas por el usuario
    aemet_api_key: str = ""
    aemet_station_id: str = ""

    # OSM (fase 8): lookup Overpass para identificar locales en paradas
    osm_lookup_enabled: bool = False
    osm_overpass_url: str = "https://overpass-api.de/api/interpreter"
    osm_tile_url: str = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
    osm_user_agent: str = ""

    # Informes (fase 6): envío desactivado por defecto; habilitación en BD
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = True
    report_from: str = ""
    report_to: str = ""
    report_daily_local_time: str = "06:00"
    report_weekly_local_day: str = "mon"

    # IA opcional de narración (compatible OpenAI); apagada por defecto
    ai_enabled: bool = False
    ai_base_url: str = ""
    ai_model: str = ""
    ai_api_key: str = ""
    ai_timeout_seconds: float = 30.0

    log_level: str = "INFO"

    @property
    def sqlalchemy_url(self) -> str:
        """URL síncrona (psycopg) para Alembic y herramientas de línea de comandos."""
        return (
            f"postgresql+psycopg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    @property
    def sqlalchemy_async_url(self) -> str:
        """URL asíncrona para la API y el worker."""
        return self.sqlalchemy_url.replace("+psycopg", "+psycopg_async", 1)

    def sanitized_summary(self) -> dict:
        """Resumen de configuración sin secretos, para diagnósticos y logs."""
        return {
            "app_env": self.app_env,
            "app_timezone": self.app_timezone,
            "db_host": self.db_host,
            "db_port": self.db_port,
            "db_name": self.db_name,
            "db_user": self.db_user,
            "ha_url_set": bool(self.ha_url),
            "ha_token_set": bool(self.ha_token),
            "ha_verify_tls": self.ha_verify_tls,
            "ha_poll_seconds": self.ha_poll_seconds,
            "ha_backfill_days": self.ha_backfill_days,
            "ha_kiosk_enabled": self.ha_kiosk_enabled,
        }


@lru_cache
def get_settings() -> Settings:
    """Instancia única de ``Settings`` (inyectable y fácil de sustituir en tests)."""
    return Settings()
