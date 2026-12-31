"""Registro estructurado y saneado.

Reglas de docs/security.md: sin URL con secretos, tokens, ni coordenadas en
logs. Los errores de conectores se registran con ``sanitize_error``, que
solo expone el tipo de excepción y un mensaje seguro.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime

_SECRET_PATTERNS = (
    re.compile(r"(?i)(authorization|bearer)\s*[:=]\s*\S+"),
    re.compile(r"https?://[^\s'\"]+"),
    re.compile(r"(?i)(token|password|secret|api_key)\s*[:=]\s*\S+"),
)


def sanitize_text(value: object) -> str:
    """Elimina patrones sensibles (URLs, credenciales) de un texto de error."""
    text = str(value)
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub("[redacted]", text)
    return text


def sanitize_error(exc: BaseException) -> str:
    """Resumen seguro de una excepción: tipo + mensaje saneado."""
    return f"{type(exc).__name__}: {sanitize_text(exc)}"


class JsonFormatter(logging.Formatter):
    """Formato JSON de una línea por evento, mínimo y sin datos privados."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in ("run_id", "job_key", "status", "duration_ms", "source"):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        if record.exc_info and record.exc_info[0] is not None:
            payload["error"] = sanitize_error(record.exc_info[1])
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    """Configura el logger raíz con el formato JSON."""
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    try:
        root.setLevel(level.upper())
    except ValueError:
        root.setLevel(logging.INFO)
