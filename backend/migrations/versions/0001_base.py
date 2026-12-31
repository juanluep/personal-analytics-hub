"""Base de PAH: catálogo, ingesta y autenticación (fase 1).

Tablas según docs/database.md, limitadas al alcance de la fase 1 del roadmap:
data_sources, entities, state_events, collection_runs, collection_cursors y
users/sessions (autenticación mínima de T23). location_samples y el resto de
tablas llegan con sus fases.

Revision ID: 0001_base
Revises:
Create Date: 2026-12-31
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001_base"
down_revision = None
branch_labels = None
depends_on = None

JSONB_EMPTY = sa.text("'{}'::jsonb")
TEXT_ARRAY_EMPTY = sa.text("'{}'")


def upgrade() -> None:
    op.create_table(
        "data_sources",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True, autoincrement=True),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("config", postgresql.JSONB(), nullable=False, server_default=JSONB_EMPTY),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("key", name="uq_data_sources_key"),
    )

    op.create_table(
        "entities",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True, autoincrement=True),
        sa.Column(
            "source_id",
            sa.BigInteger(),
            sa.ForeignKey("data_sources.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("entity_id", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=64), nullable=False),
        sa.Column("unit", sa.String(length=32), nullable=True),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=True),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.UniqueConstraint("source_id", "entity_id", name="uq_entities_source_entity"),
    )
    op.create_index("ix_entities_entity_id", "entities", ["entity_id"])

    op.create_table(
        "state_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True, autoincrement=True),
        sa.Column(
            "entity_id",
            sa.BigInteger(),
            sa.ForeignKey("entities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("state_raw", sa.Text(), nullable=False),
        sa.Column("value_numeric", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("unit", sa.String(length=32), nullable=True),
        sa.Column("attributes", postgresql.JSONB(), nullable=False, server_default=JSONB_EMPTY),
        sa.Column(
            "quality",
            postgresql.ARRAY(sa.String(length=64)),
            nullable=False,
            server_default=TEXT_ARRAY_EMPTY,
        ),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.UniqueConstraint("entity_id", "fingerprint", name="uq_state_events_entity_fingerprint"),
    )
    op.create_index(
        "ix_state_events_entity_occurred_at", "state_events", ["entity_id", "occurred_at"]
    )

    op.create_table(
        "collection_runs",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True, autoincrement=True),
        sa.Column("job_key", sa.String(length=64), nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "status", sa.String(length=16), nullable=False, server_default=sa.text("'running'")
        ),
        sa.Column("counts", postgresql.JSONB(), nullable=False, server_default=JSONB_EMPTY),
        sa.Column("sanitized_error", sa.Text(), nullable=True),
        sa.Column("cursor", postgresql.JSONB(), nullable=True),
    )
    op.create_index("ix_collection_runs_job_started", "collection_runs", ["job_key", "started_at"])

    op.create_table(
        "collection_cursors",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True, autoincrement=True),
        sa.Column(
            "source_id",
            sa.BigInteger(),
            sa.ForeignKey("data_sources.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("stream", sa.String(length=128), nullable=False),
        sa.Column("last_event_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("opaque_cursor", postgresql.JSONB(), nullable=True),
        sa.UniqueConstraint("source_id", "stream", name="uq_collection_cursors_source_stream"),
    )

    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True, autoincrement=True),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("password_hash", sa.String(length=256), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("username", name="uq_users_username"),
    )

    op.create_table(
        "sessions",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("csrf_token", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("token_hash", name="uq_sessions_token_hash"),
    )
    op.create_index("ix_sessions_user_id", "sessions", ["user_id"])


def downgrade() -> None:
    # Sin datos que conservar todavía; el orden inverso respeta las FK.
    op.drop_index("ix_sessions_user_id", table_name="sessions")
    op.drop_table("sessions")
    op.drop_table("users")
    op.drop_table("collection_cursors")
    op.drop_index("ix_collection_runs_job_started", table_name="collection_runs")
    op.drop_table("collection_runs")
    op.drop_index("ix_state_events_entity_occurred_at", table_name="state_events")
    op.drop_table("state_events")
    op.drop_index("ix_entities_entity_id", table_name="entities")
    op.drop_table("entities")
    op.drop_table("data_sources")
