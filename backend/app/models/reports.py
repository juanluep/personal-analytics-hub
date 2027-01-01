"""Fase 6: informes y preferencias editables (docs/database.md, F09).

- ``reports``: una fila por (tipo, periodo); ``revision`` sube al regenerar
  (T20) y el envío automático está desactivado hasta aprobación expresa.
- ``settings``: preferencias no secretas editables desde la UI (horarios de
  informes), separadas del entorno (secretos).
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    Identity,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Report(Base):
    """Informe generado: instantánea con versión de cálculo y estado.

    Estados: generated (sin enviar), sent, uncertain (SMTP sin confirmar),
    failed. El envío automático queda desactivado; el envío explícito es
    idempotente por periodo (una intención por periodo, T21).
    """

    __tablename__ = "reports"
    __table_args__ = (
        UniqueConstraint("report_type", "period_start", name="uq_reports_type_period"),
        Index("ix_reports_period", "period_start"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    report_type: Mapped[str] = mapped_column(String(16))  # daily | weekly
    period_start: Mapped[date] = mapped_column(Date)
    period_end_exclusive: Mapped[date] = mapped_column(Date)
    revision: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    data_snapshot: Mapped[dict] = mapped_column(JSONB)
    html: Mapped[str] = mapped_column(Text)
    plain_text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="generated")
    message_id: Mapped[str | None] = mapped_column(String(255))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)
    method_version: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AppSetting(Base):
    """Preferencia editable no secreta (horarios de informes, F09)."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
