"""Fase 4: tabla weather_daily con procedencia (día, proveedor, dataset, ref).

Revision ID: 0005_weather
Revises: 0004_mobility
Create Date: 2027-01-01
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005_weather"
down_revision = "0004_mobility"
branch_labels = None
depends_on = None

TEXT_ARRAY_EMPTY = sa.text("'{}'")


def upgrade() -> None:
    op.create_table(
        "weather_daily",
        sa.Column("id", sa.Integer(), sa.Identity(), primary_key=True, autoincrement=True),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("dataset", sa.String(length=32), nullable=False),
        sa.Column("reference_key", sa.String(length=64), nullable=False),
        sa.Column("mean_c", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("min_c", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("max_c", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("precipitation_mm", sa.Numeric(precision=7, scale=2), nullable=True),
        sa.Column("sunshine_seconds", sa.Integer(), nullable=True),
        sa.Column("radiation_mj_m2", sa.Numeric(precision=7, scale=2), nullable=True),
        sa.Column("humidity_mean_pct", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "quality",
            postgresql.ARRAY(sa.String(length=64)),
            nullable=False,
            server_default=TEXT_ARRAY_EMPTY,
        ),
        sa.Column("revision", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.UniqueConstraint(
            "local_date",
            "provider",
            "dataset",
            "reference_key",
            name="uq_weather_daily_provenance",
        ),
    )
    op.create_index("ix_weather_daily_date", "weather_daily", ["local_date"])


def downgrade() -> None:
    op.drop_index("ix_weather_daily_date", table_name="weather_daily")
    op.drop_table("weather_daily")
