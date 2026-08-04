"""Add local catalog_sets and catalog_cards tables.

Revision ID: 003_local_catalog
Revises: 002_card_provenance
Create Date: 2026-07-28

Additive only — preserves existing cards, collections, and provenance.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "003_local_catalog"
down_revision: Union[str, Sequence[str], None] = "002_card_provenance"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "catalog_sets" not in tables:
        op.create_table(
            "catalog_sets",
            sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
            sa.Column("sport", sa.Enum("baseball", "basketball", name="sport_enum", create_constraint=False), nullable=False),
            sa.Column("season", sa.String(length=32), nullable=False),
            sa.Column("year", sa.Integer(), nullable=True),
            sa.Column("manufacturer", sa.String(length=255), nullable=False),
            sa.Column("product_name", sa.String(length=255), nullable=False),
            sa.Column("release_name", sa.String(length=255), nullable=True),
            sa.Column("source_name", sa.String(length=255), nullable=False),
            sa.Column("source_url", sa.String(length=1024), nullable=True),
            sa.Column("source_date", sa.Date(), nullable=True),
            sa.Column(
                "imported_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("(CURRENT_TIMESTAMP)"),
                nullable=False,
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("(CURRENT_TIMESTAMP)"),
                nullable=False,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("(CURRENT_TIMESTAMP)"),
                nullable=False,
            ),
        )
        op.create_index("ix_catalog_sets_sport", "catalog_sets", ["sport"])
        op.create_index("ix_catalog_sets_season", "catalog_sets", ["season"])
        op.create_index("ix_catalog_sets_year", "catalog_sets", ["year"])
        op.create_index("ix_catalog_sets_manufacturer", "catalog_sets", ["manufacturer"])
        op.create_index("ix_catalog_sets_product_name", "catalog_sets", ["product_name"])

    if "catalog_cards" not in tables:
        op.create_table(
            "catalog_cards",
            sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
            sa.Column("catalog_set_id", sa.String(length=36), nullable=False),
            sa.Column("sport", sa.Enum("baseball", "basketball", name="sport_enum", create_constraint=False), nullable=False),
            sa.Column("season", sa.String(length=32), nullable=False),
            sa.Column("manufacturer", sa.String(length=255), nullable=False),
            sa.Column("product_name", sa.String(length=255), nullable=False),
            sa.Column("card_number", sa.String(length=64), nullable=False),
            sa.Column("player_name", sa.String(length=255), nullable=False),
            sa.Column("team", sa.String(length=255), nullable=True),
            sa.Column("subset", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("parallel", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("rookie_card", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("autograph", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("memorabilia", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("variation", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("source_record_id", sa.String(length=128), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("(CURRENT_TIMESTAMP)"),
                nullable=False,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("(CURRENT_TIMESTAMP)"),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(
                ["catalog_set_id"],
                ["catalog_sets.id"],
                name="fk_catalog_cards_set_id",
                ondelete="CASCADE",
            ),
            sa.UniqueConstraint(
                "sport",
                "season",
                "manufacturer",
                "product_name",
                "card_number",
                "player_name",
                "subset",
                "parallel",
                "variation",
                name="uq_catalog_cards_identity",
            ),
        )
        op.create_index("ix_catalog_cards_catalog_set_id", "catalog_cards", ["catalog_set_id"])
        op.create_index("ix_catalog_cards_sport", "catalog_cards", ["sport"])
        op.create_index("ix_catalog_cards_season", "catalog_cards", ["season"])
        op.create_index("ix_catalog_cards_manufacturer", "catalog_cards", ["manufacturer"])
        op.create_index("ix_catalog_cards_product_name", "catalog_cards", ["product_name"])
        op.create_index("ix_catalog_cards_card_number", "catalog_cards", ["card_number"])
        op.create_index("ix_catalog_cards_player_name", "catalog_cards", ["player_name"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "catalog_cards" in tables:
        op.drop_table("catalog_cards")
    if "catalog_sets" in tables:
        op.drop_table("catalog_sets")
