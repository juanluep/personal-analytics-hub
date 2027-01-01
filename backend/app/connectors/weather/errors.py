"""Errores de los conectores meteorológicos, saneados por construcción."""

from __future__ import annotations


class WeatherConnectorError(Exception):
    """Fallo de comunicación o contrato; el mensaje no contiene secretos."""


class WeatherDataError(WeatherConnectorError):
    """Datos inconsistentes: se rechaza la respuesta (T19)."""
