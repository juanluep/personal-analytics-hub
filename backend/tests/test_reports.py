"""Informes (fase 6): generación, T21 (envío idempotente) y T22 (IA).

Todo con fixtures sintéticas: la BD de pruebas aislada, SMTP mockeado y IA
mockeada. El envío real queda desactivado hasta la prueba autorizada.
"""

from __future__ import annotations

from datetime import date, timedelta

import httpx
import pytest_asyncio
from sqlalchemy import select

from app.api.auth import hash_password
from app.models import Report, User
from app.reports.ai import validate_narration
from app.reports.renderer import render_report
from app.reports.service import daily_period, generate_report, send_report, weekly_period
from app.reports.smtp import SendResult

USERNAME = "juanlu"
PASSWORD = "correcto-caballo-13"
DAY = date(2026, 12, 15)


@pytest_asyncio.fixture
async def report_day(catalog, db_session):
    """Día sintético completo (energía T06 + clima + actividad)."""
    from tests.seed_day import seed_full_day

    await seed_full_day(db_session, catalog.pks)
    from zoneinfo import ZoneInfo

    from app.analytics.consolidate import DayConsolidator
    from app.analytics.keys import load_analytics_keys

    keys = load_analytics_keys("config/entities.example.json")
    consolidator = DayConsolidator(db_session, catalog.pks, keys, ZoneInfo("Europe/Madrid"))
    await consolidator.consolidate_day(DAY)
    return DAY


async def test_daily_report_renders_kpis_and_quality(report_day, db_session):
    """HTML con cifras es-ES, calidad y sin coordenadas."""
    from tests.conftest import make_test_settings

    make_test_settings()
    start, end = daily_period(report_day)
    rendered = await render_report(
        db_session,
        report_type="daily",
        period_start=start,
        period_end_exclusive=end,
        timezone_name="Europe/Madrid",
    )
    html = rendered["html"]
    assert "Personal Analytics Hub" in html
    assert "12,80 kWh" in html  # producción es-ES con coma
    assert "14,80 kWh" in html  # consumo
    assert "75,00 %" in html  # autoconsumo
    # Sin coordenadas ni recorridos (docs/dashboard.md)
    assert "37.38" not in html
    assert "latitude" not in html.lower()
    # Calidad visible como texto
    assert "derived" in html or "correcto" in html
    # Texto plano accesible
    assert "PERSONAL ANALYTICS HUB" in rendered["plain_text"]


async def test_report_generation_idempotent_by_revision(report_day, db_session):
    """Regenerar sube revisión sin duplicar filas ni reenviar (T20/T21)."""
    from tests.conftest import make_test_settings

    settings = make_test_settings()
    start, end = daily_period(report_day)
    first = await generate_report(
        db_session,
        settings,
        report_type="daily",
        period_start=start,
        period_end_exclusive=end,
    )
    assert first.revision == 0
    assert first.status == "generated"

    second = await generate_report(
        db_session,
        settings,
        report_type="daily",
        period_start=start,
        period_end_exclusive=end,
    )
    assert second.id == first.id
    assert second.revision == 1
    rows = list((await db_session.execute(select(Report))).scalars())
    assert len(rows) == 1


async def test_weekly_report_weighted_ratios(report_day, db_session):
    """Ratios ponderados por totales, no medias simples (docs/functional.md)."""
    from tests.conftest import make_test_settings

    make_test_settings()
    monday = report_day - timedelta(days=report_day.weekday())
    start, end = weekly_period(monday)
    rendered = await render_report(
        db_session,
        report_type="weekly",
        period_start=start,
        period_end_exclusive=end,
        timezone_name="Europe/Madrid",
    )
    html = rendered["html"]
    # Solo un día con datos: los totales del periodo coinciden con ese día
    assert "12,80 kWh" in html
    assert "75,00 %" in html  # autoconsumo ponderado


async def test_send_disabled_by_default(report_day, db_session):
    """T21: sin habilitación explícita, el envío se rechaza (403)."""
    from tests.conftest import make_test_settings

    settings = make_test_settings()
    start, end = daily_period(report_day)
    report = await generate_report(
        db_session,
        settings,
        report_type="daily",
        period_start=start,
        period_end_exclusive=end,
    )
    await db_session.commit()
    result = await send_report(db_session, settings, report.id)
    assert result == {"error": "reports_disabled"}


async def test_t21_send_idempotent_one_intent_per_period(report_day, db_session, monkeypatch):
    """T21: una intención de envío por periodo; segunda llamada no reenvía."""
    from app.reports import service as reports_service
    from tests.conftest import make_test_settings

    settings = make_test_settings(report_from="pah@test.local", report_to="juanlu@test.local")
    start, end = daily_period(report_day)
    report = await generate_report(
        db_session,
        settings,
        report_type="daily",
        period_start=start,
        period_end_exclusive=end,
    )
    await db_session.commit()

    # Habilitación explícita en BD (la prueba autorizada del usuario)
    await reports_service.set_setting(
        db_session,
        "reports",
        {"enabled": True, "daily_local_time": "06:00", "weekly_enabled": True},
    )
    await db_session.commit()

    send_calls = []

    async def fake_send(**kwargs):
        send_calls.append(kwargs)
        return SendResult(status="sent", message_id="<test@pah.local>", error=None)

    monkeypatch.setattr(reports_service, "send_report_email", fake_send)

    first = await send_report(db_session, settings, report.id)
    assert first["status"] == "sent"
    assert first["message_id"] == "<test@pah.local>"
    await db_session.refresh(report)
    assert report.status == "sent"

    second = await send_report(db_session, settings, report.id)
    assert second["already_sent"] is True
    assert len(send_calls) == 1  # sin reenvío automático


async def test_t21_uncertain_smtp_state(report_day, db_session, monkeypatch):
    """T21: error tras aceptar el mensaje -> estado incierto, revisable."""
    from app.reports import service as reports_service
    from tests.conftest import make_test_settings

    settings = make_test_settings(report_from="pah@test.local", report_to="juanlu@test.local")
    start, end = daily_period(report_day)
    report = await generate_report(
        db_session,
        settings,
        report_type="daily",
        period_start=start,
        period_end_exclusive=end,
    )
    await reports_service.set_setting(db_session, "reports", {"enabled": True})
    await db_session.commit()

    async def fake_send(**kwargs):
        return SendResult(status="uncertain", message_id=None, error="SMTP: timeout tras DATA")

    monkeypatch.setattr(reports_service, "send_report_email", fake_send)
    result = await send_report(db_session, settings, report.id)
    assert result["status"] == "uncertain"
    await db_session.refresh(report)
    assert report.status == "uncertain"
    assert "timeout" in (report.error or "")


# --- T22: IA opcional con verificación de cifras --------------------------------


def test_t22_narration_with_invented_number_is_rejected():
    """La IA no puede citar cifras que no estén en el agregado."""
    summary = {
        "days": [
            {
                "day": "2026-12-15",
                "activity": {"pilates_sessions": 1},
                "visits": {},
                "climate": {},
                "energy": {"production_kwh": 12.8, "home_kwh": 14.8},
                "weather": {"mean_c": 13.8},
            }
        ],
        "missing_days": [],
    }
    valid = "Día soleado con 12,8 kWh producidos y una temperatura media de 13,8 °C."
    assert validate_narration(valid, summary) is True

    hallucinated = "Día excelente: produjiste 99,9 kWh, un récord absoluto."
    assert validate_narration(hallucinated, summary) is False


async def test_t22_ai_timeout_falls_back_deterministic(report_day, db_session):
    """IA caída o lenta: el informe determinista se genera igualmente."""

    from tests.conftest import make_test_settings

    make_test_settings(ai_enabled=True, ai_base_url="http://ai.invalid", ai_model="m")

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("ia lenta")

    transport = httpx.MockTransport(handler)

    from app.analytics.summary import build_days_summary
    from app.reports.ai import narrate_with_ai

    summary = await build_days_summary(db_session, report_day, report_day, "Europe/Madrid")
    narration = await narrate_with_ai(
        base_url="http://ai.invalid",
        api_key="k",
        model="m",
        summary=summary,
        timeout_seconds=0.05,
        transport=transport,
    )
    assert narration is None  # fallback: informe determinista sin párrafo


async def test_t22_valid_narration_included_in_report(report_day, db_session, monkeypatch):
    """IA con cifras correctas: el párrafo se incluye en el informe."""
    from tests.conftest import make_test_settings

    settings = make_test_settings(ai_enabled=True, ai_base_url="http://ai.valid", ai_model="m")
    start, end = daily_period(report_day)

    async def fake_narrate(**kwargs):
        return "Día con 12,8 kWh de producción solar y consumo de 14,8 kWh."

    monkeypatch.setattr("app.reports.service.narrate_with_ai", fake_narrate)
    report = await generate_report(
        db_session,
        settings,
        report_type="daily",
        period_start=start,
        period_end_exclusive=end,
    )
    assert "12,8 kWh" in report.html
    assert "Día con" in report.html  # párrafo de IA presente


# --- API de informes ------------------------------------------------------------


async def _login(client) -> str:
    response = await client.post(
        "/api/v1/auth/login", json={"username": USERNAME, "password": PASSWORD}
    )
    assert response.status_code == 200
    return response.json()["csrf_token"]


async def _ensure_user(db) -> None:
    db.add(User(username=USERNAME, password_hash=hash_password(PASSWORD)))
    await db.commit()


async def test_reports_api_preview_and_history(api_client, db_session, report_day):
    """Preview sin persistir; historial con el informe generado."""
    await _ensure_user(db_session)
    csrf = await _login(api_client.client)

    preview = await api_client.client.post(
        "/api/v1/reports/preview",
        json={"report_type": "daily", "day": "2026-12-15"},
        headers={"X-CSRF-Token": csrf},
    )
    assert preview.status_code == 200
    payload = preview.json()
    assert "12,80 kWh" in payload["html"]

    # El preview no persiste
    rows = list((await db_session.execute(select(Report))).scalars())
    assert len(rows) == 0

    generated = await api_client.client.post(
        "/api/v1/reports/generate",
        json={"report_type": "daily", "day": "2026-12-15"},
        headers={"X-CSRF-Token": csrf},
    )
    assert generated.status_code == 200
    assert generated.json()["revision"] == 0

    history = await api_client.client.get("/api/v1/reports")
    assert history.status_code == 200
    reports = history.json()["reports"]
    assert len(reports) == 1
    assert reports[0]["report_type"] == "daily"

    detail = await api_client.client.get(f"/api/v1/reports/{reports[0]['id']}")
    assert detail.status_code == 200
    assert "12,80 kWh" in detail.json()["html"]

    # Envío desactivado por defecto (403)
    sent = await api_client.client.post(
        f"/api/v1/reports/{reports[0]['id']}/send",
        json={},
        headers={"X-CSRF-Token": csrf},
    )
    assert sent.status_code == 403
    assert sent.json()["code"] == "reports_disabled"


async def test_reports_api_requires_session(api_client):
    denied = await api_client.client.get("/api/v1/reports")
    assert denied.status_code == 401
    denied = await api_client.client.post("/api/v1/reports/preview", json={"report_type": "daily"})
    assert denied.status_code in (401, 403)
