"""Reusable parallel definitions for a tracked CardSet."""

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ParallelDefinition(Base):
    """A manufacturer parallel type associated with a CardSet.

    Inventory cards still store parallel as free text; these rows power the
    Add Card dropdown and serial-limit UX for checklist-backed collecting.
    """

    __tablename__ = "parallel_definitions"
    __table_args__ = (
        UniqueConstraint(
            "card_set_id",
            "name",
            name="uq_parallel_definition_set_name",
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
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    serial_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    one_of_one: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    raw_line: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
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
