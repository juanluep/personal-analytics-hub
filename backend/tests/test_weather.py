"""Meteorología (fase 4): T19 validación de datos y T20 procedencia.

Fixtures sintéticas: rejilla pública de Open-Meteo y estación ficticia con
formato AEMET; sin claves ni coordenadas personales.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import select

from app.analytics.weather import sync_aemet, sync_open_meteo
from app.api.auth import hash_password
from app.connectors.weather.aemet import (
    AemetClient,
    parse_precipitation,
    parse_spanish_decimal,
    parse_sunshine_seconds,
)
from app.connectors.weather.errors import WeatherDataError
from app.connectors.weather.open_meteo import (
    DAILY_FIELDS,
    OpenMeteoArchiveClient,
    parse_archive_response,
)
from app.models import User, WeatherDaily
from tests.conftest import make_test_settings

USERNAME = "juanlu"
PASSWORD = "correcto-caballo-13"

GRID_LAT, GRID_LON = 37.363796, -5.976074  # rejilla real documentada en docs
START, END = date(2026, 12, 20), date(2026, 12, 22)


def _archive_payload(times: list[str], **overrides) -> dict:
    daily = {"time": times}
    values = {
        "temperature_2m_mean": ["13.8", "11.2", "12.5"],
        "temperature_2m_max": ["18.0", "15.1", "16.4"],
        "temperature_2m_min": ["8.2", "6.9", "7.4"],
        "precipitation_sum": ["0.0", "1.4", "0.2"],
        "sunshine_duration": ["32400", "18000", "28800"],
        "shortwave_radiation_sum": ["8.1", "5.4", "7.0"],
    }
    values.update(overrides)
    for field in DAILY_FIELDS:
        if field in values:
            daily[field] = values[field][: len(times)]
    return {
        "latitude": GRID_LAT,
        "longitude": GRID_LON,
        "elevation": 18.0,
        "daily": daily,
    }


def test_t19_parses_parallel_arrays_with_grid():
    """Arrays paralelos válidos: días completos y rejilla conservada."""
    payload = _archive_payload(["2026-12-20", "2026-12-21", "2026-12-22"])
    response = parse_archive_response(payload, expected_start=START, expected_end=END)
    assert len(response.days) == 3
    assert response.missing_dates == []
    first = response.days[0]
    assert first.mean_c == Decimal("13.8")
    assert first.sunshine_seconds == 32400  # segundos; horas solo en UI
    assert first.radiation_mj_m2 == Decimal("8.1")
    assert response.grid_latitude == GRID_LAT
    assert response.grid_longitude == GRID_LON


def test_t19_inconsistent_lengths_reject_whole_response():
    """Longitudes de arrays distintas: se rechaza la respuesta completa."""
    payload = _archive_payload(
        ["2026-12-20", "2026-12-21", "2026-12-22"],
        temperature_2m_mean=["13.8", "11.2"],  # más corta
    )
    with pytest.raises(WeatherDataError):
        parse_archive_response(payload, expected_start=START, expected_end=END)


def test_t19_null_values_yield_partial_day_not_zero():
    """Nulos por campo: métrica None ese día, nunca cero artificial."""
    payload = _archive_payload(
        ["2026-12-20", "2026-12-21", "2026-12-22"],
        precipitation_sum=[None, "1.4", "0.2"],
        temperature_2m_mean=[None, None, None],
    )
    response = parse_archive_response(payload, expected_start=START, expected_end=END)
    first = response.days[0]
    assert first.precipitation_mm is None
    assert first.mean_c is None
    assert first.max_c is not None  # el resto de métricas del día se conserva


def test_t19_date_outside_requested_range_rejects():
    payload = _archive_payload(["2026-12-19", "2026-12-20", "2026-12-21"])
    with pytest.raises(WeatherDataError):
        parse_archive_response(payload, expected_start=START, expected_end=END)


def test_t19_missing_dates_within_range_are_reported():
    """Fechas ausentes dentro del rango: parcial con lista de ausentes."""
    payload = _archive_payload(["2026-12-20", "2026-12-22"])  # falta el 21
    response = parse_archive_response(payload, expected_start=START, expected_end=END)
    assert response.missing_dates == [date(2026, 12, 21)]


def test_sunshine_seconds_to_hours_conversion_only_in_api():
    """El almacenamiento es en segundos; la conversión /3600 es de UI."""
    payload = _archive_payload(["2026-12-20", "2026-12-21", "2026-12-22"])
    response = parse_archive_response(payload, expected_start=START, expected_end=END)
    assert response.days[0].sunshine_seconds == 32400
    assert response.days[0].sunshine_seconds / 3600 == 9.0


# --- AEMET: formato español ----------------------------------------------


def test_aemet_spanish_decimal_parsing():
    assert parse_spanish_decimal("13,5") == Decimal("13.5")
    assert parse_spanish_decimal("") is None
    assert parse_spanish_decimal(None) is None
    assert parse_spanish_decimal("Varias") is None


def test_aemet_inappreciable_precipitation_is_zero_observed():
    """'Inap' = inapreciable (<0,1 mm): 0,0 bajo la resolución, sin inventar."""
    assert parse_precipitation("Inap") == Decimal("0.0")
    assert parse_precipitation("0,4") == Decimal("0.4")


def test_aemet_sunshine_hours_to_seconds():
    assert parse_sunshine_seconds("9,8") == 35280
    assert parse_sunshine_seconds("") is None


def _aemet_transport(records: list[dict]) -> httpx.MockTransport:
    data_url = "https://opendata.fake/datos/xyz"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("estacion/SE1234"):
            if "api_key" not in request.headers:
                return httpx.Response(401)
            return httpx.Response(200, json={"datos": data_url, "metadatos": ""})
        if str(request.url) == data_url:
            return httpx.Response(200, json=records)
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def _aemet_records() -> list[dict]:
    return [
        {
            "fecha": "2026-12-20",
            "tmed": "13,5",
            "tmax": "18,2",
            "tmin": "8,9",
            "prec": "Inap",
            "sol": "9,8",
        },
        {
            "fecha": "2026-12-21",
            "tmed": "11,0",
            "tmax": "15,0",
            "tmin": "6,5",
            "prec": "1,4",
            "sol": "",
        },
    ]


# --- Integración: T20 observación tras reanálisis -------------------------


def _settings():
    return make_test_settings(
        weather_lat=37.3891,
        weather_lon=-5.9845,
        weather_requery_days=3,
        open_meteo_model="era5_land",
        aemet_api_key="",
        aemet_station_id="",
    )


@pytest_asyncio.fixture
async def weather_days(catalog, db_session):
    """Tres días de reanálisis ya sincronizados contra un mock de Open-Meteo."""
    payload = _archive_payload(["2026-12-20", "2026-12-21", "2026-12-22"])
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
    client = OpenMeteoArchiveClient("https://archive.invalid", transport=transport)
    settings = _settings()
    counts = await sync_open_meteo(db_session, settings, client, today=date(2026, 12, 23))
    await client.aclose()
    assert counts["inserted"] == 3
    return settings


async def test_t20_aemet_arrives_after_reanalysis(catalog, db_session, weather_days):
    """La observación se añade sin borrar el reanálisis; revisión al cambiar."""
    settings = weather_days
    assert settings.aemet_api_key == ""  # sin clave: el job la omite
    assert await sync_aemet(db_session, settings, today=date(2026, 12, 23)) is None

    # Configuramos AEMET con estación ficticia y mock del contrato público
    settings = _settings()
    settings.aemet_api_key = "clave-ficticia"
    settings.aemet_station_id = "SE1234"
    client = AemetClient(
        "clave-ficticia",
        "SE1234",
        base_url="https://opendata.invalid",
        transport=_aemet_transport(_aemet_records()),
    )
    counts = await sync_aemet(db_session, settings, today=date(2026, 12, 23), client=client)
    await client.aclose()
    assert counts["inserted"] == 2

    rows = list((await db_session.execute(select(WeatherDaily))).scalars())
    by_dataset: dict[str, list[WeatherDaily]] = {}
    for row in rows:
        by_dataset.setdefault(row.dataset, []).append(row)
    assert len(by_dataset["era5_land"]) == 3  # reanálisis intacto
    observations = by_dataset["station_observation"]
    assert len(observations) == 2
    day20 = next(row for row in observations if row.local_date == date(2026, 12, 20))
    assert float(day20.mean_c) == 13.5
    assert float(day20.precipitation_mm) == 0.0  # Inap -> 0,0 observado
    assert day20.sunshine_seconds == 35280
    assert "observed" in day20.quality
    # El reanálisis del mismo día sigue existiendo (procedencia conservada)
    reanalysis = [
        row
        for row in rows
        if row.local_date == date(2026, 12, 20) and row.dataset != "station_observation"
    ]
    assert len(reanalysis) == 1

    # Re-fetch idéntico: sin cambios no sube la revisión (T20 estable)
    client = AemetClient(
        "clave-ficticia",
        "SE1234",
        base_url="https://opendata.invalid",
        transport=_aemet_transport(_aemet_records()),
    )
    second = await sync_aemet(db_session, settings, today=date(2026, 12, 23), client=client)
    await client.aclose()
    assert second["updated"] == 0 and second["unchanged"] == 2


async def test_weather_api_prefers_observation_with_provenance(
    api_client, db_session, weather_days
):
    db_session.add(User(username=USERNAME, password_hash=hash_password(PASSWORD)))
    await db_session.commit()
    api_client.client.cookies.clear()

    # Sin sesión no hay acceso a la serie meteorológica
    denied = await api_client.client.get("/api/v1/weather")
    assert denied.status_code == 401

    response = await api_client.client.post(
        "/api/v1/auth/login", json={"username": USERNAME, "password": PASSWORD}
    )
    assert response.status_code == 200

    series = await api_client.client.get(
        "/api/v1/weather", params={"start": "2026-12-20", "end": "2026-12-23"}
    )
    assert series.status_code == 200
    payload = series.json()
    days = {day["date"]: day for day in payload["days"]}
    # Día 20 solo reanálisis: fuente etiquetada, nunca presentada como estación
    day20 = days["2026-12-20"]
    assert day20["weather"]["dataset"] != "station_observation"
    assert "estimated" in day20["weather"]["quality"]
    assert day20["weather"]["sunshine_hours"] == 9.0  # 32400 s -> 9 h
    # Día 23 sin datos: ausente, sin ceros
    assert days["2026-12-23"]["weather"] is None
    assert "2026-12-23" in payload["missing_days"]
