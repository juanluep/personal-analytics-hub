"""API de energía y climatización (fase 2): autenticación, forma y ausencias.

Verifica que sin sesión no hay acceso, que los datos llegan con
unidad/calidad/cobertura/fuente y que los días sin datos se distinguen de
valores cero (docs/functional.md F04/F05, docs/api.md).
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import hash_password
from app.models import User

USERNAME = "juanlu"
PASSWORD = "correcto-caballo-13"


async def _login(client) -> None:
    response = await client.post(
        "/api/v1/auth/login", json={"username": USERNAME, "password": PASSWORD}
    )
    assert response.status_code == 200


async def _ensure_user(db: AsyncSession) -> None:
    db.add(User(username=USERNAME, password_hash=hash_password(PASSWORD)))
    await db.commit()


async def test_energy_requires_session(api_client):
    response = await api_client.client.get("/api/v1/energy")
    assert response.status_code == 401
    assert response.json()["code"] == "unauthenticated"


async def test_climate_requires_session(api_client):
    response = await api_client.client.get("/api/v1/climate")
    assert response.status_code == 401


async def test_energy_series_with_data(api_client, db_session, consolidated_day):
    await _ensure_user(db_session)
    await _login(api_client.client)

    response = await api_client.client.get(
        "/api/v1/energy", params={"start": "2026-12-15", "end": "2026-12-15"}
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["start"] == "2026-12-15"
    assert len(payload["days"]) == 1
    assert payload["missing_days"] == []

    metrics = {metric["key"]: metric for metric in payload["days"][0]["metrics"]}
    production = metrics["production_kwh"]
    assert production["value"] == 12.8
    assert production["unit"] == "kWh"
    assert production["quality"] == ["derived"]
    assert production["coverage"] == 1.0
    assert production["source"] == "huawei_local"
    assert metrics["self_consumption_pct"]["unit"] == "%"
    assert round(metrics["self_sufficiency_pct"]["value"], 2) == 64.86
    helper = metrics["helper_import_kwh"]
    assert helper["value"] == 5.19
    assert helper["source"] == "ha_helper"


async def test_energy_missing_day_is_not_zero(api_client, db_session, consolidated_day):
    await _ensure_user(db_session)
    await _login(api_client.client)

    response = await api_client.client.get(
        "/api/v1/energy", params={"start": "2026-12-14", "end": "2026-12-17"}
    )
    assert response.status_code == 200
    payload = response.json()
    assert len(payload["days"]) == 4
    # Los días sin consolidar se listan como ausentes, sin ceros ficticios
    assert payload["missing_days"] == ["2026-12-14", "2026-12-16", "2026-12-17"]
    assert payload["days"][0]["metrics"] == []


async def test_energy_rejects_invalid_range(api_client, db_session):
    await _ensure_user(db_session)
    await _login(api_client.client)
    response = await api_client.client.get(
        "/api/v1/energy", params={"start": "2026-12-17", "end": "2026-12-15"}
    )
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_range"


async def test_climate_series_with_data(api_client, db_session, consolidated_day):
    await _ensure_user(db_session)
    await _login(api_client.client)

    response = await api_client.client.get(
        "/api/v1/climate", params={"start": "2026-12-15", "end": "2026-12-15"}
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["timezone"] == "Europe/Madrid"
    day = payload["days"][0]
    equipments = {item["key"]: item for item in day["equipments"]}

    juanlu = equipments["juanlu"]
    assert juanlu["on_seconds"] == 7200
    assert juanlu["was_on"] is True
    assert round(juanlu["energy_kwh"], 2) == 1.0
    # T10: compresor NULL en la respuesta, no cero
    assert juanlu["compressor_seconds"] is None

    comedor = equipments["comedor"]
    assert comedor["was_on"] is None
    assert comedor["quality"] == ["missing"]

    # T09: tiempo de la casa = unión (3 h), no suma de horas-equipo (4 h)
    assert day["house_any_on_seconds"] == 3 * 3600
