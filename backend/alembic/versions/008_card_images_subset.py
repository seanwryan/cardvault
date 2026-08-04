"""Add card subset and local image path columns.

Revision ID: 008_card_images_subset
Revises: 007_card_sets
Create Date: 2026-07-29

Additive only — preserves existing cards.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "008_card_images_subset"
down_revision: Union[str, Sequence[str], None] = "007_card_sets"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {col["name"] for col in inspector.get_columns("cards")}

    with op.batch_alter_table("cards") as batch_op:
        if "subset" not in columns:
            batch_op.add_column(sa.Column("subset", sa.String(length=255), nullable=True))
        if "local_image_path" not in columns:
            batch_op.add_column(
                sa.Column("local_image_path", sa.String(length=512), nullable=True)
            )
        if "local_image_thumb_path" not in columns:
            batch_op.add_column(
                sa.Column("local_image_thumb_path", sa.String(length=512), nullable=True)
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {col["name"] for col in inspector.get_columns("cards")}

    with op.batch_alter_table("cards") as batch_op:
        if "local_image_thumb_path" in columns:
            batch_op.drop_column("local_image_thumb_path")
        if "local_image_path" in columns:
            batch_op.drop_column("local_image_path")
        if "subset" in columns:
            batch_op.drop_column("subset")
