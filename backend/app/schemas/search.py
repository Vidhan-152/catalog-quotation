from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.schemas.product import ProductOut


class ProductHit(BaseModel):
    product: ProductOut
    score: float
    match_type: Literal["exact", "semantic"]


class PageHit(BaseModel):
    catalog_id: UUID
    page_number: int
    score: float
    text: str


class IndexResult(BaseModel):
    products: int
    passages: int