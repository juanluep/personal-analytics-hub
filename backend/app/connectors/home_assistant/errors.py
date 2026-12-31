"""Errores del conector de Home Assistant con mensajes saneados.

Ningún error expone URL, token ni coordenadas: el mensaje es literal y
seguro por construcción (docs/security.md).
"""

from __future__ import annotations


class HaConnectorError(Exception):
    """Error de comunicación con Home Assistant; el mensaje ya está saneado."""


class HaAuthError(HaConnectorError):
    """Credenciales rechazadas (401/403). No se reintenta automáticamente."""


class HaRateLimited(HaConnectorError):
    """Límite de uso alcanzado (429); se reintentará con retraso."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class HaTimeout(HaConnectorError):
    """La fuente no respondió a tiempo; no se fabrican valores por defecto."""


class HaUnavailable(HaConnectorError):
    """Fuente no disponible (5xx, red, entidad ausente)."""
