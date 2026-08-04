"""Add collections table and optional card.collection_id.

Revision ID: 001_add_collections
Revises:
Create Date: 2026-07-28

This migration is additive and safe for the existing local SQLite database:
- Creates the ``collections`` table if missing
- Adds nullable ``collection_id`` to ``cards`` if missing
- Does not drop or recreate ``cards`` or delete existing rows
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "001_add_collections"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_names() -> set[str]:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    return set(inspector.get_table_names())


def _column_names(table: str) -> set[str]:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    return {col["name"] for col in inspector.get_columns(table)}


def upgrade() -> None:
    """Create collections and link cards without destroying existing data."""
    tables = _table_names()

    if "collections" not in tables:
        op.create_table(
            "collections",
            sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
            sa.Column("name", sa.String(length=255), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("parent_id", sa.String(length=36), nullable=True),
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
                ["parent_id"],
                ["collections.id"],
                name="fk_collections_parent_id",
                ondelete="RESTRICT",
            ),
        )
        op.create_index("ix_collections_parent_id", "collections", ["parent_id"])

    if "cards" in _table_names():
        columns = _column_names("cards")
        if "collection_id" not in columns:
            with op.batch_alter_table("cards") as batch_op:
                batch_op.add_column(
                    sa.Column("collection_id", sa.String(length=36), nullable=True)
                )
                batch_op.create_index("ix_cards_collection_id", ["collection_id"])
                batch_op.create_foreign_key(
                    "fk_cards_collection_id",
                    "collections",
                    ["collection_id"],
                    ["id"],
                    ondelete="RESTRICT",
                )


def downgrade() -> None:
    """Remove collection linkage. Does not delete card rows."""
    tables = _table_names()

    if "cards" in tables and "collection_id" in _column_names("cards"):
        with op.batch_alter_table("cards") as batch_op:
            batch_op.drop_constraint("fk_cards_collection_id", type_="foreignkey")
            batch_op.drop_index("ix_cards_collection_id")
            batch_op.drop_column("collection_id")

    if "collections" in _table_names():
        op.drop_index("ix_collections_parent_id", table_name="collections")
        op.drop_table("collections")
