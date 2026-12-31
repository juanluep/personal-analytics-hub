"""Fase 2: tablas de análisis de energía y climatización.

- energy_daily: PK(local_date, metric_key), valor NULL si ausencia (nunca 0).
- climate_daily: PK(local_date, equipment_key); compressor_seconds NULL.
- climate_intervals: reconstruidas por consolidación (sin solape por equipo).

Revision ID: 0002_energy_climate
Revises: 0001_base
Create Date: 2026-12-31
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002_energy_climate"
down_revision = "0001_base"
branch_labels = None
depends_on = None

JSONB_EMPTY = sa.text("'{}'::jsonb")
TEXT_ARRAY_EMPTY = sa.text("'{}'")


def upgrade() -> None:
    op.create_table(
        "energy_daily",
        sa.Column("local_date", sa.Date(), primary_key=True),
        sa.Column("metric_key", sa.String(length=64), primary_key=True),
        sa.Column("value_kwh", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("coverage", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column(
            "quality",
            postgresql.ARRAY(sa.String(length=64)),
            nullable=False,
            server_default=TEXT_ARRAY_EMPTY,
        ),
        sa.Column("source_key", sa.String(length=64), nullable=False),
        sa.Column("method_version", sa.String(length=32), nullable=False),
        sa.Column(
            "computed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("sanitized_error", sa.Text(), nullable=True),
    )
    op.create_index("ix_energy_daily_date_metric", "energy_daily", ["local_date", "metric_key"])

    op.create_table(
        "climate_daily",
        sa.Column("local_date", sa.Date(), primary_key=True),
        sa.Column("equipment_key", sa.String(length=32), primary_key=True),
        sa.Column("on_seconds", sa.Integer(), nullable=True),
        sa.Column("energy_kwh", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("was_on", sa.Boolean(), nullable=True),
        sa.Column("compressor_seconds", sa.Integer(), nullable=True),
        sa.Column("coverage", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column(
            "quality",
            postgresql.ARRAY(sa.String(length=64)),
            nullable=False,
            server_default=TEXT_ARRAY_EMPTY,
        ),
        sa.Column("method_version", sa.String(length=32), nullable=False),
        sa.Column(
            "computed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_climate_daily_date_equipment", "climate_daily", ["local_date", "equipment_key"]
    )

    op.create_table(
        "climate_intervals",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True, autoincrement=True),
        sa.Column("equipment_key", sa.String(length=32), nullable=False),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False),
        sa.Column(
            "validity", sa.String(length=16), nullable=False, server_default=sa.text("'observed'")
        ),
        sa.Column("method_version", sa.String(length=32), nullable=False),
    )
    op.create_index(
        "ix_climate_intervals_equipment_start", "climate_intervals", ["equipment_key", "start_at"]
    )
    op.create_index("ix_climate_intervals_date", "climate_intervals", ["local_date"])


def downgrade() -> None:
    op.drop_index("ix_climate_intervals_date", table_name="climate_intervals")
    op.drop_index("ix_climate_intervals_equipment_start", table_name="climate_intervals")
    op.drop_table("climate_intervals")
    op.drop_index("ix_climate_daily_date_equipment", table_name="climate_daily")
    op.drop_table("climate_daily")
    op.drop_index("ix_energy_daily_date_metric", table_name="energy_daily")
    op.drop_table("energy_daily")
