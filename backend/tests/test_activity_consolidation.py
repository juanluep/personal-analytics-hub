"""Consolidación de actividad y API (fase 3a): T11-T13 + corrección manual.

Incluye el 409 por revisión obsoleta, que completa T23 (docs/api.md).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select

from app.analytics.consolidate import DayConsolidator
from app.analytics.keys import load_analytics_keys
from app.api.auth import hash_password
from app.models import ActivityDaily, AuditEvent, PilatesSession, User
from tests.conftest import MAP_PATH
from tests.seed_day import seed_event

CONSOLIDATED_DAY = date(2026, 12, 15)
START = datetime(2026, 12, 14, 23, 0, tzinfo=UTC)
END = datetime(2026, 12, 15, 23, 0, tzinfo=UTC)

OFFICE_SENSOR = "binary_sensor.juanlu_en_oficina"
PILATES_SENSOR = "binary_sensor.juanlu_en_pilates"
REMOTE_NOW = "binary_sensor.juanlu_teletrabajando"
REMOTE_TODAY = "input_boolean.juanlu_teletrabajo_hoy"

USERNAME = "juanlu"
PASSWORD = "correcto-caballo-13"


async def _consolidator(catalog, db_session) -> DayConsolidator:
    from zoneinfo import ZoneInfo

    keys = load_analytics_keys(str(MAP_PATH))
    return DayConsolidator(db_session, catalog.pks, keys, ZoneInfo("Europe/Madrid"))


async def _seed_activity_day(db, pks, *, office_on=True, remote_on=True, flag=True) -> None:
    """Día 15/12 con presencia, Pilates y señales de teletrabajo."""
    if office_on:
        await seed_event(db, pks[OFFICE_SENSOR], START + timedelta(hours=1), "on")
        await seed_event(db, pks[OFFICE_SENSOR], START + timedelta(hours=3), "off")
    await seed_event(db, pks[OFFICE_SENSOR], END + timedelta(hours=1), "off")

    await seed_event(db, pks[PILATES_SENSOR], START + timedelta(hours=5), "on")
    await seed_event(db, pks[PILATES_SENSOR], START + timedelta(hours=5.5), "off")
    await seed_event(db, pks[PILATES_SENSOR], END + timedelta(hours=1), "off")

    if remote_on:
        await seed_event(db, pks[REMOTE_NOW], START + timedelta(hours=2), "on")
        await seed_event(db, pks[REMOTE_NOW], START + timedelta(hours=6), "off")
    await seed_event(db, pks[REMOTE_NOW], END + timedelta(hours=1), "off")
    if flag:
        await seed_event(db, pks[REMOTE_TODAY], START + timedelta(hours=1), "on")
    await db.commit()


async def test_consolidation_activity_hybrid_day(catalog, db_session):
    """T13 extremo a extremo: oficina + teletrabajo el mismo día, híbrido."""
    await _seed_activity_day(db_session, catalog.pks)
    consolidator = await _consolidator(catalog, db_session)
    counts = await consolidator.consolidate_day(CONSOLIDATED_DAY)

    row = (
        await db_session.execute(
            select(ActivityDaily).where(ActivityDaily.local_date == CONSOLIDATED_DAY)
        )
    ).scalar_one()
    assert row.office is True  # 2 h en Trabajo >= 60 min
    assert row.remote_work is True  # señal validada presente
    assert row.pilates is True
    assert row.pilates_sessions == 1  # estancia de 30 min exactos
    assert row.manual_override is False
    assert counts["office"] is True
    assert counts["remote_work"] is True

    sessions = list(
        (
            await db_session.execute(
                select(PilatesSession).where(PilatesSession.local_date == CONSOLIDATED_DAY)
            )
        ).scalars()
    )
    assert len(sessions) == 1
    assert (sessions[0].ended_at - sessions[0].started_at).total_seconds() == 30 * 60


async def test_consolidation_no_evidence_is_unknown(catalog, db_session):
    """Sin señales: todo desconocido, nunca falso ni cero."""
    consolidator = await _consolidator(catalog, db_session)
    await consolidator.consolidate_day(CONSOLIDATED_DAY)
    row = (
        await db_session.execute(
            select(ActivityDaily).where(ActivityDaily.local_date == CONSOLIDATED_DAY)
        )
    ).scalar_one()
    assert row.office is None
    assert row.remote_work is None
    assert row.pilates is None
    assert row.pilates_sessions is None
    assert "partial" in row.quality or "missing" in row.quality


async def test_consolidation_preserves_manual_override(catalog, db_session):
    """F11: lo manual se conserva al recalcular."""
    await _seed_activity_day(db_session, catalog.pks)
    consolidator = await _consolidator(catalog, db_session)
    await consolidator.consolidate_day(CONSOLIDATED_DAY)

    row = (
        await db_session.execute(
            select(ActivityDaily).where(ActivityDaily.local_date == CONSOLIDATED_DAY)
        )
    ).scalar_one()
    row.office = False  # corrección manual del usuario
    row.manual_override = True
    await db_session.commit()

    report = await consolidator.consolidate_day(CONSOLIDATED_DAY)
    assert report["activity"] == "manual_preserved"
    await db_session.refresh(row)
    assert row.office is False  # el cálculo no lo sobrescribe
    assert row.manual_override is True


async def _login(client) -> str:
    response = await client.post(
        "/api/v1/auth/login", json={"username": USERNAME, "password": PASSWORD}
    )
    assert response.status_code == 200
    return response.json()["csrf_token"]


async def _ensure_user(db) -> None:
    db.add(User(username=USERNAME, password_hash=hash_password(PASSWORD)))
    await db.commit()


async def test_activity_api_requires_session(api_client):
    response = await api_client.client.get("/api/v1/activity")
    assert response.status_code == 401
    response = await api_client.client.patch("/api/v1/activity/2026-12-15", json={"office": True})
    assert response.status_code in (401, 403)


async def test_activity_api_series_and_patch_flow(
    api_client, db_session, catalog, consolidated_day
):
    await _ensure_user(db_session)
    csrf = await _login(api_client.client)

    series = await api_client.client.get(
        "/api/v1/activity", params={"start": "2026-12-14", "end": "2026-12-16"}
    )
    assert series.status_code == 200
    payload = series.json()
    days = {day["date"]: day for day in payload["days"]}
    # 14 y 16 sin datos: desconocido, listados como ausentes
    assert payload["missing_days"] == ["2026-12-14", "2026-12-16"]
    assert days["2026-12-14"]["office"] is None
    assert days["2026-12-14"]["quality"] == ["missing"]

    # Corrección manual: PATCH exige CSRF y devuelve la revisión
    patch = await api_client.client.patch(
        "/api/v1/activity/2026-12-14",
        json={"office": True, "remote_work": True, "reason": "fui un rato"},
        headers={"X-CSRF-Token": csrf},
    )
    assert patch.status_code == 200
    body = patch.json()
    assert body["office"] is True
    assert body["manual_override"] is True
    assert body["revision"] == 1

    # T23 completo: revisión obsoleta -> 409 con la revisión vigente
    stale = await api_client.client.patch(
        "/api/v1/activity/2026-12-14",
        json={"office": False, "expected_revision": 0},
        headers={"X-CSRF-Token": csrf},
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "revision_conflict"
    assert stale.json()["details"]["current_revision"] == 1

    # La corrección queda auditada
    audits = list(
        (
            await db_session.execute(
                select(AuditEvent).where(
                    AuditEvent.object_type == "activity_daily",
                    AuditEvent.object_id == "2026-12-14",
                )
            )
        ).scalars()
    )
    assert len(audits) == 1
    assert audits[0].action == "activity_manual_patch"
    assert audits[0].details["after"]["office"] is True

    # PATCH sin campos: 422
    empty = await api_client.client.patch(
        "/api/v1/activity/2026-12-14", json={}, headers={"X-CSRF-Token": csrf}
    )
    assert empty.status_code == 422
