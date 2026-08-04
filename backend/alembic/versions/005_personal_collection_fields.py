"""Add personal collection status fields to cards.

Revision ID: 005_personal_collection_fields
Revises: 004_cardsight_infra
Create Date: 2026-07-29

Additive only — preserves existing inventory rows.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "005_personal_collection_fields"
down_revision: Union[str, Sequence[str], None] = "004_cardsight_infra"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {col["name"] for col in inspector.get_columns("cards")}

    with op.batch_alter_table("cards") as batch_op:
        if "favorite" not in columns:
            batch_op.add_column(
                sa.Column(
                    "favorite",
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.false(),
                )
            )
        if "for_trade" not in columns:
            batch_op.add_column(
                sa.Column(
                    "for_trade",
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.false(),
                )
            )
        if "for_sale" not in columns:
            batch_op.add_column(
                sa.Column(
                    "for_sale",
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.false(),
                )
            )
        if "wishlist" not in columns:
            batch_op.add_column(
                sa.Column(
                    "wishlist",
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.false(),
                )
            )
        if "purchase_date" not in columns:
            batch_op.add_column(sa.Column("purchase_date", sa.Date(), nullable=True))

    # Drop temporary server defaults after backfill.
    with op.batch_alter_table("cards") as batch_op:
        if "favorite" not in columns:
            batch_op.alter_column("favorite", server_default=None)
        if "for_trade" not in columns:
            batch_op.alter_column("for_trade", server_default=None)
        if "for_sale" not in columns:
            batch_op.alter_column("for_sale", server_default=None)
        if "wishlist" not in columns:
            batch_op.alter_column("wishlist", server_default=None)

    # Refresh column set for index creation.
    inspector = sa.inspect(bind)
    columns = {col["name"] for col in inspector.get_columns("cards")}
    indexes = {idx["name"] for idx in inspector.get_indexes("cards")}

    if "favorite" in columns and "ix_cards_favorite" not in indexes:
        op.create_index("ix_cards_favorite", "cards", ["favorite"])
    if "for_trade" in columns and "ix_cards_for_trade" not in indexes:
        op.create_index("ix_cards_for_trade", "cards", ["for_trade"])
    if "for_sale" in columns and "ix_cards_for_sale" not in indexes:
        op.create_index("ix_cards_for_sale", "cards", ["for_sale"])
    if "wishlist" in columns and "ix_cards_wishlist" not in indexes:
        op.create_index("ix_cards_wishlist", "cards", ["wishlist"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {col["name"] for col in inspector.get_columns("cards")}
    indexes = {idx["name"] for idx in inspector.get_indexes("cards")}

    for name in (
        "ix_cards_wishlist",
        "ix_cards_for_sale",
        "ix_cards_for_trade",
        "ix_cards_favorite",
    ):
        if name in indexes:
            op.drop_index(name, table_name="cards")

    with op.batch_alter_table("cards") as batch_op:
        if "purchase_date" in columns:
            batch_op.drop_column("purchase_date")
        if "wishlist" in columns:
            batch_op.drop_column("wishlist")
        if "for_sale" in columns:
            batch_op.drop_column("for_sale")
        if "for_trade" in columns:
            batch_op.drop_column("for_trade")
        if "favorite" in columns:
            batch_op.drop_column("favorite")
