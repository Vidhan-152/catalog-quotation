from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Enum as SQLEnum,
    ForeignKey,
    Identity,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


# Adding a value later needs a hand-written migration (autogenerate does not track check constraints).
class QuotationStatus(str, Enum):
    DRAFT = "draft"
    CONFIRMED = "confirmed"


class SupplyType(str, Enum):
    INTRA_STATE = "intra_state"  # CGST + SGST
    INTER_STATE = "inter_state"  # IGST


def _enum(enum_class: type[Enum], name: str) -> SQLEnum:
    return SQLEnum(
        enum_class,
        values_callable=lambda members: [m.value for m in members],
        native_enum=False,
        create_constraint=True,
        length=32,
        name=name,
        validate_strings=True,
    )


class Quotation(IdMixin, TimestampMixin, Base):
    __tablename__ = "quotations"
    __table_args__ = (
        CheckConstraint("additional_charges >= 0", name="charges_non_negative"),
        CheckConstraint(
            "additional_charges_gst_rate >= 0 AND additional_charges_gst_rate <= 100",
            name="charges_gst_range",
        ),
        CheckConstraint("discount_percent >= 0 AND discount_percent <= 100", name="discount_range"),
        CheckConstraint("trim(customer_name) <> ''", name="customer_name_nonempty"),
    )

    # Numbers come from this counter; a deleted draft leaves a gap, which is fine for quotations.
    sequence_no: Mapped[int] = mapped_column(Integer, Identity(), unique=True)
    number: Mapped[str | None] = mapped_column(String(32), unique=True)  # "Q-00012", set right after insert
    status: Mapped[QuotationStatus] = mapped_column(
        _enum(QuotationStatus, "status"),
        default=QuotationStatus.DRAFT,
        server_default=QuotationStatus.DRAFT.value,
        index=True,
    )
    supply_type: Mapped[SupplyType] = mapped_column(_enum(SupplyType, "supply_type"))
    customer_name: Mapped[str] = mapped_column(Text)
    customer_address: Mapped[str | None] = mapped_column(Text)
    customer_gstin: Mapped[str | None] = mapped_column(String(15))
    valid_until: Mapped[date | None] = mapped_column(Date)
    terms: Mapped[str | None] = mapped_column(Text)
    additional_charges: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0"), server_default="0"
    )
    additional_charges_gst_rate: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("0"), server_default="0"
    )
    # One discount for the whole bill, applied to the items (not to additional charges).
    discount_percent: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=Decimal("0"), server_default="0"
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class QuotationLine(IdMixin, TimestampMixin, Base):
    """One line of a quotation. Price, GST and names are copied from the product
    when the line is made, so later catalog changes never alter a quotation."""

    __tablename__ = "quotation_lines"
    __table_args__ = (
        # Deferred, so lines can be renumbered inside one transaction.
        UniqueConstraint("quotation_id", "line_no", deferrable=True, initially="DEFERRED"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_price >= 0", name="unit_price_non_negative"),
        CheckConstraint("gst_rate IS NULL OR (gst_rate >= 0 AND gst_rate <= 100)", name="gst_range"),
    )

    quotation_id: Mapped[UUID] = mapped_column(
        ForeignKey("quotations.id", ondelete="CASCADE"), index=True
    )
    line_no: Mapped[int] = mapped_column(Integer)
    product_id: Mapped[UUID | None] = mapped_column(ForeignKey("products.id", ondelete="SET NULL"))
    reference: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    manufacturer: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)  # "<catalog name> <version>"
    source_page: Mapped[int] = mapped_column(Integer)
    unit: Mapped[str | None] = mapped_column(Text)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    gst_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))