"""Imported local catalog models (checklists), separate from inventory cards."""

import uuid
from datetime import date, datetime
from typing import List, Optional

from sqlalchemy import Boolean, Date, DateTime, Enum, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.card import Sport


class CatalogSet(Base):
    """A checklist/set imported into the local catalog."""

    __tablename__ = "catalog_sets"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    sport: Mapped[Sport] = mapped_column(
        Enum(Sport, name="sport_enum", values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        index=True,
    )
    season: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    manufacturer: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    product_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    release_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    source_name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    source_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    cards: Mapped[List["CatalogCard"]] = relationship(
        "CatalogCard",
        back_populates="catalog_set",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return (
            f"<CatalogSet id={self.id!r} sport={self.sport!r} "
            f"season={self.season!r} product_name={self.product_name!r}>"
        )


class CatalogCard(Base):
    """A single card row inside an imported catalog set."""

    __tablename__ = "catalog_cards"
    __table_args__ = (
        UniqueConstraint(
            "sport",
            "season",
            "manufacturer",
            "product_name",
            "card_number",
            "player_name",
            "subset",
            "parallel",
            "variation",
            name="uq_catalog_cards_identity",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    catalog_set_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("catalog_sets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Denormalized for search indexes / uniqueness (copied from parent set)
    sport: Mapped[Sport] = mapped_column(
        Enum(Sport, name="sport_enum", values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        index=True,
    )
    season: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    manufacturer: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    product_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)

    card_number: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    player_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    team: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    subset: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    parallel: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    rookie_card: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    autograph: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    memorabilia: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    variation: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_record_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    checklist_group: Mapped[Optional[str]] = mapped_column(
        String(32), nullable=True, index=True
    )
    checklist_group_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("checklist_groups.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    subset_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    parallel_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    insert_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    variation_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    card_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    is_numbered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    serial_number_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    print_run_text: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    source_sheet: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    source_section: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    source_row: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    raw_source_values: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata_evidence: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata_confidence: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    metadata_manual_overrides: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    card_number_normalized: Mapped[Optional[str]] = mapped_column(
        String(64), nullable=True, index=True
    )
    player_normalized: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    team_normalized: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    catalog_set: Mapped["CatalogSet"] = relationship(
        "CatalogSet",
        back_populates="cards",
    )

    def __repr__(self) -> str:
        return (
            f"<CatalogCard id={self.id!r} player_name={self.player_name!r} "
            f"card_number={self.card_number!r}>"
        )
