from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.models import Catalog, Product
from app.schemas.catalog import CatalogDetail, CatalogOut, VerifyCleanOut
from app.schemas.product import ProductOut
from app.services.catalog_service import create_catalog, process_catalog, unparsed_price_pages
from app.services.product_service import verify_clean_products

router = APIRouter(prefix="/catalogs", tags=["catalogs"])


def _active_catalog(db: Session, catalog_id: UUID) -> Catalog:
    catalog = db.scalar(
        select(Catalog).where(Catalog.id == catalog_id, Catalog.deleted_at.is_(None))
    )
    if catalog is None:
        raise NotFoundError("Catalog not found")
    return catalog


@router.post("", status_code=202, response_model=CatalogOut)
def upload_catalog(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    manufacturer_name: str = Form(...),
    catalog_name: str = Form(...),
    version_label: str = Form(...),
    db: Session = Depends(get_db),
):
    data = file.file.read(get_settings().MAX_UPLOAD_MB * 1024**2 + 1)
    catalog = create_catalog(
        db, data, file.filename or "catalog.pdf",
        manufacturer_name, catalog_name, version_label,
    )
    background_tasks.add_task(process_catalog, catalog.id)
    return CatalogOut.model_validate(catalog)


@router.get("", response_model=list[CatalogOut])
def list_catalogs(db: Session = Depends(get_db)):
    return db.scalars(
        select(Catalog)
        .where(Catalog.deleted_at.is_(None))
        .order_by(Catalog.created_at.desc(), Catalog.id)
    ).all()


@router.get("/{catalog_id}", response_model=CatalogDetail)
def get_catalog(catalog_id: UUID, db: Session = Depends(get_db)):
    catalog = _active_catalog(db, catalog_id)
    total, flagged, verified = db.execute(
        select(
            func.count(),
            func.count().filter(Product.needs_review),
            func.count().filter(Product.verified),
        )
        .select_from(Product)
        .where(Product.catalog_id == catalog_id)
    ).one()
    return CatalogDetail(
        **CatalogOut.model_validate(catalog).model_dump(),
        product_count=total,
        needs_review_count=flagged,
        verified_count=verified,
        unparsed_price_pages=unparsed_price_pages(db, catalog_id),
    )


@router.get("/{catalog_id}/products", response_model=list[ProductOut])
def list_products(
    catalog_id: UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    needs_review: bool | None = None,
    verified: bool | None = None,
    db: Session = Depends(get_db),
):
    _active_catalog(db, catalog_id)
    query = select(Product).where(Product.catalog_id == catalog_id)
    if needs_review is not None:
        query = query.where(Product.needs_review == needs_review)
    if verified is not None:
        query = query.where(Product.verified == verified)
    return db.scalars(
        query.order_by(Product.source_page, Product.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()


@router.post("/{catalog_id}/products/verify-clean", response_model=VerifyCleanOut)
def approve_clean_products(catalog_id: UUID, db: Session = Depends(get_db)):
    return VerifyCleanOut(verified=verify_clean_products(db, catalog_id))
