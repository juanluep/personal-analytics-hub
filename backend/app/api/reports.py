"""API de informes (fase 6, docs/api.md): historial, detalle y vista previa.

- GET /api/v1/reports: historial por periodo.
- GET /api/v1/reports/{id}: informe guardado (html y texto).
- POST /api/v1/reports/preview: genera SIN enviar ni persistir.
- POST /api/v1/reports/{id}/send: envío explícito e idempotente;
  desactivado (403) hasta la prueba autorizada.
"""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_settings_dep, get_user_session, require_csrf
from app.api.exceptions import ApiError
from app.core.config import Settings
from app.models import Report, UserSession
from app.reports.renderer import render_report
from app.reports.service import (
    daily_period,
    generate_report,
    list_reports,
    send_report,
    weekly_period,
)

router = APIRouter(prefix="/api/v1", tags=["reports"])


def _report_payload(report: Report) -> dict:
    return {
        "id": report.id,
        "report_type": report.report_type,
        "period_start": report.period_start.isoformat(),
        "period_end_exclusive": report.period_end_exclusive.isoformat(),
        "revision": report.revision,
        "status": report.status,
        "message_id": report.message_id,
        "sent_at": report.sent_at.isoformat() if report.sent_at else None,
        "error": report.error,
        "method_version": report.method_version,
        "created_at": report.created_at.isoformat() if report.created_at else None,
    }


class PreviewRequest(BaseModel):
    report_type: str = Field(pattern="^(daily|weekly)$")
    day: date | None = None
    use_ai: bool | None = None


@router.get("/reports")
async def reports_history(
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    session: UserSession = Depends(get_user_session),
) -> dict:
    del session
    rows = await list_reports(db, limit=limit)
    return {"reports": [_report_payload(row) for row in rows]}


@router.get("/reports/{report_id}")
async def report_detail(
    report_id: int,
    db: AsyncSession = Depends(get_db),
    session: UserSession = Depends(get_user_session),
) -> dict:
    del session
    from sqlalchemy import select

    report = (await db.execute(select(Report).where(Report.id == report_id))).scalar_one_or_none()
    if report is None:
        raise ApiError(404, "not_found", "Informe no encontrado")
    return {**_report_payload(report), "html": report.html, "plain_text": report.plain_text}


@router.post("/reports/preview")
async def report_preview(
    payload: PreviewRequest,
    db: AsyncSession = Depends(get_db),
    session: UserSession = Depends(require_csrf),
    settings: Settings = Depends(get_settings_dep),
) -> dict:
    """Vista previa SIN envío ni persistencia (F09: preview sin envío)."""
    del session
    day = payload.day or (date.today() - timedelta(days=1))
    if payload.report_type == "daily":
        start, end_exclusive = daily_period(day)
    else:
        start, end_exclusive = weekly_period(day)
    rendered = await render_report(
        db,
        report_type=payload.report_type,
        period_start=start,
        period_end_exclusive=end_exclusive,
        timezone_name=settings.app_timezone,
    )
    return {
        "report_type": payload.report_type,
        "period_start": start.isoformat(),
        "period_end_exclusive": end_exclusive.isoformat(),
        "title": rendered["title"],
        "html": rendered["html"],
        "plain_text": rendered["plain_text"],
        "method_version": rendered["method_version"],
        "missing_days": rendered["summary"]["missing_days"],
    }


@router.post("/reports/generate")
async def report_generate(
    payload: PreviewRequest,
    db: AsyncSession = Depends(get_db),
    session: UserSession = Depends(require_csrf),
    settings: Settings = Depends(get_settings_dep),
) -> dict:
    """Genera y persiste el informe del periodo (sin enviar)."""
    del session
    day = payload.day or (date.today() - timedelta(days=1))
    if payload.report_type == "daily":
        start, end_exclusive = daily_period(day)
    else:
        start, end_exclusive = weekly_period(day)
    report = await generate_report(
        db,
        settings,
        report_type=payload.report_type,
        period_start=start,
        period_end_exclusive=end_exclusive,
        use_ai=payload.use_ai,
    )
    await db.commit()
    return _report_payload(report)


@router.post("/reports/{report_id}/send")
async def report_send(
    report_id: int,
    db: AsyncSession = Depends(get_db),
    session: UserSession = Depends(require_csrf),
    settings: Settings = Depends(get_settings_dep),
) -> dict:
    """Envío explícito: idempotente y desactivado hasta aprobación."""
    del session
    result = await send_report(db, settings, report_id)
    if result.get("error") == "not_found":
        raise ApiError(404, "not_found", "Informe no encontrado")
    if result.get("error") == "reports_disabled":
        # Por diseño: nada se envía sin la prueba autorizada (fase 6)
        raise ApiError(
            403,
            "reports_disabled",
            "El envío está desactivado hasta la prueba autorizada",
        )
    if result.get("error") == "smtp_not_configured":
        raise ApiError(
            422,
            "smtp_not_configured",
            "Falta SMTP o destinatario en la configuración",
        )
    return result
