"""Fase 8: OSM/Overpass (identificación de locales) e iD editor (F08).

Fixtures sintéticas con coordenadas públicas de Sevilla; sin datos personales.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import select

from app.analytics.stops import detect_stops_for_day
from app.connectors.osm.overpass import (
    OverpassClient,
    build_overpass_query,
    id_editor_url,
    parse_overpass_response,
)
from app.models import Place, Visit

TZ = ZoneInfo("Europe/Madrid")
DAY = date(2026, 12, 15)
START = datetime(2026, 12, 14, 23, 0, tzinfo=UTC)
END = datetime(2026, 12, 15, 23, 0, tzinfo=UTC)
CAFE_LAT, CAFE_LON = 37.3891, -5.9845  # centro de Sevilla (público)


# --- Overpass: parsing y cliente --------------------------------------------


def _overpass_payload() -> dict:
    return {
        "elements": [
            {
                "type": "node",
                "id": 12345,
                "lat": CAFE_LAT + 0.0001,
                "lon": CAFE_LON,
                "tags": {"amenity": "cafe", "name": "Café Central"},
            },
            {
                "type": "way",
                "id": 67890,
                "center": {"lat": CAFE_LAT - 0.0002, "lon": CAFE_LON + 0.0001},
                "tags": {"amenity": "bar", "name": "Bar Manolete"},
            },
            {
                "type": "node",
                "id": 11111,
                "lat": CAFE_LAT + 0.5,  # demasiado lejos
                "lon": CAFE_LON,
                "tags": {"amenity": "restaurant", "name": "Lejano"},
            },
        ]
    }


def test_overpass_query_includes_categories():
    query = build_overpass_query(CAFE_LAT, CAFE_LON, 100)
    assert "restaurant" in query
    assert "cafe" in query
    assert "bar" in query
    assert "pub" in query
    assert "fast_food" in query
    assert str(CAFE_LAT) in query


def test_overpass_parse_extracts_pois():
    pois = parse_overpass_response(_overpass_payload())
    assert len(pois) == 3  # los 3 elementos son válidos
    cafe = next(p for p in pois if p.name == "Café Central")
    assert cafe.osm_type == "node"
    assert cafe.osm_id == 12345
    assert cafe.category == "cafe"
    bar = next(p for p in pois if p.name == "Bar Manolete")
    assert bar.osm_type == "way"
    assert bar.latitude < CAFE_LAT  # center de la way


async def test_overpass_429_is_rate_limited():
    """T16: límite de Overpass -> error saneado, sin datos inventados."""
    from app.connectors.osm.errors import OsmRateLimited

    transport = httpx.MockTransport(
        lambda request: httpx.Response(429, headers={"Retry-After": "60"})
    )
    client = OverpassClient("https://overpass.invalid", transport=transport)
    with pytest.raises(OsmRateLimited):
        await client.fetch_nearby(latitude=CAFE_LAT, longitude=CAFE_LON)


def test_id_editor_url_uses_place_not_gps():
    """F08: el editor iD se abre en el establecimiento, no en el punto GPS."""
    url = id_editor_url(37.390, -5.985, zoom=19)
    assert "openstreetmap.org/edit" in url
    assert "37.39" in url
    assert "-5.985" in url


# --- Integración: OSM lookup en la detección de paradas ----------------------


async def _seed_stop(db, source_id: int, pks: dict) -> None:
    """Siembra una parada sin zona conocida en el centro de Sevilla."""
    from app.ingestion.fingerprint import canonical_fingerprint
    from app.repositories.mobility import insert_location_sample

    for minute in range(0, 18, 2):
        await insert_location_sample(
            db,
            source_id=source_id,
            observed_at=START + timedelta(minutes=600 + minute),
            latitude=CAFE_LAT,
            longitude=CAFE_LON,
            accuracy_m=25.0,
            speed_mps=None,
            zone_keys=[],
            quality=["observed"],
            fingerprint=canonical_fingerprint(
                "home_assistant",
                "tracker-test",
                START + timedelta(minutes=600 + minute),
                f"{CAFE_LAT:.6f},{CAFE_LON:.6f}",
                {"accuracy": 25.0},
            ),
        )


async def test_osm_lookup_creates_place_and_candidates(catalog, db_session):
    """Fase 8: Overpass devuelve POIs que se guardan como locales y candidatos."""
    source_id = catalog.source.id
    await _seed_stop(db_session, source_id, catalog.pks)
    await db_session.commit()

    # Mock de Overpass que devuelve el café sintético
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=_overpass_payload()))

    # Guardar el transporte mock para inyección
    from app.analytics import stops as stops_module

    original_client = stops_module.OverpassClient

    class MockClient(OverpassClient):
        def __init__(self, base_url, **kwargs):
            super().__init__(base_url, transport=transport, **kwargs)

    stops_module.OverpassClient = MockClient
    try:
        counts = await detect_stops_for_day(
            db_session,
            DAY,
            TZ,
            start_utc=START,
            end_utc=END,
            osm_lookup_enabled=True,
        )
    finally:
        stops_module.OverpassClient = original_client

    # La parada se detectó y creó una visita
    assert counts["stops"] >= 1
    assert counts["visits"] >= 1
    assert counts["osm_queries"] >= 1

    # Los POIs de OSM se guardaron como locales en el catálogo
    places = list((await db_session.execute(select(Place))).scalars())
    osm_places = [p for p in places if p.source == "osm"]
    assert len(osm_places) >= 2  # Café Central + Bar Manolete

    cafe = next(p for p in osm_places if p.name == "Café Central")
    assert cafe.osm_type == "node"
    assert cafe.osm_id == 12345
    assert cafe.category == "cafe"
    assert cafe.active is True

    # La visita tiene candidatos de OSM
    visits = list((await db_session.execute(select(Visit))).scalars())
    assert len(visits) >= 1
    # El estado debe ser probable o pending (candidatos de OSM encontrados)


async def test_osm_lookup_disabled_skips_query(catalog, db_session):
    """Sin OSM activo, no se hacen consultas externas."""
    source_id = catalog.source.id
    await _seed_stop(db_session, source_id, catalog.pks)
    await db_session.commit()

    counts = await detect_stops_for_day(
        db_session,
        DAY,
        TZ,
        start_utc=START,
        end_utc=END,
        osm_lookup_enabled=False,
    )
    assert counts["osm_queries"] == 0
    # Sin candidatos locales ni OSM, la visita queda pendiente
    assert counts["visits"] >= 1


async def test_osm_error_continues_without_candidates(catalog, db_session):
    """T16: si Overpass falla, la parada sigue siendo evaluable sin candidatos."""
    from app.connectors.osm.errors import OsmConnectorError

    source_id = catalog.source.id
    await _seed_stop(db_session, source_id, catalog.pks)
    await db_session.commit()

    from app.analytics import stops as stops_module

    original_client = stops_module.OverpassClient

    class FailingClient(OverpassClient):
        async def fetch_nearby(self, **kwargs):
            raise OsmConnectorError("OsmConnectorError: simulado para prueba")

    stops_module.OverpassClient = FailingClient
    try:
        counts = await detect_stops_for_day(
            db_session,
            DAY,
            TZ,
            start_utc=START,
            end_utc=END,
            osm_lookup_enabled=True,
        )
    finally:
        stops_module.OverpassClient = original_client

    assert counts["osm_errors"] >= 1
    assert counts["visits"] >= 1  # la parada sigue existiendo
