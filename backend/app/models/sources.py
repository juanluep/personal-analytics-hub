"""Catálogo: fuentes de datos y entidades declaradas (docs/database.md).

La configuración almacenada no contiene secretos: URL y token de HA viven en
el entorno, nunca en la base de datos.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import BigInteger, Date, ForeignKey, Identity, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class DataSource(Base):
    """Fuente de datos (p. ej. ``home_assistant``)."""

    __tablename__ = "data_sources"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True)
    kind: Mapped[str] = mapped_column(String(32))
    enabled: Mapped[bool] = mapped_column(default=True)
    config: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    last_success_at: Mapped[datetime | None] = mapped_column()

    def __repr__(self) -> str:  # pragma: no cover - solo depuración
        return f"DataSource(key={self.key!r}, enabled={self.enabled})"


class Entity(Base):
    """Entidad declarada en el mapa (``config/entities.example.json``).

    ``role`` describe el uso interno (power, energy_total, temperature...);
    ``kind`` es el prefijo de HA (sensor, binary_sensor, climate, switch).
    """

    __tablename__ = "entities"
    __table_args__ = (
        UniqueConstraint("source_id", "entity_id", name="uq_entities_source_entity"),
        Index("ix_entities_entity_id", "entity_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    source_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("data_sources.id", ondelete="CASCADE")
    )
    entity_id: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(64))
    unit: Mapped[str | None] = mapped_column(String(32))
    kind: Mapped[str] = mapped_column(String(32))
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)

    def __repr__(self) -> str:  # pragma: no cover - solo depuración
        return f"Entity(entity_id={self.entity_id!r}, role={self.role!r})"
