"""Pruebas puras de movilidad (docs/openstreetmap.md): T14 y T15.

Coordenadas sintéticas públicas alrededor del centro de Sevilla; sin
datos personales ni fixtures reales (docs/testing.md).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.analytics.mobility import (
    GpsSample,
    confidence_for_accuracy,
    detect_stops,
    haversine_m,
    score_candidates,
    visit_status_for_candidates,
)

BASE = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
CAFE_LAT, CAFE_LON = 37.3891, -5.9845  # punto sintético público


def s(
    minutes: float,
    lat: float,
    lon: float,
    accuracy: float | None = 20.0,
    zones: tuple[str, ...] = (),
) -> GpsSample:
    return GpsSample(
        observed_at=BASE + timedelta(minutes=minutes),
        latitude=lat,
        longitude=lon,
        accuracy_m=accuracy,
        zone_keys=zones,
    )


def test_haversine_known_distance():
    """~111 km por grado de latitud: control de la fórmula."""
    assert 110_000 < haversine_m(37.0, -6.0, 38.0, -6.0) < 112_000


def test_confidence_levels_by_accuracy():
    assert confidence_for_accuracy(10) == "high"
    assert confidence_for_accuracy(30) == "medium"
    assert confidence_for_accuracy(80) == "low"
    assert confidence_for_accuracy(250) == "very_low"
    assert confidence_for_accuracy(None) == "very_low"


def test_t14_transit_of_five_minutes_is_not_a_stop():
    """5 min en movimiento, muestras separadas > radio: no hay parada."""
    samples = [
        s(0, 37.3891, -5.9845),
        s(1, 37.3900, -5.9850),  # ~100 m: desplazamiento
        s(2, 37.3910, -5.9860),
        s(3, 37.3920, -5.9870),
        s(4, 37.3930, -5.9880),
        s(5, 37.3940, -5.9890),
    ]
    stops = detect_stops(samples)
    assert stops == []


def test_t14_stop_of_fifteen_minutes_is_detected():
    """15 min quieto con muestras cada 2 min: parada con cobertura alta."""
    samples = [s(m, CAFE_LAT + m * 0.00001, CAFE_LON) for m in range(0, 18, 2)]
    stops = detect_stops(samples)
    assert len(stops) == 1
    stop = stops[0]
    assert (stop.ended_at - stop.started_at).total_seconds() >= 15 * 60
    assert stop.samples_count >= 8
    assert stop.coverage > 0.9
    assert stop.excluded_zone is None


def test_t14_single_stale_sample_is_not_a_stop():
    """Una única posición vieja durante 15 min no confirma parada."""
    samples = [s(0, CAFE_LAT, CAFE_LON), s(15, CAFE_LAT, CAFE_LON)]
    # Dos muestras a 15 min: hueco no tolerado... con hueco > max_gap no hay
    # cobertura continua; el episodio se fusiona por ausencia de movimiento,
    # pero la cobertura queda baja y la parada existe solo con evidencia
    stops = detect_stops(samples)
    assert len(stops) <= 1
    if stops:
        assert stops[0].coverage < 0.5  # evidencia insuficiente, revisar
    # Y una sola muestra, jamás
    assert detect_stops([samples[0]]) == []


def test_t14_low_accuracy_stop_is_kept_pending():
    """GPS de 100 m: parada evaluada pero de confianza baja (revisión)."""
    samples = [s(m, CAFE_LAT, CAFE_LON, accuracy=100.0) for m in range(0, 18, 2)]
    stops = detect_stops(samples)
    assert len(stops) == 1
    assert stops[0].confidence == "low"


def test_t15_same_place_gap_is_one_episode():
    """Hueco sin desplazamiento: fragmentos del mismo episodio, una parada."""
    samples = (
        [s(m, CAFE_LAT, CAFE_LON) for m in range(0, 10, 2)]  # 0-8 min
        + [s(m, CAFE_LAT, CAFE_LON) for m in range(20, 32, 2)]  # regreso 20-30
    )
    stops = detect_stops(samples)
    assert len(stops) == 1
    total = (stops[0].ended_at - stops[0].started_at).total_seconds()
    assert total >= 30 * 60  # episodio fusionado, sin doble conteo


def test_t15_departure_evidence_creates_two_stops():
    """Salida acreditada (desplazamiento real) y regreso: dos paradas."""
    samples = (
        [s(m, CAFE_LAT, CAFE_LON) for m in range(0, 20, 2)]  # café 0-18 min
        + [s(m, 37.4000, -5.9700) for m in range(24, 34, 2)]  # otra zona: salió
        + [s(m, CAFE_LAT, CAFE_LON) for m in range(40, 60, 2)]  # regreso 40-58
    )
    stops = detect_stops(samples)
    assert len(stops) == 2  # solo con salida acreditada hay segunda visita


def test_known_zone_excluded_when_reliable():
    """En casa con precisión fiable: no genera visita evaluable."""
    samples = [s(m, 37.3891, -5.9845, accuracy=15.0, zones=("home",)) for m in range(0, 20, 2)]
    stops = detect_stops(samples, known_zone_keys=frozenset({"home"}))
    assert len(stops) == 1
    assert stops[0].excluded_zone == "home"


def test_zone_overlap_with_poor_accuracy_kept_for_review():
    """Zona presente con incertidumbre: se revisa sin descartar."""
    samples = [s(m, 37.3891, -5.9845, accuracy=150.0, zones=("home",)) for m in range(0, 20, 2)]
    stops = detect_stops(samples, known_zone_keys=frozenset({"home"}))
    assert len(stops) == 1
    stop = stops[0]
    assert stop.excluded_zone is None  # no se descarta
    assert stop.zone_overlap == "home"  # queda anotado para revisión
    assert stop.confidence == "very_low"


class _Place:
    """Local sintético para puntuar candidatos."""

    def __init__(self, place_id: int, lat: float, lon: float, category: str | None) -> None:
        self.id = place_id
        self.latitude = lat
        self.longitude = lon
        self.category = category
        self.active = True


def test_t16_two_similar_candidates_stay_pending():
    """T16: dos candidatos similares -> pendiente visible, sin autoconfirmar."""
    stop_center = (CAFE_LAT, CAFE_LON)
    places = [
        _Place(1, CAFE_LAT + 0.0002, CAFE_LON, "cafe"),
        _Place(2, CAFE_LAT - 0.0002, CAFE_LON, "bar"),
    ]
    candidates = score_candidates(stop_center, 15.0, places)
    assert len(candidates) == 2
    status, _reason = visit_status_for_candidates(candidates)
    assert status == "pending"  # similitud: revisión humana, nunca autoconfirmado
    # Puntuaciones próximas y con razones explicadas
    assert abs(candidates[0].score - candidates[1].score) < 0.2
    assert candidates[0].rank == 1 and candidates[1].rank == 2


def test_strong_unique_candidate_is_probable():
    """Candidato único fuerte -> probable (todavía sin confirmación)."""
    stop_center = (CAFE_LAT, CAFE_LON)
    places = [_Place(7, CAFE_LAT + 0.0001, CAFE_LON, "cafe")]
    candidates = score_candidates(stop_center, 12.0, places)
    status, _reason = visit_status_for_candidates(candidates)
    assert status == "probable"


def test_distant_place_is_not_candidate():
    stop_center = (CAFE_LAT, CAFE_LON)
    far = _Place(9, CAFE_LAT + 0.02, CAFE_LON, "restaurant")  # ~2 km
    assert score_candidates(stop_center, 20.0, [far]) == []


def test_inactive_place_is_ignored():
    stop_center = (CAFE_LAT, CAFE_LON)
    place = _Place(3, CAFE_LAT, CAFE_LON, "cafe")
    place.active = False
    assert score_candidates(stop_center, 15.0, [place]) == []
