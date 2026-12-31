"""Fase 3: actividad personal diaria, sesiones de Pilates y auditoría.

Diseño según docs/database.md:
- ``activity_daily``: clasificación booleana independiente, NULL = desconocido
  (nunca se registran horas laborales).
- ``pilates_sessions``: sesión por estancia >=30 min, sin GPS exacto.
- ``audit_events``: correcciones manuales con detalles mínimos.

La revisión manual prevalece y se conserva al recalcular (revision +1 en
cada corrección; ``expected_revision`` erróneo -> 409, T23 completo).
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Identity,
    Index,
    Integer,
    String,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ActivityDaily(Base):
    """Clasificación diaria de trabajo y Pilates (F01, F02)."""

    __tablename__ = "activity_daily"

    local_date: Mapped[date] = mapped_column(Date, primary_key=True)
    office: Mapped[bool | None] = mapped_column(Boolean)
    remote_work: Mapped[bool | None] = mapped_column(Boolean)
    pilates: Mapped[bool | None] = mapped_column(Boolean)
    pilates_sessions: Mapped[int | None] = mapped_column(Integer)
    quality: Mapped[list[str]] = mapped_column(ARRAY(String(64)), default=list, server_default="{}")
    evidence: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    manual_override: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    revision: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    method_version: Mapped[str | None] = mapped_column(String(32))
    computed_at: Mapped[datetime] = mapped_column(server_default="now()")

    def __repr__(self) -> str:  # pragma: no cover - solo depuración
        return (
            f"ActivityDaily(date={self.local_date!s}, office={self.office}, "
            f"remote_work={self.remote_work}, revision={self.revision})"
        )


class PilatesSession(Base):
    """Sesión de Pilates del día; sin coordenadas exactas."""

    __tablename__ = "pilates_sessions"
    __table_args__ = (Index("ix_pilates_sessions_date", "local_date"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    local_date: Mapped[date] = mapped_column(Date)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confidence: Mapped[float | None] = mapped_column()
    manual_override: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    status: Mapped[str] = mapped_column(String(16), default="derived")
    method_version: Mapped[str | None] = mapped_column(String(32))


class AuditEvent(Base):
    """Correcciones manuales con detalles mínimos (docs/database.md)."""

    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_events_object", "object_type", "object_id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    at: Mapped[datetime] = mapped_column(server_default="now()")
    actor: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(64))
    object_type: Mapped[str] = mapped_column(String(64))
    object_id: Mapped[str] = mapped_column(String(64))
    details: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
