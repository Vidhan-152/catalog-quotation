from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.catalog import CatalogStatus


class CatalogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    manufacturer_name: str
    catalog_name: str
    version_label: str
    original_filename: str
    status: CatalogStatus
    page_count: int | None
    error_message: str | None


class CatalogDetail(CatalogOut):
    product_count: int
    needs_review_count: int
    verified_count: int
    unparsed_price_pages: list[int]


class VerifyCleanOut(BaseModel):
    verified: int
