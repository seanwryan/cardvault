"""Add card_sets registry and link collections to tracked sets.

Revision ID: 007_card_sets
Revises: 006_integration_runs
Create Date: 2026-07-29

Additive only — preserves existing collections and cards.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "007_card_sets"
down_revision: Union[str, Sequence[str], None] = "006_integration_runs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "card_sets" not in tables:
        op.create_table(
            "card_sets",
            sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
            sa.Column("provider", sa.String(length=64), nullable=False),
            sa.Column("provider_set_id", sa.String(length=128), nullable=True),
            sa.Column("provider_release_id", sa.String(length=128), nullable=True),
            sa.Column("canonical_name", sa.String(length=512), nullable=False),
            sa.Column("display_name", sa.String(length=512), nullable=False),
            sa.Column("year", sa.String(length=32), nullable=True),
            sa.Column("sport", sa.String(length=64), nullable=True),
            sa.Column("league", sa.String(length=64), nullable=True),
            sa.Column("manufacturer", sa.String(length=255), nullable=True),
            sa.Column("brand", sa.String(length=255), nullable=True),
            sa.Column("set_name", sa.String(length=255), nullable=True),
            sa.Column("release_name", sa.String(length=255), nullable=True),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("expected_card_count", sa.Integer(), nullable=True),
            sa.Column("image_url", sa.String(length=1024), nullable=True),
            sa.Column("source_url", sa.String(length=1024), nullable=True),
            sa.Column("source_metadata_json", sa.Text(), nullable=True),
            sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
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
            sa.UniqueConstraint(
                "provider",
                "provider_release_id",
                name="uq_card_set_provider_release",
            ),
            sa.UniqueConstraint(
                "provider",
                "provider_set_id",
                name="uq_card_set_provider_set",
            ),
        )
        op.create_index("ix_card_sets_provider", "card_sets", ["provider"])
        op.create_index("ix_card_sets_provider_set_id", "card_sets", ["provider_set_id"])
        op.create_index(
            "ix_card_sets_provider_release_id",
            "card_sets",
            ["provider_release_id"],
        )

    columns = {col["name"] for col in inspector.get_columns("collections")}
    with op.batch_alter_table("collections") as batch_op:
        if "card_set_id" not in columns:
            batch_op.add_column(sa.Column("card_set_id", sa.String(length=36), nullable=True))
        if "collection_type" not in columns:
            batch_op.add_column(
                sa.Column(
                    "collection_type",
                    sa.String(length=32),
                    nullable=False,
                    server_default="manual",
                )
            )

    # Refresh and add FK/indexes after columns exist.
    inspector = sa.inspect(bind)
    columns = {col["name"] for col in inspector.get_columns("collections")}
    indexes = {idx["name"] for idx in inspector.get_indexes("collections")}

    with op.batch_alter_table("collections") as batch_op:
        if "collection_type" in columns:
            batch_op.alter_column("collection_type", server_default=None)
        if "card_set_id" in columns:
            # SQLite batch mode recreates table; attach FK here.
            batch_op.create_foreign_key(
                "fk_collections_card_set_id",
                "card_sets",
                ["card_set_id"],
                ["id"],
                ondelete="SET NULL",
            )

    if "card_set_id" in columns and "ix_collections_card_set_id" not in indexes:
        op.create_index("ix_collections_card_set_id", "collections", ["card_set_id"])
    if "collection_type" in columns and "ix_collections_collection_type" not in indexes:
        op.create_index(
            "ix_collections_collection_type",
            "collections",
            ["collection_type"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "collections" in tables:
        columns = {col["name"] for col in inspector.get_columns("collections")}
        indexes = {idx["name"] for idx in inspector.get_indexes("collections")}
        if "ix_collections_collection_type" in indexes:
            op.drop_index("ix_collections_collection_type", table_name="collections")
        if "ix_collections_card_set_id" in indexes:
            op.drop_index("ix_collections_card_set_id", table_name="collections")
        with op.batch_alter_table("collections") as batch_op:
            if "card_set_id" in columns:
                batch_op.drop_constraint("fk_collections_card_set_id", type_="foreignkey")
                batch_op.drop_column("card_set_id")
            if "collection_type" in columns:
                batch_op.drop_column("collection_type")

    if "card_sets" in tables:
        op.drop_index("ix_card_sets_provider_release_id", table_name="card_sets")
        op.drop_index("ix_card_sets_provider_set_id", table_name="card_sets")
        op.drop_index("ix_card_sets_provider", table_name="card_sets")
        op.drop_table("card_sets")
