"""Cliente del archivo histórico de Open-Meteo (docs/weather.md).

Reglas del proyecto:
- Coordenadas públicas de referencia (centro de Sevilla), nunca el domicilio.
- La respuesta devuelve la rejilla real usada por el modelo: se conserva como
  ``reference_key`` junto con la elevación.
- Los datos son de modelo/reanálisis: se etiquetan como tal, jamás como
  observación de estación (F06).
- Validación T19: longitudes de arrays paralelos, fechas dentro del rango
  pedido, nulos por campo (día parcial), sol en segundos.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import httpx

from app.connectors.weather.errors import WeatherConnectorError, WeatherDataError

DAILY_FIELDS = (
    "temperature_2m_mean",
    "temperature_2m_max",
    "temperature_2m_min",
    "precipitation_sum",
    "sunshine_duration",
    "shortwave_radiation_sum",
)


@dataclass(frozen=True, slots=True)
class DailyWeather:
    """Valores de un día; None = ausente (nunca cero)."""

    local_date: date
    mean_c: Decimal | None
    max_c: Decimal | None
    min_c: Decimal | None
    precipitation_mm: Decimal | None
    sunshine_seconds: int | None
    radiation_mj_m2: Decimal | None
    humidity_mean_pct: Decimal | None = None


@dataclass(frozen=True, slots=True)
class ArchiveResponse:
    """Respuesta validada con la rejilla real del modelo."""

    grid_latitude: float
    grid_longitude: float
    elevation_m: float | None
    days: list[DailyWeather]
    missing_dates: list[date]


def _to_decimal(value: object) -> Decimal | None:
    if value is None:
        return None
    try:
        parsed = Decimal(str(value))
    except Exception:
        return None
    return parsed if parsed.is_finite() else None


def _to_int_seconds(value: object) -> int | None:
    parsed = _to_decimal(value)
    return int(parsed) if parsed is not None else None


class OpenMeteoArchiveClient:
    """Consultas diarias al archivo (límites respetados: 10k/día gratuito)."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            transport=transport,
            headers={"User-Agent": "personal-analytics-hub/0.1 (personal use)"},
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def fetch_daily(
        self,
        *,
        start: date,
        end: date,
        latitude: float,
        longitude: float,
        timezone: str = "Europe/Madrid",
        model: str = "",
    ) -> ArchiveResponse:
        """Día a día entre ``start`` y ``end`` (inclusive)."""
        if end < start:
            raise ValueError("end no puede ser anterior a start")
        params: dict[str, str] = {
            "latitude": str(latitude),
            "longitude": str(longitude),
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "daily": ",".join(DAILY_FIELDS),
            "timezone": timezone,
        }
        if model:
            params["models"] = model
        try:
            response = await self._client.get("", params=params)
        except httpx.HTTPError as exc:
            raise WeatherConnectorError(
                f"WeatherConnectorError: red o protocolo ({type(exc).__name__})"
            ) from exc
        if response.status_code in (401, 403):
            raise WeatherConnectorError("WeatherConnectorError: credenciales rechazadas")
        if response.status_code == 429:
            raise WeatherConnectorError("WeatherConnectorError: límite de uso (429)")
        if response.status_code >= 500:
            raise WeatherConnectorError(
                f"WeatherConnectorError: estado HTTP {response.status_code}"
            )
        if response.status_code >= 400:
            raise WeatherConnectorError(
                f"WeatherConnectorError: petición inválida ({response.status_code})"
            )
        return parse_archive_response(response.json(), expected_start=start, expected_end=end)


def parse_archive_response(
    payload: dict,
    *,
    expected_start: date,
    expected_end: date,
) -> ArchiveResponse:
    """Valida la respuesta de arrays paralelos (T19) y la convierte.

    - Longitudes inconsistentes o fechas fuera de rango -> WeatherDataError
      (se rechaza la respuesta completa).
    - Fechas ausentes dentro del rango -> ``missing_dates`` (parcial).
    - Nulos por campo -> métrica None ese día (nunca cero artificial).
    """
    daily = payload.get("daily") or {}
    times = daily.get("time") or []
    if not times:
        raise WeatherDataError("WeatherDataError: respuesta sin serie diaria")

    arrays: dict[str, list] = {}
    for field in DAILY_FIELDS:
        values = daily.get(field)
        if values is None:
            # Campo no devuelto: se trata como ausente en todos los días
            arrays[field] = [None] * len(times)
        else:
            if len(values) != len(times):
                raise WeatherDataError(
                    "WeatherDataError: longitud inconsistente en "
                    f"{field} ({len(values)} != {len(times)})"
                )
            arrays[field] = values

    days: list[DailyWeather] = []
    missing: list[date] = []
    seen: set[date] = set()
    for index, raw_date in enumerate(times):
        try:
            day = date.fromisoformat(str(raw_date))
        except ValueError as exc:
            raise WeatherDataError("WeatherDataError: fecha no válida en la serie") from exc
        if not (expected_start <= day <= expected_end):
            raise WeatherDataError("WeatherDataError: fecha fuera del rango solicitado")
        seen.add(day)
        days.append(
            DailyWeather(
                local_date=day,
                mean_c=_to_decimal(arrays["temperature_2m_mean"][index]),
                max_c=_to_decimal(arrays["temperature_2m_max"][index]),
                min_c=_to_decimal(arrays["temperature_2m_min"][index]),
                precipitation_mm=_to_decimal(arrays["precipitation_sum"][index]),
                sunshine_seconds=_to_int_seconds(arrays["sunshine_duration"][index]),
                radiation_mj_m2=_to_decimal(arrays["shortwave_radiation_sum"][index]),
            )
        )

    expected = set()
    cursor = expected_start
    while cursor <= expected_end:
        expected.add(cursor)
        from datetime import timedelta

        cursor += timedelta(days=1)
    missing = sorted(expected - seen)

    grid_latitude = payload.get("latitude")
    grid_longitude = payload.get("longitude")
    if grid_latitude is None or grid_longitude is None:
        raise WeatherDataError("WeatherDataError: respuesta sin rejilla del modelo")
    return ArchiveResponse(
        grid_latitude=float(grid_latitude),
        grid_longitude=float(grid_longitude),
        elevation_m=payload.get("elevation"),
        days=days,
        missing_dates=missing,
    )
