"""Fase 3a: actividad diaria, sesiones de Pilates y auditoría.

Revision ID: 0003_activity
Revises: 0002_energy_climate
Create Date: 2026-12-31
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003_activity"
down_revision = "0002_energy_climate"
branch_labels = None
depends_on = None

TEXT_ARRAY_EMPTY = sa.text("'{}'")
JSONB_EMPTY = sa.text("'{}'::jsonb")


def upgrade() -> None:
    op.create_table(
        "activity_daily",
        sa.Column("local_date", sa.Date(), primary_key=True),
        sa.Column("office", sa.Boolean(), nullable=True),
        sa.Column("remote_work", sa.Boolean(), nullable=True),
        sa.Column("pilates", sa.Boolean(), nullable=True),
        sa.Column("pilates_sessions", sa.Integer(), nullable=True),
        sa.Column(
            "quality",
            postgresql.ARRAY(sa.String(length=64)),
            nullable=False,
            server_default=TEXT_ARRAY_EMPTY,
        ),
        sa.Column("evidence", postgresql.JSONB(), nullable=False, server_default=JSONB_EMPTY),
        sa.Column("manual_override", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("revision", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("method_version", sa.String(length=32), nullable=True),
        sa.Column(
            "computed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )

    op.create_table(
        "pilates_sessions",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True, autoincrement=True),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("manual_override", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column(
            "status", sa.String(length=16), nullable=False, server_default=sa.text("'derived'")
        ),
        sa.Column("method_version", sa.String(length=32), nullable=True),
    )
    op.create_index("ix_pilates_sessions_date", "pilates_sessions", ["local_date"])

    op.create_table(
        "audit_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True, autoincrement=True),
        sa.Column(
            "at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")
        ),
        sa.Column("actor", sa.String(length=64), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("object_type", sa.String(length=64), nullable=False),
        sa.Column("object_id", sa.String(length=64), nullable=False),
        sa.Column("details", postgresql.JSONB(), nullable=False, server_default=JSONB_EMPTY),
    )
    op.create_index("ix_audit_events_object", "audit_events", ["object_type", "object_id"])


def downgrade() -> None:
    op.drop_index("ix_audit_events_object", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_index("ix_pilates_sessions_date", table_name="pilates_sessions")
    op.drop_table("pilates_sessions")
    op.drop_table("activity_daily")
