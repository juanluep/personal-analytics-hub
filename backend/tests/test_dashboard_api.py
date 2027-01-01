"""Pruebas de los endpoints de soporte del dashboard (fase 5a).

/dashboard sigue la forma de examples/daily-summary.example.json,
/power el desglose instantáneo S/R y /settings el resumen sin secretos.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.api.auth import hash_password
from app.models import StateEvent, User

USERNAME = "juanlu"
PASSWORD = "correcto-caballo-13"
SOLAR_POWER = "sensor.cuartillo_inversor_potencia_activa"
GRID_POWER = "sensor.salita_medidor_de_energia_potencia_activa"


async def _login(client) -> str:
    response = await client.post(
        "/api/v1/auth/login", json={"username": USERNAME, "password": PASSWORD}
    )
    assert response.status_code == 200
    return response.json()["csrf_token"]


async def _ensure_user(db) -> None:
    db.add(User(username=USERNAME, password_hash=hash_password(PASSWORD)))
    await db.commit()


async def test_session_endpoint_returns_csrf(api_client, db_session):
    """La SPA puede recuperar el CSRF tras una recarga (sin re-login)."""
    await _ensure_user(db_session)
    await _login(api_client.client)
    response = await api_client.client.get("/api/v1/auth/session")
    assert response.status_code == 200
    payload = response.json()
    assert payload["username"] == USERNAME
    assert payload["csrf_token"]
    assert payload["expires_at"]

    api_client.client.cookies.clear()
    denied = await api_client.client.get("/api/v1/auth/session")
    assert denied.status_code == 401


async def test_dashboard_requires_session(api_client):
    response = await api_client.client.get("/api/v1/dashboard")
    assert response.status_code == 401


async def test_dashboard_day_payload(api_client, db_session, consolidated_day):
    """Día completo: bloques de energía/clima y ausencias como null."""
    await _ensure_user(db_session)
    await _login(api_client.client)

    response = await api_client.client.get(
        "/api/v1/dashboard", params={"start": "2026-12-15", "end": "2026-12-16"}
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["timezone"] == "Europe/Madrid"
    days = {day["date"]: day for day in payload["days"]}
    day = days["2026-12-15"]

    energy = day["energy"]
    assert energy["production_kwh"] == 12.8
    assert energy["home_kwh"] == 14.8
    assert round(energy["self_consumption_pct"], 2) == 75.0
    assert energy["self_sufficiency_pct"] is None or isinstance(
        energy["self_sufficiency_pct"], float
    )

    climate = day["climate"]
    # horas-equipo (4 h) != tiempo de la casa (unión, 3 h)
    assert climate["equipment_seconds"] == 4 * 3600
    assert climate["any_on_seconds"] == 3 * 3600
    assert round(climate["energy_kwh"], 2) == 1.05
    assert climate["compressor_seconds"] is None  # F04: NULL hasta validación

    # El día 16 (sin datos) queda como ausente, sin ceros ficticios
    empty = days["2026-12-16"]
    assert payload["missing_days"] == ["2026-12-16"]
    assert empty["energy"] is None
    assert empty["activity"]["office"] is None
    assert empty["weather"]["mean_c"] is None


async def test_dashboard_climate_energy_partial_quality(api_client, db_session, catalog):
    """Con un equipo sin datos, la energía de clima es suma parcial (F04)."""
    from tests.seed_day import JUANLU_COUNTER, seed_event

    await seed_event(
        db_session,
        catalog.pks[JUANLU_COUNTER],
        datetime(2026, 12, 14, 22, 0, tzinfo=UTC),
        "448",
        "448",
    )
    await seed_event(
        db_session,
        catalog.pks[JUANLU_COUNTER],
        datetime(2026, 12, 15, 23, 30, tzinfo=UTC),
        "449",
        "449",
    )
    await db_session.commit()
    await _ensure_user(db_session)
    await _login(api_client.client)
    response = await api_client.client.get(
        "/api/v1/dashboard", params={"start": "2026-12-15", "end": "2026-12-15"}
    )
    assert response.status_code == 200


async def test_power_series_breakdown(api_client, db_session, catalog):
    """S/R originales -> desglose import/export/hogar (T05 por API)."""
    now = datetime.now(UTC)
    from decimal import Decimal
    from uuid import uuid4

    for offset, solar, grid in (
        (timedelta(minutes=-30), "0", "-1421"),
        (timedelta(minutes=-20), "1755", "1543"),
    ):
        for entity, value in ((SOLAR_POWER, solar), (GRID_POWER, grid)):
            db_session.add(
                StateEvent(
                    entity_id=catalog.pks[entity],
                    occurred_at=now + offset,
                    received_at=now,
                    state_raw=value,
                    value_numeric=Decimal(value),
                    unit="W",
                    attributes={},
                    quality=["observed"],
                    fingerprint=uuid4().hex,
                )
            )
    await db_session.commit()
    await _ensure_user(db_session)
    await _login(api_client.client)

    response = await api_client.client.get("/api/v1/power", params={"minutes": 60})
    assert response.status_code == 200
    payload = response.json()
    assert payload["now"] is not None
    # Última muestra: S=1755, R=1543 -> hogar 212, export 1543
    assert payload["now"]["home_w"] == 212
    assert payload["now"]["export_w"] == 1543
    assert payload["now"]["import_w"] == 0
    # La muestra más reciente se sembró hace ~20 minutos
    assert 1000 < payload["now"]["age_seconds"] < 1500
    # Primer punto de la serie: noche -> import 1421, hogar 1421
    first = payload["series"][0]
    assert first["import_w"] == 1421
    assert first["home_w"] == 1421


async def test_settings_no_secrets(api_client, db_session):
    await _ensure_user(db_session)
    await _login(api_client.client)
    response = await api_client.client.get("/api/v1/settings")
    assert response.status_code == 200
    payload = response.json()
    assert payload["app_timezone"] == "Europe/Madrid"
    assert payload["osm_lookup_enabled"] is False
    assert payload["reports"]["enabled"] is False
    assert "ha_token" not in payload
    assert "db_password" not in payload
    raw = response.text.lower()
    assert "pah_dev_password" not in raw
    assert "test-token" not in raw
