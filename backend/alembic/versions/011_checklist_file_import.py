"""Add checklist file-import provenance fields on card_sets.

Revision ID: 011_checklist_file_import
Revises: 010_collection_progress
Create Date: 2026-07-29
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "011_checklist_file_import"
down_revision: Union[str, Sequence[str], None] = "010_collection_progress"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("card_sets")}

    with op.batch_alter_table("card_sets") as batch_op:
        if "checklist_source_type" not in cols:
            batch_op.add_column(
                sa.Column("checklist_source_type", sa.String(length=32), nullable=True)
            )
        if "checklist_source_file_name" not in cols:
            batch_op.add_column(
                sa.Column(
                    "checklist_source_file_name", sa.String(length=512), nullable=True
                )
            )
        if "checklist_source_file_format" not in cols:
            batch_op.add_column(
                sa.Column(
                    "checklist_source_file_format", sa.String(length=16), nullable=True
                )
            )
        if "checklist_source_label" not in cols:
            batch_op.add_column(
                sa.Column("checklist_source_label", sa.String(length=255), nullable=True)
            )
        if "checklist_source_sheet_names" not in cols:
            batch_op.add_column(
                sa.Column("checklist_source_sheet_names", sa.Text(), nullable=True)
            )
        if "checklist_import_mode" not in cols:
            batch_op.add_column(
                sa.Column("checklist_import_mode", sa.String(length=32), nullable=True)
            )
        if "checklist_import_checksum" not in cols:
            batch_op.add_column(
                sa.Column(
                    "checklist_import_checksum", sa.String(length=128), nullable=True
                )
            )
        if "checklist_import_mapping_json" not in cols:
            batch_op.add_column(
                sa.Column("checklist_import_mapping_json", sa.Text(), nullable=True)
            )
        if "checklist_import_warnings_json" not in cols:
            batch_op.add_column(
                sa.Column("checklist_import_warnings_json", sa.Text(), nullable=True)
            )
        if "checklist_skipped_row_count" not in cols:
            batch_op.add_column(
                sa.Column("checklist_skipped_row_count", sa.Integer(), nullable=True)
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("card_sets")}
    with op.batch_alter_table("card_sets") as batch_op:
        for col in (
            "checklist_skipped_row_count",
            "checklist_import_warnings_json",
            "checklist_import_mapping_json",
            "checklist_import_checksum",
            "checklist_import_mode",
            "checklist_source_sheet_names",
            "checklist_source_label",
            "checklist_source_file_format",
            "checklist_source_file_name",
            "checklist_source_type",
        ):
            if col in cols:
                batch_op.drop_column(col)
