"""Errores del conector OSM/Overpass, saneados por construcción."""

from __future__ import annotations


class OsmConnectorError(Exception):
    """Fallo de comunicación con Overpass; el mensaje no contiene secretos."""


class OsmRateLimited(OsmConnectorError):
    """Límite de uso alcanzado (429); se reintentará más tarde."""


class OsmTimeout(OsmConnectorError):
    """Overpass no respondió a tiempo; no se fabrican resultados."""
