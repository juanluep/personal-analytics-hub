"""Servicio de informes: generación idempotente y envío explícito (fase 6).

- Generar crea/actualiza la fila por (tipo, periodo): regenerar sube
  ``revision`` y conserva el historial de envíos sin reenviar (T20/T21).
- El envío es explícito y único por periodo; está desactivado por defecto
  hasta la prueba autorizada (docs/roadmap.md fase 6).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models import AppSetting, Report
from app.reports.ai import narrate_with_ai, validate_narration
from app.reports.renderer import REPORTS_METHOD_VERSION, render_report
from app.reports.smtp import send_report_email

DEFAULT_DAILY_LOCAL_TIME = "06:00"


async def get_setting(db: AsyncSession, key: str) -> dict | None:
    row = (await db.execute(select(AppSetting).where(AppSetting.key == key))).scalar_one_or_none()
    return row.value if row else None


async def set_setting(db: AsyncSession, key: str, value: dict) -> None:
    row = (await db.execute(select(AppSetting).where(AppSetting.key == key))).scalar_one_or_none()
    if row is None:
        db.add(AppSetting(key=key, value=value))
    else:
        row.value = value
        row.updated_at = datetime.now(UTC)
    await db.flush()


async def reports_enabled(db: AsyncSession) -> bool:
    value = await get_setting(db, "reports")
    if isinstance(value, dict):
        return bool(value.get("enabled", False))
    return False


async def generate_report(
    db: AsyncSession,
    settings: Settings,
    *,
    report_type: str,
    period_start: date,
    period_end_exclusive: date,
    use_ai: bool | None = None,
) -> Report:
    """Genera (o regenera) el informe del periodo. Idempotente por revisión."""
    ZoneInfo(settings.app_timezone)
    existing = (
        await db.execute(
            select(Report).where(
                Report.report_type == report_type,
                Report.period_start == period_start,
            )
        )
    ).scalar_one_or_none()

    narration = None
    if use_ai if use_ai is not None else settings.ai_enabled:
        # IA opcional: solo agregados, sin PII; fallback determinista (T22)
        from app.analytics.summary import build_days_summary

        summary_for_ai = await build_days_summary(
            db, period_start, period_end_exclusive - timedelta(days=1), settings.app_timezone
        )
        candidate = await narrate_with_ai(
            base_url=settings.ai_base_url,
            api_key=settings.ai_api_key,
            model=settings.ai_model,
            summary=summary_for_ai,
            timeout_seconds=settings.ai_timeout_seconds,
        )
        if candidate and validate_narration(candidate, summary_for_ai):
            narration = candidate

    rendered = await render_report(
        db,
        report_type=report_type,
        period_start=period_start,
        period_end_exclusive=period_end_exclusive,
        timezone_name=settings.app_timezone,
        narration=narration,
    )

    if existing is None:
        report = Report(
            report_type=report_type,
            period_start=period_start,
            period_end_exclusive=period_end_exclusive,
            revision=0,
            data_snapshot=rendered["summary"],
            html=rendered["html"],
            plain_text=rendered["plain_text"],
            status="generated",
            method_version=REPORTS_METHOD_VERSION,
        )
        db.add(report)
        await db.flush()
        return report

    # Regeneración: revisión +1, nunca reenvío automático (T20/T21)
    existing.data_snapshot = rendered["summary"]
    existing.html = rendered["html"]
    existing.plain_text = rendered["plain_text"]
    existing.method_version = REPORTS_METHOD_VERSION
    existing.revision += 1
    if existing.status != "sent":
        existing.status = "generated"
    await db.flush()
    return existing


async def send_report(db: AsyncSession, settings: Settings, report_id: int) -> dict:
    """Envío explícito: una intención por periodo; desactivado por defecto."""
    report = (await db.execute(select(Report).where(Report.id == report_id))).scalar_one_or_none()
    if report is None:
        return {"error": "not_found"}

    if not await reports_enabled(db):
        return {"error": "reports_disabled"}

    if report.status == "sent":
        # Idempotencia: ya entregado; sin reenvío automático (T21)
        return {"status": "sent", "message_id": report.message_id, "already_sent": True}

    if not settings.report_from or not settings.report_to:
        return {"error": "smtp_not_configured"}

    result = await send_report_email(
        host=settings.smtp_host,
        port=settings.smtp_port,
        user=settings.smtp_user,
        password=settings.smtp_password,
        starttls=settings.smtp_starttls,
        sender=settings.report_from,
        recipient=settings.report_to,
        subject=f"PAH · {report.report_type} · {report.period_start.isoformat()}",
        html=report.html,
        plain_text=report.plain_text,
    )
    report.status = result.status
    report.error = result.error
    if result.status == "sent":
        report.message_id = result.message_id
        report.sent_at = datetime.now(UTC)
    await db.commit()
    return {"status": result.status, "message_id": result.message_id, "error": result.error}


async def list_reports(db: AsyncSession, *, limit: int = 50) -> list[Report]:
    stmt = select(Report).order_by(desc(Report.period_start)).limit(limit)
    return list((await db.execute(stmt)).scalars())


def daily_period(day: date) -> tuple[date, date]:
    """Periodo diario: [día, día+1)."""
    return day, day + timedelta(days=1)


def weekly_period(any_day: date) -> tuple[date, date]:
    """Periodo semanal ISO (lunes a domingo) que contiene ``any_day``."""
    monday = any_day - timedelta(days=any_day.weekday())
    return monday, monday + timedelta(days=7)
