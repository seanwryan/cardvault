"""Add checklist classification columns and manual ownership links.

Revision ID: 010_collection_progress
Revises: 009_card_set_checklist
Create Date: 2026-07-29
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "010_collection_progress"
down_revision: Union[str, Sequence[str], None] = "009_card_set_checklist"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    catalog_cols = {c["name"] for c in inspector.get_columns("catalog_cards")}

    with op.batch_alter_table("catalog_cards") as batch_op:
        if "checklist_group" not in catalog_cols:
            batch_op.add_column(
                sa.Column("checklist_group", sa.String(length=32), nullable=True)
            )
        if "subset_name" not in catalog_cols:
            batch_op.add_column(
                sa.Column("subset_name", sa.String(length=255), nullable=True)
            )
        if "parallel_name" not in catalog_cols:
            batch_op.add_column(
                sa.Column("parallel_name", sa.String(length=255), nullable=True)
            )
        if "card_number_normalized" not in catalog_cols:
            batch_op.add_column(
                sa.Column("card_number_normalized", sa.String(length=64), nullable=True)
            )
        if "player_normalized" not in catalog_cols:
            batch_op.add_column(
                sa.Column("player_normalized", sa.String(length=255), nullable=True)
            )
        if "team_normalized" not in catalog_cols:
            batch_op.add_column(
                sa.Column("team_normalized", sa.String(length=255), nullable=True)
            )

    tables = set(inspector.get_table_names())
    if "card_checklist_links" not in tables:
        op.create_table(
            "card_checklist_links",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("card_id", sa.String(length=36), nullable=False),
            sa.Column("catalog_card_id", sa.String(length=36), nullable=False),
            sa.Column("collection_id", sa.String(length=36), nullable=False),
            sa.Column("match_method", sa.String(length=32), nullable=False),
            sa.Column("is_manual", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(["card_id"], ["cards.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(
                ["catalog_card_id"], ["catalog_cards.id"], ondelete="CASCADE"
            ),
            sa.ForeignKeyConstraint(
                ["collection_id"], ["collections.id"], ondelete="CASCADE"
            ),
            sa.UniqueConstraint("card_id", name="uq_card_checklist_link_card"),
        )
        op.create_index(
            "ix_card_checklist_links_catalog_card_id",
            "card_checklist_links",
            ["catalog_card_id"],
        )
        op.create_index(
            "ix_card_checklist_links_collection_id",
            "card_checklist_links",
            ["collection_id"],
        )

    # Helpful lookup indexes (idempotent-ish via try).
    with op.batch_alter_table("catalog_cards") as batch_op:
        existing = {ix["name"] for ix in inspector.get_indexes("catalog_cards")}
        if "ix_catalog_cards_checklist_group" not in existing:
            batch_op.create_index(
                "ix_catalog_cards_checklist_group", ["checklist_group"]
            )
        if "ix_catalog_cards_card_number_normalized" not in existing:
            batch_op.create_index(
                "ix_catalog_cards_card_number_normalized",
                ["card_number_normalized"],
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "card_checklist_links" in tables:
        op.drop_table("card_checklist_links")

    catalog_cols = {c["name"] for c in inspector.get_columns("catalog_cards")}
    with op.batch_alter_table("catalog_cards") as batch_op:
        for col in (
            "team_normalized",
            "player_normalized",
            "card_number_normalized",
            "parallel_name",
            "subset_name",
            "checklist_group",
        ):
            if col in catalog_cols:
                batch_op.drop_column(col)
