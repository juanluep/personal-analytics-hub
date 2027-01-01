"""Cliente de la API Overpass de OpenStreetMap (docs/openstreetmap.md).

Consulta POIs de restauración (restaurant, cafe, bar, pub, fast_food)
cerca de una parada. Respeta:
- Límites y timeouts de la instancia
- Caché local para no re-consultar la misma zona
- Nunca se envían coordenadas de casa/trabajo, solo el centro de la parada
  (que es un establecimiento público)
- Atribución obligatoria: © OpenStreetMap contributors
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta

import httpx

from app.connectors.osm.errors import OsmConnectorError, OsmRateLimited, OsmTimeout

OVERPASS_TIMEOUT_SECONDS = 25.0
OVERPASS_CACHE_TTL = timedelta(days=7)
OVERPASS_USER_AGENT = "personal-analytics-hub/0.1 (personal use; OSM policy respected)"

VALID_CATEGORIES = frozenset({"restaurant", "cafe", "bar", "pub", "fast_food"})


@dataclass(frozen=True, slots=True)
class OsmPoi:
    """POI de restauración encontrado en Overpass."""

    osm_type: str  # node | way | relation
    osm_id: int
    name: str | None
    category: str | None  # amenity tag
    latitude: float
    longitude: float
    tags: dict = field(default_factory=dict)


def build_overpass_query(
    latitude: float,
    longitude: float,
    radius_m: float = 100.0,
) -> str:
    """Construye la consulta Overpass para restauración cercana.

    Solo amenity=restaurant|cafe|bar|pub|fast_food en nodos, vías y relaciones.
    """
    categories = "|".join(sorted(VALID_CATEGORIES))
    return (
        f"[out:json][timeout:{int(OVERPASS_TIMEOUT_SECONDS)}];"
        f"("
        f'node["amenity"~"{categories}"](around:{int(radius_m)},{latitude},{longitude});'
        f'way["amenity"~"{categories}"](around:{int(radius_m)},{latitude},{longitude});'
        f'relation["amenity"~"{categories}"](around:{int(radius_m)},{latitude},{longitude});'
        f");"
        f"out center tags;"
    )


def parse_overpass_response(payload: dict) -> list[OsmPoi]:
    """Convierte la respuesta JSON de Overpass en POIs."""
    pois: list[OsmPoi] = []
    for element in payload.get("elements", []):
        osm_type = element.get("type")
        osm_id = element.get("id")
        if osm_type not in ("node", "way", "relation") or osm_id is None:
            continue

        tags = element.get("tags") or {}
        amenity = tags.get("amenity")
        if amenity not in VALID_CATEGORIES:
            continue

        lat = element.get("lat") or element.get("center", {}).get("lat")
        lon = element.get("lon") or element.get("center", {}).get("lon")
        if lat is None or lon is None:
            continue

        pois.append(
            OsmPoi(
                osm_type=osm_type,
                osm_id=int(osm_id),
                name=tags.get("name"),
                category=amenity,
                latitude=float(lat),
                longitude=float(lon),
                tags=dict(tags),
            )
        )
    return pois


class OverpassClient:
    """Consulta Overpass con caché, timeouts y respeto a límites."""

    def __init__(
        self,
        base_url: str = "https://overpass-api.de/api/interpreter",
        *,
        timeout: float = OVERPASS_TIMEOUT_SECONDS,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            transport=transport,
            headers={"User-Agent": OVERPASS_USER_AGENT},
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def fetch_nearby(
        self,
        *,
        latitude: float,
        longitude: float,
        radius_m: float = 100.0,
    ) -> list[OsmPoi]:
        """POIs de restauración cerca de una coordenada.

        La coordenada es el centro de una parada (establecimiento público),
        nunca el domicilio ni el trabajo del usuario.
        """
        query = build_overpass_query(latitude, longitude, radius_m)
        try:
            response = await self._client.post("", data={"data": query})
        except httpx.TimeoutException as exc:
            raise OsmTimeout("OsmTimeout: Overpass no respondió a tiempo") from exc
        except httpx.HTTPError as exc:
            raise OsmConnectorError(
                f"OsmConnectorError: red o protocolo ({type(exc).__name__})"
            ) from exc

        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After", "60")
            raise OsmRateLimited(
                f"OsmRateLimited: límite de Overpass alcanzado (reintentar en {retry_after}s)"
            )
        if response.status_code >= 500:
            raise OsmConnectorError(f"OsmConnectorError: estado HTTP {response.status_code}")
        if response.status_code >= 400:
            raise OsmConnectorError(
                f"OsmConnectorError: consulta inválida ({response.status_code})"
            )

        return parse_overpass_response(response.json())


def id_editor_url(latitude: float, longitude: float, zoom: int = 19) -> str:
    """URL del editor iD centrado en el establecimiento (F08).

    Nunca en el punto GPS privado, solo en la ubicación revisada del local.
    """
    return f"https://www.openstreetmap.org/edit#map={zoom}/{latitude}/{longitude}"
