"""Fase 3b: movilidad, paradas, locales, candidatos y visitas.

Revision ID: 0004_mobility
Revises: 0003_activity
Create Date: 2026-12-31
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004_mobility"
down_revision = "0003_activity"
branch_labels = None
depends_on = None

TEXT_ARRAY_EMPTY = sa.text("'{}'")
JSONB_EMPTY = sa.text("'{}'::jsonb")


def upgrade() -> None:
    op.create_table(
        "location_samples",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True, autoincrement=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("accuracy_m", sa.Float(), nullable=True),
        sa.Column("speed_mps", sa.Float(), nullable=True),
        sa.Column(
            "zone_keys",
            postgresql.ARRAY(sa.String(length=64)),
            nullable=False,
            server_default=TEXT_ARRAY_EMPTY,
        ),
        sa.Column(
            "quality",
            postgresql.ARRAY(sa.String(length=64)),
            nullable=False,
            server_default=TEXT_ARRAY_EMPTY,
        ),
        sa.Column(
            "source_id",
            sa.BigInteger(),
            sa.ForeignKey("data_sources.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.UniqueConstraint("fingerprint", name="uq_location_samples_fingerprint"),
        sa.CheckConstraint("latitude BETWEEN -90 AND 90", name="ck_location_samples_lat"),
        sa.CheckConstraint("longitude BETWEEN -180 AND 180", name="ck_location_samples_lon"),
    )
    op.create_index("ix_location_samples_observed_at", "location_samples", ["observed_at"])
    op.create_index("ix_location_samples_lat_lon", "location_samples", ["latitude", "longitude"])

    op.create_table(
        "known_zones",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True, autoincrement=True),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("radius_m", sa.Integer(), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column(
            "source", sa.String(length=32), nullable=False, server_default=sa.text("'ha_map'")
        ),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("key", name="uq_known_zones_key"),
    )

    op.create_table(
        "detected_stops",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True, autoincrement=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("center_latitude", sa.Float(), nullable=True),
        sa.Column("center_longitude", sa.Float(), nullable=True),
        sa.Column("accuracy_m", sa.Float(), nullable=True),
        sa.Column("samples_count", sa.Integer(), nullable=False),
        sa.Column("coverage", sa.Float(), nullable=True),
        sa.Column("confidence", sa.String(length=16), nullable=False),
        sa.Column(
            "status", sa.String(length=16), nullable=False, server_default=sa.text("'pending'")
        ),
        sa.Column("excluded_zone", sa.String(length=64), nullable=True),
        sa.Column("algorithm_version", sa.String(length=32), nullable=False),
    )
    op.create_index("ix_detected_stops_started_at", "detected_stops", ["started_at"])

    op.create_table(
        "places",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column(
            "source", sa.String(length=16), nullable=False, server_default=sa.text("'manual'")
        ),
        sa.Column("osm_type", sa.String(length=16), nullable=True),
        sa.Column("osm_id", sa.BigInteger(), nullable=True),
        sa.Column("osm_version", sa.Integer(), nullable=True),
        sa.Column("tags", postgresql.JSONB(), nullable=False, server_default=JSONB_EMPTY),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )

    op.create_table(
        "place_candidates",
        sa.Column(
            "stop_id",
            sa.BigInteger(),
            sa.ForeignKey("detected_stops.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "place_id",
            sa.BigInteger(),
            sa.ForeignKey("places.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("distance_m", sa.Float(), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("reasons", postgresql.JSONB(), nullable=False, server_default=JSONB_EMPTY),
        sa.Column(
            "source",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'local_catalog'"),
        ),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.UniqueConstraint("stop_id", "place_id", name="uq_place_candidates_stop_place"),
    )

    op.create_table(
        "visits",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True, autoincrement=True),
        sa.Column(
            "stop_id",
            sa.BigInteger(),
            sa.ForeignKey("detected_stops.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "place_id",
            sa.BigInteger(),
            sa.ForeignKey("places.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column(
            "status", sa.String(length=16), nullable=False, server_default=sa.text("'pending'")
        ),
        sa.Column(
            "confidence", sa.String(length=16), nullable=False, server_default=sa.text("'low'")
        ),
        sa.Column("manual_override", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("revision", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("stop_id", name="uq_visits_stop"),
    )
    op.create_index("ix_visits_date_status", "visits", ["local_date", "status"])

    op.create_table(
        "place_corrections",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True, autoincrement=True),
        sa.Column("visit_id", sa.BigInteger(), sa.ForeignKey("visits.id"), nullable=True),
        sa.Column("place_id", sa.BigInteger(), sa.ForeignKey("places.id"), nullable=True),
        sa.Column(
            "at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")
        ),
        sa.Column("before", postgresql.JSONB(), nullable=False, server_default=JSONB_EMPTY),
        sa.Column("after", postgresql.JSONB(), nullable=False, server_default=JSONB_EMPTY),
        sa.Column("actor", sa.String(length=64), nullable=False),
        sa.Column("reason", sa.String(length=200), nullable=True),
    )
    op.create_index("ix_place_corrections_visit", "place_corrections", ["visit_id"])


def downgrade() -> None:
    op.drop_index("ix_place_corrections_visit", table_name="place_corrections")
    op.drop_table("place_corrections")
    op.drop_index("ix_visits_date_status", table_name="visits")
    op.drop_table("visits")
    op.drop_table("place_candidates")
    op.drop_table("places")
    op.drop_index("ix_detected_stops_started_at", table_name="detected_stops")
    op.drop_table("detected_stops")
    op.drop_table("known_zones")
    op.drop_index("ix_location_samples_lat_lon", table_name="location_samples")
    op.drop_index("ix_location_samples_observed_at", table_name="location_samples")
    op.drop_table("location_samples")
