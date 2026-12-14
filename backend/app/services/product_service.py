"""Admin review of extracted products: edit, verify, bulk-approve.

Rules:
- Any edit un-verifies the product, so a verified product always matches
  what the admin approved.
- Verifying needs a reference and a positive MRP. It also clears the
  review flag.
- Products of archived catalogs cannot be read, edited or verified.
"""

from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError, ProductNotFound, ValidationFailedError
from app.models import Catalog, Product

_EDITABLE = {"reference", "family", "section", "name", "unit", "specs", "mrp", "gst_rate"}


def get_product(db: Session, product_id: UUID, *, lock: bool = False) -> Product:
    query = (
        select(Product)
        .join(Catalog, Catalog.id == Product.catalog_id)
        .where(Product.id == product_id, Catalog.deleted_at.is_(None))
    )
    product = db.scalar(query.with_for_update(of=Product) if lock else query)
    if product is None:
        raise ProductNotFound()
    return product


def update_product(db: Session, product_id: UUID, changes: dict[str, Any]) -> Product:
    if not changes:
        raise ValidationFailedError("No changes were provided")

    unknown = set(changes) - _EDITABLE
    if unknown:
        raise ValidationFailedError("These fields cannot be edited", details={"fields": sorted(unknown)})

    product = get_product(db, product_id, lock=True)

    for field, value in changes.items():
        if field == "specs":
            # Assign a new dict: SQLAlchemy does not notice in-place JSON changes.
            value = dict(value or {})
        setattr(product, field, value)

    product.verified = False
    db.commit()
    db.refresh(product)  # reloads full_name and updated_at
    return product


def verify_product(db: Session, product_id: UUID) -> Product:
    product = get_product(db, product_id, lock=True)

    missing = []
    if not (product.reference or "").strip():
        missing.append("reference")
    if product.mrp is None or product.mrp <= 0:
        missing.append("mrp")
    if missing:
        raise ValidationFailedError(
            "Cannot verify product: " + " and ".join(missing) + " required",
            details={"missing": missing},
        )

    product.verified = True
    product.needs_review = False
    product.review_reason = None
    db.commit()
    db.refresh(product)
    return product


def verify_clean_products(db: Session, catalog_id: UUID) -> int:
    """Verify every unflagged product that has a reference and a positive MRP.

    Returns how many products were changed.
    """
    active = db.scalar(
        select(Catalog.id).where(Catalog.id == catalog_id, Catalog.deleted_at.is_(None))
    )
    if active is None:
        raise NotFoundError("Catalog not found")

    result = db.execute(
        update(Product)
        .where(
            Product.catalog_id == catalog_id,
            Product.needs_review.is_(False),
            Product.verified.is_(False),
            Product.reference.is_not(None),
            func.trim(Product.reference) != "",
            Product.mrp.is_not(None),
            Product.mrp > 0,
        )
        .values(verified=True)
    )
    db.commit()
    return result.rowcount
