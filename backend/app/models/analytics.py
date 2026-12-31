"""Tablas de análisis diario (fase 2: energía y climatización).

Diseño según docs/database.md:
- ``energy_daily``: una fila por (día, métrica); ``value_kwh`` guarda el
  valor numérico (kWh para energías, % para porcentajes con su unidad en la
  API, nunca 0 artificial: NULL significa ausencia).
- ``climate_daily``: por (día, equipo): segundos encendido, energía, was_on;
  ``compressor_seconds`` NULL hasta validación física (T10).
- ``climate_intervals``: intervalos sin solape por equipo y día; se
  reconstruyen en cada consolidación (idempotente).
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    Identity,
    Index,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class EnergyDaily(Base):
    """Métrica de energía por día civil local, con provenance completa."""

    __tablename__ = "energy_daily"
    __table_args__ = (Index("ix_energy_daily_date_metric", "local_date", "metric_key"),)

    local_date: Mapped[date] = mapped_column(Date, primary_key=True)
    metric_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value_kwh: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    coverage: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    quality: Mapped[list[str]] = mapped_column(ARRAY(String(64)), default=list, server_default="{}")
    source_key: Mapped[str] = mapped_column(String(64))
    method_version: Mapped[str] = mapped_column(String(32))
    computed_at: Mapped[datetime] = mapped_column(server_default="now()")
    sanitized_error: Mapped[str | None] = mapped_column(Text)


class ClimateDaily(Base):
    """Resumen diario por equipo de climatización."""

    __tablename__ = "climate_daily"
    __table_args__ = (Index("ix_climate_daily_date_equipment", "local_date", "equipment_key"),)

    local_date: Mapped[date] = mapped_column(Date, primary_key=True)
    equipment_key: Mapped[str] = mapped_column(String(32), primary_key=True)
    on_seconds: Mapped[int | None] = mapped_column()
    energy_kwh: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    was_on: Mapped[bool | None] = mapped_column()
    compressor_seconds: Mapped[int | None] = mapped_column()
    coverage: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    quality: Mapped[list[str]] = mapped_column(ARRAY(String(64)), default=list, server_default="{}")
    method_version: Mapped[str] = mapped_column(String(32))
    computed_at: Mapped[datetime] = mapped_column(server_default="now()")


class ClimateInterval(Base):
    """Intervalo de encendido por equipo; sin solapes para el mismo equipo.

    Se reconstruye por completo al reconsolidar el día: la tabla es derivada
    y auditabile, no un acumulado.
    """

    __tablename__ = "climate_intervals"
    __table_args__ = (
        Index("ix_climate_intervals_equipment_start", "equipment_key", "start_at"),
        Index("ix_climate_intervals_date", "local_date"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    equipment_key: Mapped[str] = mapped_column(String(32))
    local_date: Mapped[date] = mapped_column(Date)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    mode: Mapped[str] = mapped_column(String(16))
    validity: Mapped[str] = mapped_column(String(16), default="observed")
    method_version: Mapped[str] = mapped_column(String(32))
