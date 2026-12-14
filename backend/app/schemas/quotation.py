from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.quotation import QuotationStatus, SupplyType
from app.quotations.rules import valid_gstin


def _clean(value: Any) -> Any:
    """Collapse whitespace; an empty string becomes None."""
    if isinstance(value, str):
        return " ".join(value.split()) or None
    return value


def _clean_gstin(value: Any) -> Any:
    value = _clean(value)
    if value is None:
        return None
    value = str(value).upper()
    if not valid_gstin(value):
        raise ValueError("GSTIN must be 15 characters in the standard format")
    return value


class LineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")  # so an old per-line discount is rejected, not ignored

    product_id: UUID
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)
    unit: str | None = Field(default=None, max_length=30)

    @field_validator("unit", mode="before")
    @classmethod
    def clean_unit(cls, value: Any) -> Any:
        return _clean(value)


class QuotationCreate(BaseModel):
    customer_name: str = Field(min_length=1, max_length=200)
    customer_address: str | None = Field(default=None, max_length=500)
    customer_gstin: str | None = None
    supply_type: SupplyType = SupplyType.INTRA_STATE  # used only if it cannot be derived from the two GSTINs
    lines: list[LineIn] = Field(min_length=1, max_length=200)
    discount_percent: Decimal = Field(default=Decimal("0"), ge=0, le=100, max_digits=5, decimal_places=2)  # on the whole bill

    @field_validator("customer_name", "customer_address", mode="before")
    @classmethod
    def clean_text(cls, value: Any) -> Any:
        return _clean(value)

    @field_validator("customer_gstin", mode="before")
    @classmethod
    def clean_gstin(cls, value: Any) -> Any:
        return _clean_gstin(value)


class QuotationUpdate(BaseModel):
    """Fields left out stay unchanged."""

    model_config = ConfigDict(extra="forbid")

    customer_name: str | None = Field(default=None, min_length=1, max_length=200)
    customer_address: str | None = Field(default=None, max_length=500)
    customer_gstin: str | None = None
    supply_type: SupplyType | None = None
    valid_until: date | None = None
    terms: str | None = Field(default=None, max_length=4000)
    discount_percent: Decimal | None = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)
    additional_charges: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    additional_charges_gst_rate: Decimal | None = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)

    @field_validator("customer_name", "customer_address", mode="before")
    @classmethod
    def clean_text(cls, value: Any) -> Any:
        return _clean(value)

    @field_validator("customer_gstin", mode="before")
    @classmethod
    def clean_gstin(cls, value: Any) -> Any:
        return _clean_gstin(value)


class LineUpdate(BaseModel):
    """Only these can be changed. Unit price comes from the catalog and is not editable here."""

    model_config = ConfigDict(extra="forbid")

    quantity: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=3)
    unit: str | None = Field(default=None, max_length=30)
    gst_rate: Decimal | None = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)

    @field_validator("unit", mode="before")
    @classmethod
    def clean_unit(cls, value: Any) -> Any:
        return _clean(value)


class LineOut(BaseModel):
    id: UUID
    line_no: int
    product_id: UUID | None
    reference: str
    description: str
    manufacturer: str
    source: str
    source_page: int
    unit: str | None
    quantity: Decimal
    unit_price: Decimal
    gst_rate: Decimal | None
    amount: Decimal
    discount: Decimal
    taxable: Decimal
    cgst: Decimal
    sgst: Decimal
    igst: Decimal
    total: Decimal


class TotalsOut(BaseModel):
    subtotal: Decimal
    discount_percent: Decimal
    discount_amount: Decimal
    additional_charges: Decimal
    taxable_total: Decimal
    cgst: Decimal
    sgst: Decimal
    igst: Decimal
    total_before_round_off: Decimal
    round_off: Decimal
    grand_total: Decimal


class QuotationOut(BaseModel):
    id: UUID
    number: str | None
    status: QuotationStatus
    supply_type: SupplyType
    customer_name: str
    customer_address: str | None
    customer_gstin: str | None
    valid_until: date | None
    terms: str | None
    additional_charges: Decimal
    additional_charges_gst_rate: Decimal
    confirmed_at: datetime | None
    created_at: datetime
    lines: list[LineOut]
    totals: TotalsOut
    warnings: list[str]


class QuotationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: str | None
    status: QuotationStatus
    customer_name: str
    created_at: datetime