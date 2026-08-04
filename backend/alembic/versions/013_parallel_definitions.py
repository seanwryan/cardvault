"""Add parallel_definitions table for set-scoped parallel import.

Revision ID: 013_parallel_definitions
Revises: 012_checklist_metadata
Create Date: 2026-07-30
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "013_parallel_definitions"
down_revision: Union[str, Sequence[str], None] = "012_checklist_metadata"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "parallel_definitions" in tables:
        return
    op.create_table(
        "parallel_definitions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("card_set_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("serial_limit", sa.Integer(), nullable=True),
        sa.Column(
            "one_of_one",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("raw_line", sa.Text(), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["card_set_id"],
            ["card_sets.id"],
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint(
            "card_set_id",
            "name",
            name="uq_parallel_definition_set_name",
        ),
    )
    op.create_index(
        "ix_parallel_definitions_card_set_id",
        "parallel_definitions",
        ["card_set_id"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "parallel_definitions" not in tables:
        return
    op.drop_index(
        "ix_parallel_definitions_card_set_id",
        table_name="parallel_definitions",
    )
    op.drop_table("parallel_definitions")
