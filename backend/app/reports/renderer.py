"""Renderizado de informes con Jinja2 (docs/dashboard.md, fase 6).

Determinista por defecto: plantillas ES accesibles, cifras tabulares,
ausencias como «—», sin coordenadas ni recorridos. La IA es opcional y su
párrafo solo se incluye si sus cifras coinciden con los agregados (T22).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.analytics.summary import build_days_summary

REPORTS_METHOD_VERSION = "pah-reports-1"
TEMPLATES_DIR = Path(__file__).parent / "templates"

_env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(enabled_extensions=("html",)),
    trim_blocks=True,
    lstrip_blocks=True,
)


def _fmt(value: float | int | None, decimals: int, unit: str = "") -> str:
    """Formato es-ES con coma decimal; ausencia como «—», nunca cero."""
    if value is None:
        return "—"
    text = f"{value:.{decimals}f}".replace(".", ",")
    return f"{text} {unit}".strip()


def _hours(seconds: int | None) -> str:
    if seconds is None:
        return "—"
    hours = seconds / 3600
    return _fmt(hours, 1, "h")


def _badge(quality: list[str]) -> str:
    if not quality or quality == ["missing"]:
        return "sin datos"
    if "invalid" in quality:
        return "inválido"
    if any(flag in quality for flag in ("partial", "provisional", "estimated")):
        return " · ".join(quality)
    return "correcto"


def _activity_label(office: bool | None, remote: bool | None) -> str:
    if office is None and remote is None:
        return "desconocido"
    parts = []
    if office:
        parts.append("oficina")
    if remote:
        parts.append("teletrabajo")
    return " + ".join(parts) if parts else "sin actividad observada"


def _day_view(day: dict) -> dict:
    energy = day.get("energy") or {}
    activity = day["activity"]
    weather = day["weather"]
    return {
        "date": day["date"],
        "activity": {
            **activity,
            "office_label": _activity_label(activity["office"], activity["remote_work"]),
            "pilates_label": (
                "—"
                if activity["pilates"] is None
                else (
                    f"{'sí' if activity['pilates'] else 'no'} ({activity['pilates_sessions'] or 0})"
                )
            ),
            "quality_badge": _badge(activity["quality"]),
        },
        "visits": day["visits"],
        "climate": {
            **day["climate"],
            "any_on_hours": _hours(day["climate"]["any_on_seconds"]),
            "energy_kwh_label": _fmt(day["climate"]["energy_kwh"], 2, "kWh"),
            "quality_badge": _badge(day["climate"]["quality"]),
        },
        "energy": {
            **energy,
            "production_kwh_label": _fmt(energy.get("production_kwh"), 2, "kWh"),
            "home_kwh_label": _fmt(energy.get("home_kwh"), 2, "kWh"),
            "import_kwh_label": _fmt(energy.get("import_kwh"), 2, "kWh"),
            "export_kwh_label": _fmt(energy.get("export_kwh"), 2, "kWh"),
            "self_consumption_pct_label": _fmt(energy.get("self_consumption_pct"), 2, "%"),
            "quality_badge": _badge(["derived", "partial"] if energy else ["missing"]),
        },
        "weather": {
            **weather,
            "mean_c_label": _fmt(weather.get("mean_c"), 1, "°C"),
            "source_label": weather.get("source") or "sin fuente",
        },
    }


def _weekly_totals(days: list[dict]) -> dict:
    """Ratios ponderados por totales, no medias simples (docs/functional.md)."""

    def total(key: str) -> float:
        return sum((day.get("energy") or {}).get(key) or 0.0 for day in days)

    production = total("production_kwh")
    total("import_kwh")
    exported = total("export_kwh")
    home = total("home_kwh")
    self_consumed = production - exported
    self_consumption_pct = (self_consumed / production * 100) if production > 0 else None
    self_sufficiency_pct = (self_consumed / home * 100) if home > 0 else None
    return {
        "production_kwh_label": _fmt(production, 2, "kWh"),
        "home_kwh_label": _fmt(home, 2, "kWh"),
        "self_consumption_pct_label": _fmt(self_consumption_pct, 2, "%"),
        "self_sufficiency_pct_label": _fmt(self_sufficiency_pct, 2, "%"),
        "office_days": sum(1 for day in days if day["activity"]["office"]),
        "remote_work_days": sum(1 for day in days if day["activity"]["remote_work"]),
        "pilates_sessions": sum(day["activity"]["pilates_sessions"] or 0 for day in days),
        "visits_confirmed": sum((day["visits"].get("confirmed") or 0) for day in days),
    }


async def render_report(
    db,  # type: ignore[no-untyped-def]
    *,
    report_type: str,
    period_start: date,
    period_end_exclusive: date,
    timezone_name: str,
    narration: str | None = None,
) -> dict:
    """Construye el payload de vista y renderiza HTML + texto plano."""
    if report_type not in ("daily", "weekly"):
        raise ValueError(f"tipo de informe no soportado: {report_type}")
    summary = await build_days_summary(
        db, period_start, period_end_exclusive - timedelta(days=1), timezone_name
    )
    days = [_day_view(day) for day in summary["days"]]
    generated_at = datetime.now(UTC).isoformat(timespec="minutes")
    title = (
        f"Informe diario · {period_start.isoformat()}"
        if report_type == "daily"
        else f"Informe semanal · {period_start.isoformat()} a "
        f"{(period_end_exclusive - timedelta(days=1)).isoformat()}"
    )
    context = {
        "title": title,
        "generated_at": generated_at,
        "days": days,
        "missing_days": summary["missing_days"],
        "method_version": REPORTS_METHOD_VERSION,
        "narration": narration,
    }
    if report_type == "weekly":
        context["totals"] = _weekly_totals(summary["days"])
    html = _env.get_template(f"{report_type}.html.j2").render(**context)
    plain = _env.get_template(f"{report_type}.txt.j2").render(**context)
    return {
        "summary": summary,
        "days_view": days,
        "html": html,
        "plain_text": plain,
        "title": title,
        "method_version": REPORTS_METHOD_VERSION,
    }
