"""Collection SQLAlchemy model — user-created folder hierarchy."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.card import Card
    from app.models.card_set import CardSet


class Collection(Base):
    """A user-created organizational folder for cards.

    Collections are independent of sport. A folder may hold baseball and
    basketball cards, and may nest under another collection.
    """

    __tablename__ = "collections"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    parent_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("collections.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    card_set_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("card_sets.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    collection_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="manual",
        index=True,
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

    parent: Mapped[Optional["Collection"]] = relationship(
        "Collection",
        remote_side=[id],
        back_populates="children",
    )
    children: Mapped[List["Collection"]] = relationship(
        "Collection",
        back_populates="parent",
        cascade="save-update, merge",
    )
    cards: Mapped[List["Card"]] = relationship(
        "Card",
        back_populates="collection",
    )
    card_set: Mapped[Optional["CardSet"]] = relationship(
        "CardSet",
        back_populates="collections",
    )

    @validates("parent_id")
    def validate_parent_id(self, _key: str, value: Optional[str]) -> Optional[str]:
        """Prevent a collection from being its own parent."""
        if value is not None and self.id is not None and value == self.id:
            raise ValueError("A collection cannot be its own parent")
        return value

    def __repr__(self) -> str:
        return f"<Collection id={self.id!r} name={self.name!r} parent_id={self.parent_id!r}>"
