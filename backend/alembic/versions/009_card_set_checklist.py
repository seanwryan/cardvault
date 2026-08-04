"""Add CardSet checklist-import linkage columns.

Revision ID: 009_card_set_checklist
Revises: 008_card_images_subset
Create Date: 2026-07-29
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "009_card_set_checklist"
down_revision: Union[str, Sequence[str], None] = "008_card_images_subset"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {col["name"] for col in inspector.get_columns("card_sets")}

    with op.batch_alter_table("card_sets") as batch_op:
        if "catalog_set_id" not in columns:
            batch_op.add_column(
                sa.Column("catalog_set_id", sa.String(length=36), nullable=True)
            )
        if "checklist_card_count" not in columns:
            batch_op.add_column(
                sa.Column("checklist_card_count", sa.Integer(), nullable=True)
            )
        if "checklist_imported_at" not in columns:
            batch_op.add_column(
                sa.Column(
                    "checklist_imported_at",
                    sa.DateTime(timezone=True),
                    nullable=True,
                )
            )
        if "checklist_last_refreshed_at" not in columns:
            batch_op.add_column(
                sa.Column(
                    "checklist_last_refreshed_at",
                    sa.DateTime(timezone=True),
                    nullable=True,
                )
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {col["name"] for col in inspector.get_columns("card_sets")}

    with op.batch_alter_table("card_sets") as batch_op:
        if "checklist_last_refreshed_at" in columns:
            batch_op.drop_column("checklist_last_refreshed_at")
        if "checklist_imported_at" in columns:
            batch_op.drop_column("checklist_imported_at")
        if "checklist_card_count" in columns:
            batch_op.drop_column("checklist_card_count")
        if "catalog_set_id" in columns:
            batch_op.drop_column("catalog_set_id")
