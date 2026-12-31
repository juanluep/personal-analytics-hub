"""Fase 3b: movilidad, paradas, locales y visitas (docs/database.md, F03/F07).

Privacidad aplicada (docs/security.md, T24):
- ``location_samples``: coordenadas crudas con TTL de 7 días y purga diaria;
  es la única tabla con GPS del tracker.
- ``detected_stops``: centros de parada; al vencer el plazo sin visita
  confirmada se borra la precisión (quedan fecha y duración).
- ``visits`` confirmadas conservan el local y la fecha, no el recorrido.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class LocationSample(Base):
    """Muestra GPS cruda del tracker; TTL de 7 días con purga diaria."""

    __tablename__ = "location_samples"
    __table_args__ = (
        UniqueConstraint("fingerprint", name="uq_location_samples_fingerprint"),
        Index("ix_location_samples_observed_at", "observed_at"),
        Index("ix_location_samples_lat_lon", "latitude", "longitude"),
        CheckConstraint("latitude BETWEEN -90 AND 90", name="ck_location_samples_lat"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="ck_location_samples_lon"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(server_default=func.now())
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    accuracy_m: Mapped[float | None] = mapped_column()
    speed_mps: Mapped[float | None] = mapped_column()
    zone_keys: Mapped[list[str]] = mapped_column(
        ARRAY(String(64)), default=list, server_default="{}"
    )
    quality: Mapped[list[str]] = mapped_column(ARRAY(String(64)), default=list, server_default="{}")
    source_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("data_sources.id", ondelete="CASCADE")
    )
    fingerprint: Mapped[str] = mapped_column(String(64))


class KnownZone(Base):
    """Zona conocida (casa/trabajo/pilates); coordenadas privadas opcionales."""

    __tablename__ = "known_zones"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True)
    radius_m: Mapped[int] = mapped_column(Integer)
    latitude: Mapped[float | None] = mapped_column()
    longitude: Mapped[float | None] = mapped_column()
    source: Mapped[str] = mapped_column(String(32), default="ha_map")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class DetectedStop(Base):
    """Parada detectada sobre location_samples (algoritmo versionado)."""

    __tablename__ = "detected_stops"
    __table_args__ = (Index("ix_detected_stops_started_at", "started_at"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    center_latitude: Mapped[float | None] = mapped_column()  # NULL tras vencimiento
    center_longitude: Mapped[float | None] = mapped_column()
    accuracy_m: Mapped[float | None] = mapped_column()
    samples_count: Mapped[int] = mapped_column(Integer)
    coverage: Mapped[float | None] = mapped_column()
    confidence: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), default="pending")
    excluded_zone: Mapped[str | None] = mapped_column(String(64))
    algorithm_version: Mapped[str] = mapped_column(String(32))


class Place(Base):
    """Local del catálogo privado (manual) o importado de OSM (futuro)."""

    __tablename__ = "places"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    category: Mapped[str | None] = mapped_column(String(32))
    latitude: Mapped[float | None] = mapped_column()
    longitude: Mapped[float | None] = mapped_column()
    source: Mapped[str] = mapped_column(String(16), default="manual")
    osm_type: Mapped[str | None] = mapped_column(String(16))
    osm_id: Mapped[str | None] = mapped_column(BigInteger)
    osm_version: Mapped[int | None] = mapped_column(Integer)
    tags: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class PlaceCandidate(Base):
    """Candidato de local para una parada, puntuado y con explicaciones."""

    __tablename__ = "place_candidates"
    __table_args__ = (
        UniqueConstraint("stop_id", "place_id", name="uq_place_candidates_stop_place"),
    )

    stop_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("detected_stops.id", ondelete="CASCADE"), primary_key=True
    )
    place_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("places.id", ondelete="CASCADE"), primary_key=True
    )
    distance_m: Mapped[float] = mapped_column()
    score: Mapped[float] = mapped_column()
    reasons: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    source: Mapped[str] = mapped_column(String(16), default="local_catalog")
    rank: Mapped[int] = mapped_column(Integer)


class Visit(Base):
    """Visita a un local: estado de revisión con revisión esperada (F07)."""

    __tablename__ = "visits"
    __table_args__ = (
        UniqueConstraint("stop_id", name="uq_visits_stop"),
        Index("ix_visits_date_status", "local_date", "status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    stop_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("detected_stops.id", ondelete="SET NULL")
    )
    place_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("places.id", ondelete="SET NULL")
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    local_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    confidence: Mapped[str] = mapped_column(String(16), default="low")
    manual_override: Mapped[bool] = mapped_column(Boolean, default=False)
    revision: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PlaceCorrection(Base):
    """Auditoría de correcciones de visitas/locales; no sobrescribe historia."""

    __tablename__ = "place_corrections"
    __table_args__ = (Index("ix_place_corrections_visit", "visit_id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    visit_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("visits.id"))
    place_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("places.id"))
    at: Mapped[datetime] = mapped_column(server_default=func.now())
    before: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    after: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    actor: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str | None] = mapped_column(String(200))
