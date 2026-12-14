from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.llm.order_parser import parse_order
from app.matching.matcher import match_order
from app.schemas.matching import MatchedOrder
from app.schemas.order import ParsedOrder, ParseOrderIn

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("/parse", response_model=ParsedOrder)
def parse(body: ParseOrderIn):
    """Understand an order written in plain language. Does not match products or price anything."""
    return parse_order(body.text)


@router.post("/match", response_model=MatchedOrder)
def match(body: ParseOrderIn, db: Session = Depends(get_db)):
    """Parse an order, then find verified products for each item. Nothing is chosen for the user
    unless a product code or every stated requirement matches exactly one product."""
    return match_order(db, parse_order(body.text), use_defaults=True)