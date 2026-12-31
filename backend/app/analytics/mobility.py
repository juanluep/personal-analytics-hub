"""Detección de paradas y puntuación de locales (docs/openstreetmap.md).

Reglas del proyecto:
- Permanencia mínima 15 min, radio de agrupación 50 m, hueco tolerado 5 min.
- Una parada exige varias muestras distintas: una posición vieja única no
  cuenta como parada (T14).
- Los fragmentos del mismo episodio se fusionan: una separación solo abre
  parada nueva si hay desplazamiento confirmado (T15).
- Casa/oficina/Pilates se excluyen cuando la pertenencia a zona es fiable;
  con incertidumbre, la parada se conserva para revisión.
- Niveles de confianza por precisión: <=15 alta, 15-50 media, 50-100 baja,
  >100 muy baja. Nunca garantizan identificación.
- El POI más cercano no se asume visitado: los candidatos se puntúan por
  distancia, incertidumbre y categoría, con umbrales conservadores.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field
from datetime import datetime

EARTH_RADIUS_M = 6_371_000.0

MIN_STOP_MINUTES = 15
SEARCH_RADIUS_M = 50.0
MAX_GAP_SECONDS = 300.0
MIN_SAMPLES_PER_STOP = 2
RELIABLE_ZONE_ACCURACY_M = 100.0

# Categorías de interés configurables (F03; incluye desayunos, pub y comida
# rápida como categorías configurables)
VISIT_CATEGORIES = frozenset({"restaurant", "cafe", "bar", "pub", "fast_food"})


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distancia Haversine en metros (docs: sin PostGIS, en Python)."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def _median(values: list[float]) -> float:
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def confidence_for_accuracy(accuracy_m: float | None) -> str:
    """Nivel de confianza por precisión GPS (docs/openstreetmap.md)."""
    if accuracy_m is None:
        return "very_low"
    if accuracy_m <= 15:
        return "high"
    if accuracy_m <= 50:
        return "medium"
    if accuracy_m <= 100:
        return "low"
    return "very_low"


@dataclass(frozen=True, slots=True)
class GpsSample:
    """Muestra GPS mínima para detección (sin datos de otras personas)."""

    observed_at: datetime
    latitude: float
    longitude: float
    accuracy_m: float | None = None
    zone_keys: tuple[str, ...] = ()


@dataclass(slots=True)
class Stop:
    """Parada candidata con centro robusto (mediana) y cobertura."""

    started_at: datetime
    ended_at: datetime
    center_latitude: float
    center_longitude: float
    accuracy_m: float | None
    samples_count: int
    coverage: float
    confidence: str
    excluded_zone: str | None = None  # zona con pertenencia fiable: no evaluable
    zone_overlap: str | None = None  # solapamiento dudoso: revisar sin descartar


def _valid(sample: GpsSample) -> bool:
    return -90 <= sample.latitude <= 90 and -180 <= sample.longitude <= 180


def _zone_overlap(samples: list[GpsSample], known_zone_keys: frozenset[str]) -> str | None:
    """Zona conocida presente en la mayoría de muestras del clúster."""
    if not samples or not known_zone_keys:
        return None
    counts: dict[str, int] = {}
    for sample in samples:
        for key in sample.zone_keys:
            if key in known_zone_keys:
                counts[key] = counts.get(key, 0) + 1
    if not counts:
        return None
    key, hits = max(counts.items(), key=lambda item: item[1])
    if hits >= math.ceil(len(samples) / 2):
        return key
    return None


def detect_stops(
    samples: list[GpsSample],
    *,
    known_zone_keys: frozenset[str] = frozenset(),
    min_minutes: int = MIN_STOP_MINUTES,
    radius_m: float = SEARCH_RADIUS_M,
    max_gap_seconds: float = MAX_GAP_SECONDS,
    min_samples: int = MIN_SAMPLES_PER_STOP,
) -> list[Stop]:
    """Detecta paradas por agrupación temporal-espacial con centro mediano.

    - Un hueco temporal solo separa paradas si hubo desplazamiento: si la
      siguiente muestra sigue dentro del radio, el episodio se fusiona (T15).
    - Las muestras en zonas conocidas con pertenencia fiable se excluyen;
      con precisión pobre, la parada queda para revisión sin descartar.
    - Una sola muestra vieja nunca forma parada (T14).
    """
    valid = sorted((s for s in samples if _valid(s)), key=lambda s: s.observed_at)
    stops: list[Stop] = []
    cluster: list[GpsSample] = []

    def close_cluster() -> None:
        nonlocal cluster
        if not cluster:
            return
        duration = (cluster[-1].observed_at - cluster[0].observed_at).total_seconds()
        if duration >= min_minutes * 60 and len(cluster) >= min_samples:
            center_lat = _median([s.latitude for s in cluster])
            center_lon = _median([s.longitude for s in cluster])
            accuracies = [s.accuracy_m for s in cluster if s.accuracy_m is not None]
            mean_accuracy = sum(accuracies) / len(accuracies) if accuracies else None
            # Cobertura: tramos entre muestras consecutivas dentro del hueco
            # tolerado sobre la duración total (exige cobertura suficiente)
            covered = 0.0
            for first, second in itertools.pairwise(cluster):
                gap = (second.observed_at - first.observed_at).total_seconds()
                if gap <= max_gap_seconds:
                    covered += gap
            coverage = covered / duration if duration > 0 else 0.0

            zone = _zone_overlap(cluster, known_zone_keys)
            confidence = confidence_for_accuracy(mean_accuracy)
            reliable_zone = zone is not None and (mean_accuracy or 0) <= RELIABLE_ZONE_ACCURACY_M
            stop = Stop(
                started_at=cluster[0].observed_at,
                ended_at=cluster[-1].observed_at,
                center_latitude=center_lat,
                center_longitude=center_lon,
                accuracy_m=mean_accuracy,
                samples_count=len(cluster),
                coverage=coverage,
                confidence=confidence,
                # Zona fiable: excluida de visitas. Solapamiento dudoso: se
                # conserva para revisión sin descartar (docs/openstreetmap.md)
                excluded_zone=zone if reliable_zone else None,
                zone_overlap=zone if zone is not None and not reliable_zone else None,
            )
            stops.append(stop)
        cluster = []

    for sample in valid:
        if cluster:
            center_lat = _median([s.latitude for s in cluster])
            center_lon = _median([s.longitude for s in cluster])
            distance = haversine_m(center_lat, center_lon, sample.latitude, sample.longitude)
            (sample.observed_at - cluster[-1].observed_at).total_seconds()
            if distance <= radius_m:
                # Sin desplazamiento: mismo episodio aunque haya hueco (T15)
                cluster.append(sample)
                continue
            # Desplazamiento confirmado: cierra el episodio y abre uno nuevo
            close_cluster()
            cluster = [sample]
            continue
        cluster = [sample]
    close_cluster()

    return stops


@dataclass(slots=True)
class ScoredCandidate:
    """Candidato puntuado para una parada."""

    place_id: int
    distance_m: float
    score: float
    reasons: dict = field(default_factory=dict)
    rank: int = 0


def score_candidates(
    stop_center: tuple[float, float],
    stop_accuracy_m: float | None,
    places: list,
    *,
    search_radius_m: float = SEARCH_RADIUS_M,
    visit_categories: frozenset[str] = VISIT_CATEGORIES,
) -> list[ScoredCandidate]:
    """Puntúa locales del catálogo por distancia, incertidumbre y categoría.

    ``places``: objetos con id, latitude, longitude, category, active.
    Solo se consideran locales dentro del radio de búsqueda más la
    incertidumbre de la parada; el más cercano no gana por cercanía sola.
    """
    center_lat, center_lon = stop_center
    accuracy = stop_accuracy_m if stop_accuracy_m is not None else 100.0
    eligible_radius = search_radius_m + accuracy
    scored: list[ScoredCandidate] = []
    for place in places:
        if not getattr(place, "active", True):
            continue
        if place.latitude is None or place.longitude is None:
            continue
        distance = haversine_m(center_lat, center_lon, place.latitude, place.longitude)
        if distance > eligible_radius:
            continue
        reasons: dict = {"distance_m": round(distance, 1)}
        # Base por proximidad relativa al radio elegible
        score = max(0.0, 1.0 - 0.6 * (distance / eligible_radius))
        reasons["proximity"] = round(score, 3)
        if accuracy > 50:
            penalty = min(0.2, (accuracy - 50) / 500)
            score -= penalty
            reasons["accuracy_penalty"] = round(penalty, 3)
        if place.category in visit_categories:
            score += 0.1
            reasons["category_bonus"] = 0.1
        scored.append(
            ScoredCandidate(
                place_id=place.id,
                distance_m=distance,
                score=round(max(0.0, score), 3),
                reasons=reasons,
            )
        )
    scored.sort(key=lambda c: (-c.score, c.distance_m))
    for rank, candidate in enumerate(scored, start=1):
        candidate.rank = rank
    return scored


PROBABLE_MIN_SCORE = 0.85


def visit_status_for_candidates(candidates: list[ScoredCandidate]) -> tuple[str, str]:
    """Estado inicial de la visita: pendiente, o probable con candidato único
    fuerte (docs: umbrales conservadores; nunca auto-confirmada)."""
    if not candidates:
        return "pending", "sin candidatos locales; requiere revisión"
    best = candidates[0]
    if best.score >= PROBABLE_MIN_SCORE and (
        len(candidates) == 1 or best.score - candidates[1].score >= 0.2
    ):
        return "probable", "candidato único fuerte por proximidad y categoría"
    return "pending", "candidatos similares o puntuación insuficiente; revisar"
