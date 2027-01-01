"""Narración opcional por IA con verificación de cifras (T22, docs/dashboard.md).

- Recibe SOLO el JSON agregado: sin nombres de lugares, coordenadas, emails
  ni identificadores HA. Instrucción explícita de no inventar métricas.
- El párrafo devuelto se valida: toda cifra que mencione debe existir en
  los agregados; si no, se rechaza y se usa el informe determinista.
- Proveedor compatible OpenAI (OpenRouter, Gemini vía endpoint compatible),
  configurable y apagado por defecto.
"""

from __future__ import annotations

import json
import re

import httpx


def extract_numbers(text: str) -> list[str]:
    """Cifras (con coma o punto decimal) que aparecen en un texto."""
    return re.findall(r"\d+(?:[.,]\d+)?", text)


def _allowed_numbers(summary: dict) -> set[str]:
    """Cifras legítimas del agregado, en ambos formatos decimal."""
    allowed: set[str] = set()
    for day in summary["days"]:
        energy = day.get("energy") or {}
        activity = day["activity"]
        blocks = [
            energy.get("production_kwh"),
            energy.get("home_kwh"),
            energy.get("import_kwh"),
            energy.get("export_kwh"),
            energy.get("self_consumed_kwh"),
            energy.get("self_consumption_pct"),
            energy.get("self_sufficiency_pct"),
            day["weather"].get("mean_c"),
            day["climate"].get("energy_kwh"),
        ]
        blocks.append(activity.get("pilates_sessions"))
        for value in blocks:
            if value is None:
                continue
            for decimals in (0, 1, 2):
                text = f"{value:.{decimals}f}"
                allowed.add(text)
                allowed.add(text.replace(".", ","))
    return allowed


def validate_narration(narration: str, summary: dict) -> bool:
    """T22: el texto de la IA solo puede citar cifras reales del agregado."""
    allowed = _allowed_numbers(summary)
    for number in extract_numbers(narration):
        if number in allowed:
            continue
        # Tolerancia con variantes de redondeo: 9,47 ~ 9,5
        try:
            parsed = float(number.replace(",", "."))
        except ValueError:
            return False
        if not any(
            abs(parsed - float(value.replace(",", "."))) < 0.1
            for value in allowed
            if value.replace(",", ".").replace("—", "") not in ("", "—")
        ):
            return False
    return True


async def narrate_with_ai(
    *,
    base_url: str,
    api_key: str,
    model: str,
    summary: dict,
    timeout_seconds: float = 30.0,
    transport: httpx.AsyncBaseTransport | None = None,
) -> str | None:
    """Párrafo redactado por IA sobre el agregado; None si falla (fallback)."""
    aggregates = {
        "dias": [
            {
                "fecha": day["date"],
                "oficina": day["activity"]["office"],
                "teletrabajo": day["activity"]["remote_work"],
                "pilates_sesiones": day["activity"]["pilates_sessions"],
                "visitas_confirmadas": day["visits"].get("confirmed", 0),
                "clima_casa_segundos": day["climate"]["any_on_seconds"],
                "produccion_kwh": (day.get("energy") or {}).get("production_kwh"),
                "consumo_kwh": (day.get("energy") or {}).get("home_kwh"),
                "autoconsumo_pct": (day.get("energy") or {}).get("self_consumption_pct"),
                "temperatura_media_c": day["weather"].get("mean_c"),
            }
            for day in summary["days"]
        ],
        "dias_sin_datos": summary["missing_days"],
    }
    instruction = (
        "Eres el redactor de un informe personal de hábitos y energía en español de España. "
        "Redacta UN único párrafo breve (máximo 60 palabras) en tono neutro resumiendo el "
        "periodo a partir del JSON agregado. Puedes citar las cifras tal cual aparecen. "
        "PROHIBIDO inventar métricas, cifras, lugares o causas. Si hay días sin datos, "
        "menciónalo como ausencia, nunca como cero. Responde solo con el párrafo, sin JSON."
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": instruction},
            {"role": "user", "content": json.dumps(aggregates, ensure_ascii=False)},
        ],
        "temperature": 0.2,
        "max_tokens": 200,
    }
    try:
        async with httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout_seconds,
            transport=transport,
        ) as client:
            response = await client.post("/chat/completions", json=payload)
        if response.status_code >= 400:
            return None
        content = (response.json()["choices"][0]["message"]["content"] or "").strip()
        return content or None
    except Exception:
        return None
