from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    catalog_id: UUID
    reference: str | None
    family: str | None
    section: str | None
    name: str | None
    full_name: str
    specs: dict[str, Any]
    unit: str | None
    mrp: Decimal | None
    gst_rate: Decimal | None
    source_page: int
    source_text: str
    needs_review: bool
    review_reason: str | None
    verified: bool
    created_at: datetime
    updated_at: datetime


class ProductUpdate(BaseModel):
    """Fields an admin may change.

    Fields that are left out stay unchanged. A field sent as null is cleared.
    source_text, source_page and catalog_id can never be edited.
    """

    model_config = ConfigDict(extra="forbid")

    reference: str | None = None
    family: str | None = None
    section: str | None = None
    name: str | None = None
    unit: str | None = None
    specs: dict[str, str] | None = None
    mrp: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    gst_rate: Decimal | None = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)

    @field_validator("reference", "family", "section", "name", "unit", mode="before")
    @classmethod
    def clean_text(cls, value: Any) -> Any:
        """Collapse whitespace; an empty string means 'clear this field'."""
        if isinstance(value, str):
            return " ".join(value.split()) or None
        return value
