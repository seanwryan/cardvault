"""Card SQLAlchemy model."""

import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from datetime import date

from sqlalchemy import Boolean, Date, DateTime, Enum, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.collection import Collection


class Sport(str, enum.Enum):
    """Supported sports for cards.

    Designed to be extended — add new members as additional sports
    are supported without changing the column type.
    """

    BASEBALL = "baseball"
    BASKETBALL = "basketball"


ALLOWED_CONDITIONS = frozenset(
    {
        "mint",
        "near_mint",
        "excellent",
        "very_good",
        "good",
        "fair",
        "poor",
        "unknown",
    }
)


class Card(Base):
    """A sports trading card in the inventory.

    ``sport`` describes the kind of card (baseball/basketball).
    ``collection_id`` optionally places the card in a user-created folder.
    These concepts are independent.
    """

    __tablename__ = "cards"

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
    player_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    manufacturer: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    set_name: Mapped[str] = mapped_column(String(255), nullable=False)
    card_number: Mapped[str] = mapped_column(String(64), nullable=False)
    team: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    parallel: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    checklist_variant_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("checklist_variants.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    subset: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    rookie_card: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    autograph: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    memorabilia: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    serial_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    serial_total: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    condition: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    grading_company: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    grade: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    purchase_price: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(12, 2),
        nullable=True,
    )
    purchase_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    estimated_value: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(12, 2),
        nullable=True,
    )
    storage_location: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    favorite: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    for_trade: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    for_sale: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    wishlist: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    image_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    local_image_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    local_image_thumb_path: Mapped[Optional[str]] = mapped_column(
        String(512), nullable=True
    )
    collection_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("collections.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    catalog_provider: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    catalog_card_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    valuation_source: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    valuation_updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    valuation_confidence: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    valuation_is_manual: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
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

    collection: Mapped[Optional["Collection"]] = relationship(
        "Collection",
        back_populates="cards",
    )

    def __repr__(self) -> str:
        return (
            f"<Card id={self.id!r} sport={self.sport!r} "
            f"player_name={self.player_name!r} year={self.year}>"
        )
