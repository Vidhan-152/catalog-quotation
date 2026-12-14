from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.schemas.order import ParsedOrderItem
from app.schemas.product import ProductOut


class Candidate(BaseModel):
    product: ProductOut
    manufacturer: str
    score: float
    match_type: Literal["exact", "semantic"]
    reasons: list[str]      # why this product was offered
    mismatches: list[str]   # requirements it does not meet


class ItemMatch(BaseModel):
    item: ParsedOrderItem
    status: Literal["exact", "single", "choose", "partial", "none"]
    selected_product_id: UUID | None  # set only for "exact" and "single"
    candidates: list[Candidate]


class MatchedOrder(BaseModel):
    items: list[ItemMatch]
    questions: list[str]
    warnings: list[str]