"""Add checklist_groups / checklist_variants; migrate parallel_definitions.

Revision ID: 014_checklist_variants
Revises: 013_parallel_definitions
Create Date: 2026-07-30
"""

from __future__ import annotations

import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "014_checklist_variants"
down_revision: Union[str, Sequence[str], None] = "013_parallel_definitions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "checklist_groups" not in tables:
        op.create_table(
            "checklist_groups",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("card_set_id", sa.String(length=36), nullable=False),
            sa.Column("catalog_set_id", sa.String(length=36), nullable=True),
            sa.Column("name", sa.String(length=255), nullable=False),
            sa.Column(
                "category",
                sa.String(length=32),
                nullable=False,
                server_default="other",
            ),
            sa.Column("expected_card_count", sa.Integer(), nullable=True),
            sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
            sa.Column(
                "has_standard",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            ),
            sa.Column("source", sa.String(length=64), nullable=True),
            sa.Column("source_sheet", sa.String(length=255), nullable=True),
            sa.Column("source_heading", sa.String(length=255), nullable=True),
            sa.Column("match_method", sa.String(length=64), nullable=True),
            sa.Column("match_confidence", sa.String(length=32), nullable=True),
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
                ["card_set_id"], ["card_sets.id"], ondelete="CASCADE"
            ),
            sa.ForeignKeyConstraint(
                ["catalog_set_id"], ["catalog_sets.id"], ondelete="SET NULL"
            ),
            sa.UniqueConstraint(
                "card_set_id",
                "name",
                name="uq_checklist_group_set_name",
            ),
        )
        op.create_index(
            "ix_checklist_groups_card_set_id",
            "checklist_groups",
            ["card_set_id"],
        )
        op.create_index(
            "ix_checklist_groups_catalog_set_id",
            "checklist_groups",
            ["catalog_set_id"],
        )

    if "checklist_variants" not in tables:
        op.create_table(
            "checklist_variants",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("card_set_id", sa.String(length=36), nullable=False),
            sa.Column("checklist_group_id", sa.String(length=36), nullable=False),
            sa.Column("name", sa.String(length=255), nullable=False),
            sa.Column(
                "variant_type",
                sa.String(length=32),
                nullable=False,
                server_default="parallel",
            ),
            sa.Column("serial_limit", sa.Integer(), nullable=True),
            sa.Column(
                "one_of_one",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
            sa.Column(
                "is_standard",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
            sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("source_heading", sa.String(length=255), nullable=True),
            sa.Column("raw_line", sa.Text(), nullable=True),
            sa.Column("odds_text", sa.Text(), nullable=True),
            sa.Column("source", sa.String(length=64), nullable=True),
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
                ["card_set_id"], ["card_sets.id"], ondelete="CASCADE"
            ),
            sa.ForeignKeyConstraint(
                ["checklist_group_id"],
                ["checklist_groups.id"],
                ondelete="CASCADE",
            ),
            sa.UniqueConstraint(
                "checklist_group_id",
                "name",
                name="uq_checklist_variant_group_name",
            ),
        )
        op.create_index(
            "ix_checklist_variants_card_set_id",
            "checklist_variants",
            ["card_set_id"],
        )
        op.create_index(
            "ix_checklist_variants_checklist_group_id",
            "checklist_variants",
            ["checklist_group_id"],
        )

    # Refresh inspector after possible table creates
    inspector = sa.inspect(bind)
    catalog_cols = {c["name"] for c in inspector.get_columns("catalog_cards")}
    if "checklist_group_id" not in catalog_cols:
        with op.batch_alter_table("catalog_cards") as batch:
            batch.add_column(
                sa.Column("checklist_group_id", sa.String(length=36), nullable=True)
            )
            batch.create_index(
                "ix_catalog_cards_checklist_group_id",
                ["checklist_group_id"],
            )
            batch.create_foreign_key(
                "fk_catalog_cards_checklist_group_id",
                "checklist_groups",
                ["checklist_group_id"],
                ["id"],
                ondelete="SET NULL",
            )
    else:
        # Column may exist from a partial prior run without the FK — ensure index.
        indexes = {ix["name"] for ix in inspector.get_indexes("catalog_cards")}
        if "ix_catalog_cards_checklist_group_id" not in indexes:
            op.create_index(
                "ix_catalog_cards_checklist_group_id",
                "catalog_cards",
                ["checklist_group_id"],
            )

    inspector = sa.inspect(bind)
    card_cols = {c["name"] for c in inspector.get_columns("cards")}
    if "checklist_variant_id" not in card_cols:
        with op.batch_alter_table("cards") as batch:
            batch.add_column(
                sa.Column("checklist_variant_id", sa.String(length=36), nullable=True)
            )
            batch.create_index(
                "ix_cards_checklist_variant_id",
                ["checklist_variant_id"],
            )
            batch.create_foreign_key(
                "fk_cards_checklist_variant_id",
                "checklist_variants",
                ["checklist_variant_id"],
                ["id"],
                ondelete="SET NULL",
            )

    _migrate_parallel_definitions(bind)
    _backfill_groups_from_catalog(bind)
    _normalize_null_standard_cards(bind)


def _migrate_parallel_definitions(bind) -> None:
    """Copy parallel_definitions onto a Base Set group when appropriate."""
    inspector = sa.inspect(bind)
    if "parallel_definitions" not in inspector.get_table_names():
        return

    defs = bind.execute(
        sa.text(
            "SELECT id, card_set_id, name, serial_limit, one_of_one, sort_order, raw_line "
            "FROM parallel_definitions ORDER BY sort_order ASC, name ASC"
        )
    ).fetchall()
    if not defs:
        return

    by_set: dict[str, list] = {}
    for row in defs:
        by_set.setdefault(row.card_set_id, []).append(row)

    for card_set_id, rows in by_set.items():
        base_name = _resolve_base_set_name(bind, card_set_id)
        if base_name is None:
            base_name = "Unresolved Parallels"
            category = "other"
            confidence = "unmatched"
            method = "unresolved_migration"
        else:
            category = "base"
            confidence = "exact"
            method = "base_set_migration"

        group_id = str(uuid.uuid4())
        existing = bind.execute(
            sa.text(
                "SELECT id FROM checklist_groups "
                "WHERE card_set_id = :cs AND name = :name"
            ),
            {"cs": card_set_id, "name": base_name},
        ).fetchone()
        if existing:
            group_id = existing.id
        else:
            catalog_set_id = bind.execute(
                sa.text("SELECT catalog_set_id FROM card_sets WHERE id = :id"),
                {"id": card_set_id},
            ).scalar()
            bind.execute(
                sa.text(
                    "INSERT INTO checklist_groups "
                    "(id, card_set_id, catalog_set_id, name, category, sort_order, "
                    "has_standard, source, match_method, match_confidence) "
                    "VALUES (:id, :cs, :cat, :name, :category, 0, 1, "
                    "'migration', :method, :confidence)"
                ),
                {
                    "id": group_id,
                    "cs": card_set_id,
                    "cat": catalog_set_id,
                    "name": base_name,
                    "category": category,
                    "method": method,
                    "confidence": confidence,
                },
            )
            std_id = str(uuid.uuid4())
            bind.execute(
                sa.text(
                    "INSERT INTO checklist_variants "
                    "(id, card_set_id, checklist_group_id, name, variant_type, "
                    "serial_limit, one_of_one, is_standard, sort_order, source) "
                    "VALUES (:id, :cs, :gid, 'Standard', 'standard', NULL, 0, 1, 0, "
                    "'migration')"
                ),
                {"id": std_id, "cs": card_set_id, "gid": group_id},
            )

        for row in rows:
            exists = bind.execute(
                sa.text(
                    "SELECT id FROM checklist_variants "
                    "WHERE checklist_group_id = :gid AND name = :name"
                ),
                {"gid": group_id, "name": row.name},
            ).fetchone()
            if exists:
                continue
            bind.execute(
                sa.text(
                    "INSERT INTO checklist_variants "
                    "(id, card_set_id, checklist_group_id, name, variant_type, "
                    "serial_limit, one_of_one, is_standard, sort_order, raw_line, source) "
                    "VALUES (:id, :cs, :gid, :name, 'parallel', :serial, :ooo, 0, "
                    ":sort, :raw, 'parallel_definitions')"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "cs": card_set_id,
                    "gid": group_id,
                    "name": row.name,
                    "serial": row.serial_limit,
                    "ooo": bool(row.one_of_one),
                    "sort": int(row.sort_order or 0) + 1,
                    "raw": row.raw_line,
                },
            )


def _resolve_base_set_name(bind, card_set_id: str):
    catalog_set_id = bind.execute(
        sa.text("SELECT catalog_set_id FROM card_sets WHERE id = :id"),
        {"id": card_set_id},
    ).scalar()
    if not catalog_set_id:
        return "Base Set"
    names = bind.execute(
        sa.text(
            "SELECT DISTINCT COALESCE(NULLIF(TRIM(subset_name), ''), "
            "NULLIF(TRIM(subset), ''), 'Base') AS label "
            "FROM catalog_cards WHERE catalog_set_id = :cs"
        ),
        {"cs": catalog_set_id},
    ).fetchall()
    labels = [r.label for r in names if r.label]
    for preferred in ("Base Set", "Base", "BASE"):
        for label in labels:
            if label.casefold() == preferred.casefold():
                return label
    if len(labels) == 1:
        return labels[0]
    return "Base Set"


def _backfill_groups_from_catalog(bind) -> None:
    sets = bind.execute(
        sa.text(
            "SELECT id, catalog_set_id FROM card_sets WHERE catalog_set_id IS NOT NULL"
        )
    ).fetchall()
    for card_set in sets:
        rows = bind.execute(
            sa.text(
                "SELECT "
                "COALESCE(NULLIF(TRIM(subset_name), ''), NULLIF(TRIM(subset), ''), 'Base') "
                "AS label, "
                "checklist_group AS category, "
                "MIN(COALESCE(source_row, 999999)) AS sort_key, "
                "COUNT(*) AS cnt "
                "FROM catalog_cards WHERE catalog_set_id = :cs "
                "GROUP BY label, checklist_group "
                "ORDER BY sort_key ASC"
            ),
            {"cs": card_set.catalog_set_id},
        ).fetchall()
        order = 0
        for row in rows:
            existing = bind.execute(
                sa.text(
                    "SELECT id FROM checklist_groups "
                    "WHERE card_set_id = :cs AND name = :name"
                ),
                {"cs": card_set.id, "name": row.label},
            ).fetchone()
            if existing:
                group_id = existing.id
            else:
                group_id = str(uuid.uuid4())
                category = row.category or "other"
                bind.execute(
                    sa.text(
                        "INSERT INTO checklist_groups "
                        "(id, card_set_id, catalog_set_id, name, category, "
                        "expected_card_count, sort_order, has_standard, source) "
                        "VALUES (:id, :cs, :cat, :name, :category, :cnt, :ord, 1, 'xlsx')"
                    ),
                    {
                        "id": group_id,
                        "cs": card_set.id,
                        "cat": card_set.catalog_set_id,
                        "name": row.label,
                        "category": category,
                        "cnt": row.cnt,
                        "ord": order,
                    },
                )
                order += 1
            bind.execute(
                sa.text(
                    "UPDATE catalog_cards SET checklist_group_id = :gid "
                    "WHERE catalog_set_id = :cs AND checklist_group_id IS NULL AND "
                    "COALESCE(NULLIF(TRIM(subset_name), ''), NULLIF(TRIM(subset), ''), 'Base') "
                    "= :name"
                ),
                {
                    "gid": group_id,
                    "cs": card_set.catalog_set_id,
                    "name": row.label,
                },
            )
            std_name = bind.execute(
                sa.text(
                    "SELECT id FROM checklist_variants "
                    "WHERE checklist_group_id = :gid AND name = 'Standard'"
                ),
                {"gid": group_id},
            ).fetchone()
            if not std_name:
                bind.execute(
                    sa.text(
                        "INSERT INTO checklist_variants "
                        "(id, card_set_id, checklist_group_id, name, variant_type, "
                        "serial_limit, one_of_one, is_standard, sort_order, source) "
                        "VALUES (:id, :cs, :gid, 'Standard', 'standard', NULL, 0, 1, 0, "
                        "'xlsx')"
                    ),
                    {
                        "id": str(uuid.uuid4()),
                        "cs": card_set.id,
                        "gid": group_id,
                    },
                )


def _normalize_null_standard_cards(bind) -> None:
    rows = bind.execute(
        sa.text(
            """
            SELECT c.id AS card_id, cc.checklist_group_id AS group_id
            FROM cards c
            JOIN card_checklist_links l ON l.card_id = c.id
            JOIN catalog_cards cc ON cc.id = l.catalog_card_id
            WHERE c.checklist_variant_id IS NULL
              AND (c.parallel IS NULL OR TRIM(c.parallel) = '')
              AND cc.checklist_group_id IS NOT NULL
            """
        )
    ).fetchall()
    for row in rows:
        std = bind.execute(
            sa.text(
                "SELECT id FROM checklist_variants "
                "WHERE checklist_group_id = :gid AND (is_standard = 1 OR name = 'Standard') "
                "LIMIT 1"
            ),
            {"gid": row.group_id},
        ).fetchone()
        if std:
            bind.execute(
                sa.text(
                    "UPDATE cards SET checklist_variant_id = :vid WHERE id = :cid"
                ),
                {"vid": std.id, "cid": row.card_id},
            )

    named = bind.execute(
        sa.text(
            """
            SELECT c.id AS card_id, c.parallel AS parallel, cc.checklist_group_id AS group_id
            FROM cards c
            JOIN card_checklist_links l ON l.card_id = c.id
            JOIN catalog_cards cc ON cc.id = l.catalog_card_id
            WHERE c.checklist_variant_id IS NULL
              AND c.parallel IS NOT NULL AND TRIM(c.parallel) != ''
              AND cc.checklist_group_id IS NOT NULL
            """
        )
    ).fetchall()
    for row in named:
        vid = bind.execute(
            sa.text(
                "SELECT id FROM checklist_variants "
                "WHERE checklist_group_id = :gid AND lower(name) = lower(:name) "
                "LIMIT 1"
            ),
            {"gid": row.group_id, "name": row.parallel.strip()},
        ).scalar()
        if vid:
            bind.execute(
                sa.text(
                    "UPDATE cards SET checklist_variant_id = :vid WHERE id = :cid"
                ),
                {"vid": vid, "cid": row.card_id},
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "cards" in tables:
        card_cols = {c["name"] for c in inspector.get_columns("cards")}
        if "checklist_variant_id" in card_cols:
            with op.batch_alter_table("cards") as batch:
                batch.drop_constraint(
                    "fk_cards_checklist_variant_id", type_="foreignkey"
                )
                batch.drop_index("ix_cards_checklist_variant_id")
                batch.drop_column("checklist_variant_id")

    if "catalog_cards" in tables:
        catalog_cols = {c["name"] for c in inspector.get_columns("catalog_cards")}
        if "checklist_group_id" in catalog_cols:
            with op.batch_alter_table("catalog_cards") as batch:
                try:
                    batch.drop_constraint(
                        "fk_catalog_cards_checklist_group_id",
                        type_="foreignkey",
                    )
                except Exception:
                    pass
                try:
                    batch.drop_index("ix_catalog_cards_checklist_group_id")
                except Exception:
                    pass
                batch.drop_column("checklist_group_id")

    if "checklist_variants" in tables:
        op.drop_index(
            "ix_checklist_variants_checklist_group_id",
            table_name="checklist_variants",
        )
        op.drop_index(
            "ix_checklist_variants_card_set_id",
            table_name="checklist_variants",
        )
        op.drop_table("checklist_variants")

    if "checklist_groups" in tables:
        op.drop_index(
            "ix_checklist_groups_catalog_set_id",
            table_name="checklist_groups",
        )
        op.drop_index(
            "ix_checklist_groups_card_set_id",
            table_name="checklist_groups",
        )
        op.drop_table("checklist_groups")
