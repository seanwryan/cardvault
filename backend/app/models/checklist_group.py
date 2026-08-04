"""Checklist groups belonging to a tracked CardSet / imported catalog."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.checklist_variant import ChecklistVariant


class ChecklistGroup(Base):
    """A checklist section/subset within a set (Base Set, Jam Packed, …)."""

    __tablename__ = "checklist_groups"
    __table_args__ = (
        UniqueConstraint(
            "card_set_id",
            "name",
            name="uq_checklist_group_set_name",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    card_set_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("card_sets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    catalog_set_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("catalog_sets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="other")
    expected_card_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    has_standard: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    source: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    source_sheet: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    source_heading: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    match_method: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    match_confidence: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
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

    variants: Mapped[List["ChecklistVariant"]] = relationship(
        "ChecklistVariant",
        back_populates="checklist_group",
        cascade="all, delete-orphan",
        order_by="ChecklistVariant.sort_order",
    )
