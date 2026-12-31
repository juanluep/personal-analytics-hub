"""Movilidad integrada: ingesta GPS, paradas, bandeja y purga (T16-T17, T24)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.analytics.stops import detect_stops_for_day, purge_expired_location_data
from app.api.auth import hash_password
from app.models import DetectedStop, LocationSample, PlaceCorrection, Visit
from app.repositories.mobility import ensure_known_zones, insert_location_sample

TZ = ZoneInfo("Europe/Madrid")
DAY = date(2026, 12, 15)
START = datetime(2026, 12, 14, 23, 0, tzinfo=UTC)
END = datetime(2026, 12, 15, 23, 0, tzinfo=UTC)
CAFE_LAT, CAFE_LON = 37.3891, -5.9845  # punto sintético público

USERNAME = "juanlu"
PASSWORD = "correcto-caballo-13"


async def _seed_gps(
    db, source_id, minutes: float, lat: float, lon: float, accuracy=20.0, zones=()
) -> None:
    from app.ingestion.fingerprint import canonical_fingerprint

    await insert_location_sample(
        db,
        source_id=source_id,
        observed_at=START + timedelta(minutes=minutes),
        latitude=lat,
        longitude=lon,
        accuracy_m=accuracy,
        speed_mps=None,
        zone_keys=list(zones),
        quality=["observed"],
        fingerprint=canonical_fingerprint(
            "home_assistant",
            "tracker-test",
            START + timedelta(minutes=minutes),
            f"{lat:.6f},{lon:.6f}",
            {"accuracy": accuracy},
        ),
    )


async def _seed_cafe_visit(db, source_id) -> None:
    """15+ min de parada en el punto sintético del 'café'."""
    for minute in range(0, 18, 2):
        await _seed_gps(db, source_id, 600 + minute, CAFE_LAT, CAFE_LON)


async def test_gps_ingestion_and_stop_detection(catalog, db_session):
    """Ingresa GPS con huella idempotente y detecta la parada del café."""
    source_id = catalog.source.id
    await _seed_cafe_visit(db_session, source_id)
    await ensure_known_zones(db_session, [("zone.home", 100), ("zone.trabajo", 100)])
    await db_session.commit()

    counts = await detect_stops_for_day(db_session, DAY, TZ, start_utc=START, end_utc=END)
    assert counts["samples"] == 9
    assert counts["stops"] == 1
    assert counts["visits"] == 1

    visit = (await db_session.execute(select(Visit))).scalar_one()
    assert visit.status == "pending"
    assert visit.local_date == DAY
    assert visit.confidence == "medium"

    # Idempotente: repetir la detección no duplica paradas ni visitas
    await detect_stops_for_day(db_session, DAY, TZ, start_utc=START, end_utc=END)
    visits = list((await db_session.execute(select(Visit))).scalars())
    stops = list((await db_session.execute(select(DetectedStop))).scalars())
    assert len(visits) == 1
    assert len(stops) == 1


async def test_zone_exclusion_creates_no_visit(catalog, db_session):
    """En casa (zona fiable, buena precisión): parada excluida sin visita."""
    source_id = catalog.source.id
    await ensure_known_zones(db_session, [("zone.home", 100)])
    for minute in range(0, 20, 2):
        await _seed_gps(
            db_session,
            source_id,
            60 + minute,
            CAFE_LAT,
            CAFE_LON,
            accuracy=15.0,
            zones=("zone.home",),
        )
    await db_session.commit()

    counts = await detect_stops_for_day(db_session, DAY, TZ, start_utc=START, end_utc=END)
    assert counts["stops"] == 1
    assert counts["excluded_zones"] == 1
    assert counts["visits"] == 0


async def _login(client) -> str:
    response = await client.post(
        "/api/v1/auth/login", json={"username": USERNAME, "password": PASSWORD}
    )
    assert response.status_code == 200
    return response.json()["csrf_token"]


async def _ensure_user(db) -> None:
    from app.models import User

    db.add(User(username=USERNAME, password_hash=hash_password(PASSWORD)))
    await db.commit()


async def test_t17_manual_correction_to_new_place(api_client, db_session, catalog):
    """T17: crear local, confirmar visita y reconocerlo en la siguiente."""
    source_id = catalog.source.id
    await _seed_cafe_visit(db_session, source_id)
    await detect_stops_for_day(db_session, DAY, TZ, start_utc=START, end_utc=END)
    await _ensure_user(db_session)
    csrf = await _login(api_client.client)

    # Bandeja: visita pendiente sin candidatos (catálogo vacío)
    bandeja = await api_client.client.get(
        "/api/v1/visits", params={"status": "pending", "start": "2026-12-15", "end": "2026-12-15"}
    )
    assert bandeja.status_code == 200
    visits = bandeja.json()["visits"]
    assert len(visits) == 1
    assert visits[0]["status"] == "pending"
    assert visits[0]["candidates"] == []

    # PATCH exige sesión y CSRF
    denied = await api_client.client.patch(
        f"/api/v1/visits/{visits[0]['id']}", json={"status": "confirmed"}
    )
    assert denied.status_code in (401, 403)

    # T17: el usuario crea el local privado y confirma la visita en él
    created = await api_client.client.post(
        "/api/v1/places",
        json={
            "name": "Café de prueba",
            "category": "cafe",
            "latitude": CAFE_LAT + 0.0001,
            "longitude": CAFE_LON,
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert created.status_code == 200
    place_id = created.json()["id"]

    confirmed = await api_client.client.patch(
        f"/api/v1/visits/{visits[0]['id']}",
        json={"status": "confirmed", "place_id": place_id, "reason": "estuve ahí"},
        headers={"X-CSRF-Token": csrf},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "confirmed"
    assert confirmed.json()["place_id"] == place_id
    assert confirmed.json()["revision"] == 1

    # Revisión obsoleta -> 409 (T23)
    stale = await api_client.client.patch(
        f"/api/v1/visits/{visits[0]['id']}",
        json={"status": "discarded", "expected_revision": 0},
        headers={"X-CSRF-Token": csrf},
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "revision_conflict"

    # La corrección queda auditada sin sobrescribir historia
    corrections = list((await db_session.execute(select(PlaceCorrection))).scalars())
    assert len(corrections) == 1
    assert corrections[0].before["status"] == "pending"
    assert corrections[0].after["status"] == "confirmed"

    # T17 (parte 2): una parada posterior reconoce el local corregido.
    # Entre ambas estancias hubo desplazamiento breve (salida acreditada,
    # T15): sin ella el episodio se fusionaría en una sola visita.
    for minute in range(0, 10, 2):
        await _seed_gps(db_session, source_id, 900 + minute, 37.4000, -5.9700)
    for minute in range(0, 18, 2):
        await _seed_gps(db_session, source_id, 1200 + minute, CAFE_LAT, CAFE_LON)
    await db_session.commit()
    await detect_stops_for_day(db_session, DAY, TZ, start_utc=START, end_utc=END)

    bandeja2 = await api_client.client.get(
        "/api/v1/visits", params={"start": "2026-12-15", "end": "2026-12-15"}
    )
    all_visits = bandeja2.json()["visits"]
    # La primera está confirmada; la segunda reconoce el local corregido
    by_status = {visit["status"]: visit for visit in all_visits}
    assert set(by_status) >= {"confirmed", "probable"}
    second = by_status["probable"]
    candidates = second["candidates"]
    assert len(candidates) == 1
    assert candidates[0]["place_id"] == place_id
    assert candidates[0]["name"] == "Café de prueba"
    assert candidates[0]["score"] >= 0.85
    assert second["status"] == "probable"  # candidato único fuerte, sin confirmar


async def test_t24_purge_location_retention(api_client, db_session, catalog):
    """T24: GPS vencido se purga; parada sin confirmar pierde precisión."""
    from datetime import UTC as utc

    source_id = catalog.source.id
    now = datetime.now(utc)
    # Muestra reciente y muestra vencida (8 días)
    await insert_location_sample(
        db_session,
        source_id=source_id,
        observed_at=now - timedelta(hours=1),
        latitude=CAFE_LAT,
        longitude=CAFE_LON,
        accuracy_m=20.0,
        speed_mps=None,
        zone_keys=[],
        quality=["observed"],
        fingerprint="recente-1",
    )
    old_stop_start = now - timedelta(days=9)
    old_sample = None
    for minute in range(0, 18, 2):
        old_sample = await insert_location_sample(
            db_session,
            source_id=source_id,
            observed_at=old_stop_start + timedelta(minutes=minute),
            latitude=CAFE_LAT,
            longitude=CAFE_LON,
            accuracy_m=20.0,
            speed_mps=None,
            zone_keys=[],
            quality=["observed"],
            fingerprint=f"antigua-{minute}",
        )
    del old_sample
    await db_session.commit()

    day_old = old_stop_start.astimezone(TZ).date()
    start_old, end_old = _day_bounds(day_old)
    counts = await detect_stops_for_day(
        db_session, day_old, TZ, start_utc=start_old, end_utc=end_old
    )
    assert counts["stops"] == 1

    purged = await purge_expired_location_data(db_session, retention_days=7)
    assert purged["purged_samples"] == 9  # solo las antiguas
    remaining = list((await db_session.execute(select(LocationSample))).scalars())
    assert len(remaining) == 1  # la reciente se conserva

    # La parada antigua sin confirmar pierde la precisión, conserva duración
    stop = (await db_session.execute(select(DetectedStop))).scalar_one()
    assert stop.center_latitude is None
    assert stop.center_longitude is None
    assert stop.accuracy_m is None
    assert stop.ended_at is not None  # fecha y duración para revisión

    # La visita pendida sigue visible en la bandeja, ya sin punto
    await _ensure_user(db_session)
    await _login(api_client.client)
    bandeja = await api_client.client.get(
        "/api/v1/visits", params={"start": "2026-12-01", "end": "2026-12-31"}
    )
    assert bandeja.status_code == 200
    payload = bandeja.json()["visits"]
    assert len(payload) == 1
    assert payload[0]["approx_latitude"] is None  # precisión eliminada (T24)
    assert payload[0]["duration_seconds"] is not None


def _day_bounds(day: date) -> tuple[datetime, datetime]:
    from app.core.timeutil import local_day_bounds_utc

    return local_day_bounds_utc(day, TZ)


async def test_wrong_category_rejected(api_client, db_session, catalog):
    await _ensure_user(db_session)
    csrf = await _login(api_client.client)
    response = await api_client.client.post(
        "/api/v1/places",
        json={"name": "X", "category": "hospital"},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_category"
