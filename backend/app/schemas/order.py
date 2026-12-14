from pydantic import BaseModel, Field
from decimal import Decimal

class ParseOrderIn(BaseModel):
    text: str = Field(min_length=3, max_length=2000)

class ParsedOrderItem(BaseModel):
    description: str
    quantity: Decimal | None
    unit: str | None
    manufacturer: str | None
    reference: str | None
    specs: dict[str, str]
    series: str | None = None
    issues: list[str] = Field(default_factory=list)

class ParsedOrder(BaseModel):
    items: list[ParsedOrderItem]
    questions: list[str]
    warnings: list[str]