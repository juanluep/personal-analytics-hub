"""Cliente AEMET OpenData (docs/weather.md) — desactivado sin clave/estación.

Contrato público del servicio (por validar con clave real):
1. ``GET /opendata/api/valores/climatologicos/diarios/datos/estacion/{id}``
   con ``api_key``; la respuesta JSON contiene ``datos`` y ``metadatos`` como
   URLs de descarga firmadas.
2. La URL de ``datos`` devuelve una lista de registros diarios con campos en
   texto: ``fecha`` (YYYY-MM-DD), ``tmed``/``tmax``/``tmin`` con coma decimal,
   ``prec`` (con ``Inap`` = inapreciable, <0,1 mm), ``sol`` en horas con coma
   decimal (se convierte a segundos) y valores vacíos como nulos.

La estación y la clave las confirma el usuario (docs: no inventar
identificadores); sin ambas, el cliente no se programa en ningún job.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

import httpx

from app.connectors.weather.errors import WeatherConnectorError, WeatherDataError
from app.connectors.weather.open_meteo import DailyWeather

INAPRECIBLE_TOKENS = ("inap", "ip", "acum")


def parse_spanish_decimal(value: object) -> Decimal | None:
    """Convierte '13,5' -> 13.5; vacío/no numérico -> None."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return Decimal(text.replace(",", "."))
    except InvalidOperation:
        return None


def parse_precipitation(value: object) -> Decimal | None:
    """Precipitación AEMET: 'Inap' (inapreciable) -> 0,0 bajo resolución."""
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in INAPRECIBLE_TOKENS:
        # Inapreciable: traza por debajo de la resolución diaria (0,1 mm).
        # Se registra como 0,0 observado, sin inventar cantidad.
        return Decimal("0.0")
    return parse_spanish_decimal(value)


def parse_sunshine_seconds(value: object) -> int | None:
    """Horas de sol AEMET ('9,8') -> segundos."""
    hours = parse_spanish_decimal(value)
    return int(hours * 3600) if hours is not None else None


def parse_aemet_records(records: list[dict]) -> list[DailyWeather]:
    """Convierte los registros diarios de AEMET en DailyWeather."""
    days: list[DailyWeather] = []
    for record in records:
        raw_date = record.get("fecha")
        if not raw_date:
            continue
        try:
            day = date.fromisoformat(str(raw_date))
        except ValueError:
            continue  # registro sin fecha válida: se omite sin inventar
        days.append(
            DailyWeather(
                local_date=day,
                mean_c=parse_spanish_decimal(record.get("tmed")),
                max_c=parse_spanish_decimal(record.get("tmax")),
                min_c=parse_spanish_decimal(record.get("tmin")),
                precipitation_mm=parse_precipitation(record.get("prec")),
                sunshine_seconds=parse_sunshine_seconds(record.get("sol")),
                # La observación diaria de AEMET no incluye radiación
                radiation_mj_m2=None,
                humidity_mean_pct=parse_spanish_decimal(record.get("hrMedia")),
            )
        )
    return days


@dataclass(frozen=True, slots=True)
class AemetResponse:
    days: list[DailyWeather]
    station_id: str


class AemetClient:
    """Consulta de climatología diaria por estación (dos pasos con descarga)."""

    def __init__(
        self,
        api_key: str,
        station_id: str,
        *,
        base_url: str = "https://opendata.aemet.es/opendata/api",
        timeout: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not api_key or not station_id:
            raise WeatherConnectorError(
                "WeatherConnectorError: AEMET requiere clave y estación confirmadas"
            )
        self._station_id = str(station_id)
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            transport=transport,
            headers={"api_key": api_key, "Accept": "application/json"},
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def fetch_daily(self, *, start: date, end: date) -> AemetResponse:
        """Registros diarios de la estación entre fechas (inclusive)."""
        if end < start:
            raise ValueError("end no puede ser anterior a start")
        path = (
            "/valores/climatologicos/diarios/datos/estacion/"
            f"{self._station_id}?fechaIniStr={start.isoformat()}T00:00:00UTC"
            f"&fechaFinStr={end.isoformat()}T23:59:59UTC"
        )
        try:
            index = await self._client.get(path)
        except httpx.HTTPError as exc:
            raise WeatherConnectorError(
                f"WeatherConnectorError: red o protocolo ({type(exc).__name__})"
            ) from exc
        if index.status_code == 429:
            raise WeatherConnectorError("WeatherConnectorError: límite de uso (429)")
        if index.status_code in (401, 403):
            raise WeatherConnectorError("WeatherConnectorError: clave rechazada")
        if index.status_code >= 400:
            raise WeatherConnectorError(f"WeatherConnectorError: estado HTTP {index.status_code}")
        data_url = (index.json() or {}).get("datos")
        if not data_url:
            raise WeatherDataError("WeatherDataError: respuesta sin URL de datos")
        try:
            data_response = await self._client.get(str(data_url))
        except httpx.HTTPError as exc:
            raise WeatherConnectorError(
                f"WeatherConnectorError: descarga de datos ({type(exc).__name__})"
            ) from exc
        if data_response.status_code >= 400:
            raise WeatherDataError(
                f"WeatherDataError: descarga con estado {data_response.status_code}"
            )
        records = data_response.json()
        if not isinstance(records, list):
            raise WeatherDataError("WeatherDataError: formato de datos inesperado")
        return AemetResponse(days=parse_aemet_records(records), station_id=self._station_id)


def default_requery_window(today: date, days: int) -> tuple[date, date]:
    """Ventana de reconsulta: últimos ``days`` días hasta ayer (docs)."""
    if days < 1:
        raise ValueError("days debe ser >= 1")
    end = today - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    return start, end
