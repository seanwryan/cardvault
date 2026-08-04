"""Tracked card set / release registry (provider-backed or manual)."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.collection import Collection


class CardSet(Base):
    """A real-world set or release known to CardVault.

    Separate from CatalogSet (imported checklist rows). CardSet is a lightweight
    identity registry used to back organizational collections.
    """

    __tablename__ = "card_sets"
    __table_args__ = (
        UniqueConstraint(
            "provider",
            "provider_release_id",
            name="uq_card_set_provider_release",
        ),
        UniqueConstraint(
            "provider",
            "provider_set_id",
            name="uq_card_set_provider_set",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    provider: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    provider_set_id: Mapped[Optional[str]] = mapped_column(
        String(128),
        nullable=True,
        index=True,
    )
    provider_release_id: Mapped[Optional[str]] = mapped_column(
        String(128),
        nullable=True,
        index=True,
    )
    canonical_name: Mapped[str] = mapped_column(String(512), nullable=False)
    display_name: Mapped[str] = mapped_column(String(512), nullable=False)
    year: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    sport: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    league: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    manufacturer: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    brand: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    set_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    release_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    expected_card_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    image_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    source_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    source_metadata_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_synced_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    catalog_set_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    checklist_card_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    checklist_imported_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    checklist_last_refreshed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    checklist_source_type: Mapped[Optional[str]] = mapped_column(
        String(32), nullable=True
    )
    checklist_source_file_name: Mapped[Optional[str]] = mapped_column(
        String(512), nullable=True
    )
    checklist_source_file_format: Mapped[Optional[str]] = mapped_column(
        String(16), nullable=True
    )
    checklist_source_label: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True
    )
    checklist_source_sheet_names: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True
    )
    checklist_import_mode: Mapped[Optional[str]] = mapped_column(
        String(32), nullable=True
    )
    checklist_import_checksum: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True
    )
    checklist_import_mapping_json: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True
    )
    checklist_import_warnings_json: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True
    )
    checklist_skipped_row_count: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True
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

    collections: Mapped[List["Collection"]] = relationship(
        "Collection",
        back_populates="card_set",
    )

    def __repr__(self) -> str:
        return (
            f"<CardSet id={self.id!r} provider={self.provider!r} "
            f"display_name={self.display_name!r}>"
        )
