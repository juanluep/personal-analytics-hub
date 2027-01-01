"""Fase 4: meteorología diaria (docs/database.md, F06).

Una fila por (día, proveedor, dataset, referencia): el reanálisis de
Open-Meteo y la observación de AEMET coexisten (T20) y la referencia es la
rejilla real del modelo o el identificador de estación, nunca el domicilio.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Date,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class WeatherDaily(Base):
    """Datos meteorológicos diarios con procedencia completa.

    - ``sunshine_seconds`` se almacena en segundos; la presentación en horas
      es s/3600 (docs/weather.md).
    - ``quality``: ``estimated`` para reanálisis (modelo, no estación);
      ``observed`` para estación. Nunca se presenta el modelo como
      observación (F06).
    - ``revision`` sube solo cuando un re-fetch cambia valores (T20).
    """

    __tablename__ = "weather_daily"
    __table_args__ = (
        UniqueConstraint(
            "local_date",
            "provider",
            "dataset",
            "reference_key",
            name="uq_weather_daily_provenance",
        ),
        Index("ix_weather_daily_date", "local_date"),
    )

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    local_date: Mapped[date] = mapped_column(Date)
    provider: Mapped[str] = mapped_column(String(32))
    dataset: Mapped[str] = mapped_column(String(32))
    reference_key: Mapped[str] = mapped_column(String(64))
    mean_c: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    min_c: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    max_c: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    precipitation_mm: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    sunshine_seconds: Mapped[int | None] = mapped_column()
    radiation_mj_m2: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    humidity_mean_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    fetched_at: Mapped[datetime] = mapped_column(server_default=func.now())
    quality: Mapped[list[str]] = mapped_column(ARRAY(String(64)), default=list, server_default="{}")
    revision: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
