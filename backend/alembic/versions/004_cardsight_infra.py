"""Add provider cache, API usage, and valuation history tables.

Revision ID: 004_cardsight_infra
Revises: 003_local_catalog
Create Date: 2026-07-29

Additive only — preserves existing cards, collections, catalog, and provenance.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "004_cardsight_infra"
down_revision: Union[str, Sequence[str], None] = "003_local_catalog"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "api_usage_events" not in tables:
        op.create_table(
            "api_usage_events",
            sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
            sa.Column("provider", sa.String(length=64), nullable=False),
            sa.Column("operation", sa.String(length=64), nullable=False),
            sa.Column(
                "occurred_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("(CURRENT_TIMESTAMP)"),
                nullable=False,
            ),
            sa.Column("success", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("response_status", sa.Integer(), nullable=True),
            sa.Column(
                "counted_against_budget",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
            sa.Column("cache_hit", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("request_fingerprint", sa.String(length=64), nullable=True),
            sa.Column("card_id", sa.String(length=128), nullable=True),
            sa.Column("error_code", sa.String(length=64), nullable=True),
        )
        op.create_index("ix_api_usage_events_provider", "api_usage_events", ["provider"])
        op.create_index("ix_api_usage_events_operation", "api_usage_events", ["operation"])
        op.create_index("ix_api_usage_events_occurred_at", "api_usage_events", ["occurred_at"])
        op.create_index("ix_api_usage_events_card_id", "api_usage_events", ["card_id"])

    if "provider_cache_entries" not in tables:
        op.create_table(
            "provider_cache_entries",
            sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
            sa.Column("provider", sa.String(length=64), nullable=False),
            sa.Column("operation", sa.String(length=64), nullable=False),
            sa.Column("cache_key", sa.String(length=128), nullable=False),
            sa.Column("response_json", sa.Text(), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("(CURRENT_TIMESTAMP)"),
                nullable=False,
            ),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint(
                "provider",
                "operation",
                "cache_key",
                name="uq_provider_cache_entry",
            ),
        )
        op.create_index(
            "ix_provider_cache_entries_expires_at",
            "provider_cache_entries",
            ["expires_at"],
        )

    if "card_valuation_history" not in tables:
        op.create_table(
            "card_valuation_history",
            sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
            sa.Column("card_id", sa.String(length=36), nullable=False),
            sa.Column("provider", sa.String(length=64), nullable=False),
            sa.Column("estimated_value", sa.String(length=32), nullable=True),
            sa.Column("currency", sa.String(length=8), nullable=False, server_default="USD"),
            sa.Column(
                "checked_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("(CURRENT_TIMESTAMP)"),
                nullable=False,
            ),
            sa.Column("confidence", sa.String(length=32), nullable=True),
            sa.Column("metadata_json", sa.Text(), nullable=True),
        )
        op.create_index(
            "ix_card_valuation_history_card_id",
            "card_valuation_history",
            ["card_id"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "card_valuation_history" in tables:
        op.drop_index("ix_card_valuation_history_card_id", table_name="card_valuation_history")
        op.drop_table("card_valuation_history")

    if "provider_cache_entries" in tables:
        op.drop_index(
            "ix_provider_cache_entries_expires_at",
            table_name="provider_cache_entries",
        )
        op.drop_table("provider_cache_entries")

    if "api_usage_events" in tables:
        op.drop_index("ix_api_usage_events_card_id", table_name="api_usage_events")
        op.drop_index("ix_api_usage_events_occurred_at", table_name="api_usage_events")
        op.drop_index("ix_api_usage_events_operation", table_name="api_usage_events")
        op.drop_index("ix_api_usage_events_provider", table_name="api_usage_events")
        op.drop_table("api_usage_events")
