from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import Boolean, CheckConstraint, Computed, ForeignKey, Numeric, String, Text, false
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class Product(IdMixin, TimestampMixin, Base):
    __tablename__ = "products"
    __table_args__ = (CheckConstraint("mrp >= 0", name="mrp_non_negative"),)

    catalog_id: Mapped[UUID] = mapped_column(ForeignKey("catalogs.id"), index=True)
    reference: Mapped[str | None] = mapped_column(String, index=True)
    family: Mapped[str | None] = mapped_column(Text)
    section: Mapped[str | None] = mapped_column(Text)
    name: Mapped[str | None] = mapped_column(Text)
    full_name: Mapped[str] = mapped_column(
        Text,
        Computed(
            "trim(coalesce(nullif(trim(family), '') || ' ', '') || "
            "coalesce(nullif(trim(section), '') || ' ', '') || coalesce(trim(name), ''))",
            persisted=True,
        ),
    )
    specs: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    unit: Mapped[str | None] = mapped_column(Text)
    mrp: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    gst_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    source_page: Mapped[int]
    source_text: Mapped[str] = mapped_column(Text)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    review_reason: Mapped[str | None] = mapped_column(Text)
    verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
