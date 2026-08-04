"""Add optional catalog and valuation provenance fields to cards.

Revision ID: 002_card_provenance
Revises: 001_add_collections
Create Date: 2026-07-28

Additive only — does not drop tables or delete existing rows.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "002_card_provenance"
down_revision: Union[str, Sequence[str], None] = "001_add_collections"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _column_names(table: str) -> set:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    return {col["name"] for col in inspector.get_columns(table)}


def upgrade() -> None:
    """Add nullable provenance columns to cards."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "cards" not in inspector.get_table_names():
        return

    columns = _column_names("cards")
    with op.batch_alter_table("cards") as batch_op:
        if "catalog_provider" not in columns:
            batch_op.add_column(sa.Column("catalog_provider", sa.String(length=64), nullable=True))
        if "catalog_card_id" not in columns:
            batch_op.add_column(sa.Column("catalog_card_id", sa.String(length=128), nullable=True))
        if "valuation_source" not in columns:
            batch_op.add_column(sa.Column("valuation_source", sa.String(length=64), nullable=True))
        if "valuation_updated_at" not in columns:
            batch_op.add_column(
                sa.Column("valuation_updated_at", sa.DateTime(timezone=True), nullable=True)
            )
        if "valuation_confidence" not in columns:
            batch_op.add_column(
                sa.Column("valuation_confidence", sa.String(length=32), nullable=True)
            )
        if "valuation_is_manual" not in columns:
            batch_op.add_column(
                sa.Column(
                    "valuation_is_manual",
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.false(),
                )
            )


def downgrade() -> None:
    """Remove provenance columns without deleting card rows."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "cards" not in inspector.get_table_names():
        return

    columns = _column_names("cards")
    with op.batch_alter_table("cards") as batch_op:
        for name in (
            "valuation_is_manual",
            "valuation_confidence",
            "valuation_updated_at",
            "valuation_source",
            "catalog_card_id",
            "catalog_provider",
        ):
            if name in columns:
                batch_op.drop_column(name)
