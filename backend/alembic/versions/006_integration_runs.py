"""Add integration definition and run history tables.

Revision ID: 006_integration_runs
Revises: 005_personal_collection_fields
Create Date: 2026-07-29

Additive only — preserves existing cards, collections, and catalog data.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "006_integration_runs"
down_revision: Union[str, Sequence[str], None] = "005_personal_collection_fields"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "integration_definitions" not in tables:
        op.create_table(
            "integration_definitions",
            sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
            sa.Column("name", sa.String(length=255), nullable=False),
            sa.Column("integration_type", sa.String(length=64), nullable=False),
            sa.Column("direction", sa.String(length=16), nullable=False),
            sa.Column("source_system", sa.String(length=128), nullable=False),
            sa.Column("target_system", sa.String(length=128), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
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
        op.create_index(
            "ix_integration_definitions_integration_type",
            "integration_definitions",
            ["integration_type"],
        )
        op.create_index(
            "ix_integration_definitions_direction",
            "integration_definitions",
            ["direction"],
        )

    if "integration_runs" not in tables:
        op.create_table(
            "integration_runs",
            sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
            sa.Column("definition_id", sa.String(length=36), nullable=True),
            sa.Column("integration_name", sa.String(length=255), nullable=False),
            sa.Column("integration_type", sa.String(length=64), nullable=False),
            sa.Column("direction", sa.String(length=16), nullable=False),
            sa.Column("source_system", sa.String(length=128), nullable=False),
            sa.Column("target_system", sa.String(length=128), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("received_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("updated_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("skipped_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("warning_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("failed_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("error_summary", sa.Text(), nullable=True),
            sa.Column("metadata_json", sa.Text(), nullable=True),
            sa.ForeignKeyConstraint(
                ["definition_id"],
                ["integration_definitions.id"],
                ondelete="SET NULL",
            ),
        )
        op.create_index("ix_integration_runs_definition_id", "integration_runs", ["definition_id"])
        op.create_index(
            "ix_integration_runs_integration_type",
            "integration_runs",
            ["integration_type"],
        )
        op.create_index("ix_integration_runs_direction", "integration_runs", ["direction"])
        op.create_index("ix_integration_runs_status", "integration_runs", ["status"])
        op.create_index("ix_integration_runs_started_at", "integration_runs", ["started_at"])

    if "integration_run_items" not in tables:
        op.create_table(
            "integration_run_items",
            sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
            sa.Column("run_id", sa.String(length=36), nullable=False),
            sa.Column("source_identifier", sa.String(length=255), nullable=True),
            sa.Column("row_number", sa.Integer(), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("action", sa.String(length=64), nullable=True),
            sa.Column("error_code", sa.String(length=64), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("warning_message", sa.Text(), nullable=True),
            sa.Column("source_data_json", sa.Text(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("(CURRENT_TIMESTAMP)"),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(
                ["run_id"],
                ["integration_runs.id"],
                ondelete="CASCADE",
            ),
        )
        op.create_index(
            "ix_integration_run_items_run_id",
            "integration_run_items",
            ["run_id"],
        )
        op.create_index(
            "ix_integration_run_items_status",
            "integration_run_items",
            ["status"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "integration_run_items" in tables:
        op.drop_index("ix_integration_run_items_status", table_name="integration_run_items")
        op.drop_index("ix_integration_run_items_run_id", table_name="integration_run_items")
        op.drop_table("integration_run_items")

    if "integration_runs" in tables:
        op.drop_index("ix_integration_runs_started_at", table_name="integration_runs")
        op.drop_index("ix_integration_runs_status", table_name="integration_runs")
        op.drop_index("ix_integration_runs_direction", table_name="integration_runs")
        op.drop_index("ix_integration_runs_integration_type", table_name="integration_runs")
        op.drop_index("ix_integration_runs_definition_id", table_name="integration_runs")
        op.drop_table("integration_runs")

    if "integration_definitions" in tables:
        op.drop_index(
            "ix_integration_definitions_direction",
            table_name="integration_definitions",
        )
        op.drop_index(
            "ix_integration_definitions_integration_type",
            table_name="integration_definitions",
        )
        op.drop_table("integration_definitions")
