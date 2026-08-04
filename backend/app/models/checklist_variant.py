"""Group-specific checklist variants (parallels, versions, Standard)."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.checklist_group import ChecklistGroup


class ChecklistVariant(Base):
    """A variant belonging to one checklist group (Standard, Rainbow /275, …)."""

    __tablename__ = "checklist_variants"
    __table_args__ = (
        UniqueConstraint(
            "checklist_group_id",
            "name",
            name="uq_checklist_variant_group_name",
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
    checklist_group_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("checklist_groups.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    variant_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="parallel",
    )
    serial_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    one_of_one: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_standard: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_heading: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    raw_line: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    odds_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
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

    checklist_group: Mapped["ChecklistGroup"] = relationship(
        "ChecklistGroup",
        back_populates="variants",
    )
