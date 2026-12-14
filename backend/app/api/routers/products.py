from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.product import ProductOut, ProductUpdate
from app.services.product_service import get_product, update_product, verify_product

router = APIRouter(prefix="/products", tags=["products"])


@router.get("/{product_id}", response_model=ProductOut)
def read_product(product_id: UUID, db: Session = Depends(get_db)):
    return get_product(db, product_id)


@router.patch("/{product_id}", response_model=ProductOut)
def edit_product(product_id: UUID, changes: ProductUpdate, db: Session = Depends(get_db)):
    return update_product(db, product_id, changes.model_dump(exclude_unset=True))


@router.post("/{product_id}/verify", response_model=ProductOut)
def verify(product_id: UUID, db: Session = Depends(get_db)):
    return verify_product(db, product_id)
