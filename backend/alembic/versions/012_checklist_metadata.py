"""Expand catalog card checklist metadata for local inference.

Revision ID: 012_checklist_metadata
Revises: 011_checklist_file_import
Create Date: 2026-07-30
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "012_checklist_metadata"
down_revision: Union[str, Sequence[str], None] = "011_checklist_file_import"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


NEW_COLUMNS = (
    ("insert_name", sa.Column("insert_name", sa.String(length=255), nullable=True)),
    ("variation_name", sa.Column("variation_name", sa.String(length=255), nullable=True)),
    ("card_type", sa.Column("card_type", sa.String(length=64), nullable=True)),
    (
        "is_numbered",
        sa.Column("is_numbered", sa.Boolean(), nullable=False, server_default=sa.false()),
    ),
    (
        "serial_number_limit",
        sa.Column("serial_number_limit", sa.Integer(), nullable=True),
    ),
    ("print_run_text", sa.Column("print_run_text", sa.String(length=64), nullable=True)),
    ("source_sheet", sa.Column("source_sheet", sa.String(length=255), nullable=True)),
    ("source_section", sa.Column("source_section", sa.String(length=255), nullable=True)),
    ("source_row", sa.Column("source_row", sa.Integer(), nullable=True)),
    ("raw_source_values", sa.Column("raw_source_values", sa.Text(), nullable=True)),
    ("metadata_evidence", sa.Column("metadata_evidence", sa.Text(), nullable=True)),
    (
        "metadata_confidence",
        sa.Column("metadata_confidence", sa.String(length=32), nullable=True),
    ),
    (
        "metadata_manual_overrides",
        sa.Column("metadata_manual_overrides", sa.Text(), nullable=True),
    ),
)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("catalog_cards")}
    with op.batch_alter_table("catalog_cards") as batch_op:
        for name, column in NEW_COLUMNS:
            if name not in cols:
                batch_op.add_column(column)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("catalog_cards")}
    with op.batch_alter_table("catalog_cards") as batch_op:
        for name, _column in reversed(NEW_COLUMNS):
            if name in cols:
                batch_op.drop_column(name)
