"""Ingesta: eventos de estado, ejecuciones de jobs y cursores (docs/database.md).

``state_events`` guarda el valor original con ``UNIQUE(entity_id, fingerprint)``:
la deduplicación es idempotente por huella canónica, no por valor.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    ForeignKey,
    Identity,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class StateEvent(Base):
    """Muestra de estado inmutable procedente de una fuente.

    - ``occurred_at``: instante de origen (``last_changed`` de HA).
    - ``received_at``: instante en que PAH la recibió.
    - ``attributes``: subconjunto permitido; el GPS crudo nunca pasa por aquí.
    - ``quality``: marcadores combinables (observed/missing/invalid/...).
    """

    __tablename__ = "state_events"
    __table_args__ = (
        UniqueConstraint("entity_id", "fingerprint", name="uq_state_events_entity_fingerprint"),
        Index("ix_state_events_entity_occurred_at", "entity_id", "occurred_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    entity_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("entities.id", ondelete="CASCADE")
    )
    occurred_at: Mapped[datetime] = mapped_column()
    received_at: Mapped[datetime] = mapped_column(server_default=func.now())
    state_raw: Mapped[str] = mapped_column(Text)
    value_numeric: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    unit: Mapped[str | None] = mapped_column(String(32))
    attributes: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    quality: Mapped[list[str]] = mapped_column(ARRAY(String(64)), default=list, server_default="{}")
    fingerprint: Mapped[str] = mapped_column(String(64))

    def __repr__(self) -> str:  # pragma: no cover - solo depuración
        return (
            f"StateEvent(entity_id={self.entity_id}, occurred_at={self.occurred_at!s}, "
            f"state_raw={self.state_raw!r}, quality={self.quality})"
        )


class CollectionRun(Base):
    """Ejecución de un job de adquisición con resultado saneado."""

    __tablename__ = "collection_runs"
    __table_args__ = (Index("ix_collection_runs_job_started", "job_key", "started_at"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    job_key: Mapped[str] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    ended_at: Mapped[datetime | None] = mapped_column()
    status: Mapped[str] = mapped_column(String(16), default="running")
    counts: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    sanitized_error: Mapped[str | None] = mapped_column(Text)
    cursor: Mapped[dict | None] = mapped_column(JSONB)


class CollectionCursor(Base):
    """Cursor de reanudación por fuente y flujo (T02)."""

    __tablename__ = "collection_cursors"
    __table_args__ = (
        UniqueConstraint("source_id", "stream", name="uq_collection_cursors_source_stream"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    source_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("data_sources.id", ondelete="CASCADE")
    )
    stream: Mapped[str] = mapped_column(String(128))
    last_event_at: Mapped[datetime | None] = mapped_column()
    last_success_at: Mapped[datetime | None] = mapped_column()
    opaque_cursor: Mapped[dict | None] = mapped_column(JSONB)
