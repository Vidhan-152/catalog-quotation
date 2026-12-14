import hashlib
import logging
from uuid import UUID, uuid4

from sqlalchemy import and_, delete, exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ConflictError, NotFoundError, ValidationFailedError
from app.db.session import get_session_factory
from app.ingestion.catalog_document import catalog_pages
from app.ingestion.livia import CATALOG_HASH
from app.ingestion.page_reader import Page
from app.ingestion.price_parser import unparsed_price_pages as find_unparsed_pages
from app.models import Catalog, CatalogPage, Product
from app.models.catalog import CatalogStatus
from app.schemas.product_review import ProductPatch
from app.storage.file_store import delete_pdf, save_pdf

logger = logging.getLogger(__name__)
_ACTIVE = select(Catalog).where(Catalog.deleted_at.is_(None))
_BATCH_SIZE = 250


def _conflict(existing: Catalog | None, message: str) -> ConflictError:
    details = {"catalog_id": str(existing.id), "catalog_name": existing.catalog_name} if existing else None
    return ConflictError(message, details=details)


def create_catalog(db: Session, file_bytes: bytes, filename: str, manufacturer_name: str,
                   catalog_name: str, version_label: str) -> Catalog:
    if len(file_bytes) > get_settings().MAX_UPLOAD_MB * 1024**2:
        raise ValidationFailedError("PDF exceeds the upload size limit")
    if not file_bytes.startswith(b"%PDF"):
        raise ValidationFailedError("Expected a PDF file")
    names = [" ".join(value.split()) for value in (manufacturer_name, catalog_name, version_label)]
    if not all(names):
        raise ValidationFailedError("Manufacturer, catalog name and version are required")
    digest = hashlib.sha256(file_bytes).digest()
    by_hash = _ACTIVE.where(Catalog.file_hash == digest)
    duplicate = db.scalar(by_hash)
    if duplicate:
        raise _conflict(duplicate, "This PDF already belongs to an active catalog")
    catalog_id = uuid4()
    path = save_pdf(catalog_id, file_bytes)
    try:
        catalog = Catalog(id=catalog_id, manufacturer_name=names[0], catalog_name=names[1],
                          version_label=names[2], original_filename=filename,
                          stored_file_path=str(path), file_size_bytes=len(file_bytes), file_hash=digest)
        db.add(catalog)
        db.commit()
    except Exception as exc:
        try:
            db.rollback()
        finally:
            delete_pdf(path)
        if isinstance(exc, IntegrityError):
            constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
            if constraint == "uq_catalogs_active_file_hash":
                raise _conflict(db.scalar(by_hash), "This PDF already belongs to an active catalog") from exc
            if constraint == "uq_catalogs_active_version":
                columns = (Catalog.manufacturer_name, Catalog.catalog_name, Catalog.version_label)
                normalized = [
                    func.lower(func.trim(column)) == func.lower(func.trim(value))
                    for column, value in zip(columns, names)
                ]
                # Older case-sensitive indexes may allow several normalized matches.
                exact = and_(*(column == value for column, value in zip(columns, names)))
                existing = db.scalar(_ACTIVE.where(*normalized).order_by(exact.desc(), Catalog.id).limit(1))
                raise _conflict(existing, "An active catalog already uses this version") from exc
        raise
    return catalog


def set_product_verified(product: Product, verified: bool) -> None:
    if verified and not (product.reference or "").strip():
        raise ValidationFailedError("A reference is required to verify a product")
    product.verified = verified


def review_product(db: Session, product_id: UUID, patch: ProductPatch) -> Product:
    query = (select(Product).join(Catalog).where(Product.id == product_id, Catalog.deleted_at.is_(None))
             .with_for_update(of=Product))
    try:
        product = db.scalar(query)
        if product is None:
            raise NotFoundError("Product not found")
        changes = patch.model_dump(exclude_unset=True)
        verified = changes.pop("verified", product.verified)
        for field, value in changes.items():
            setattr(product, field, value)
        # Validate the resulting state, including when a verified row loses its reference.
        set_product_verified(product, verified)
        if "verified" in patch.model_fields_set and verified:
            product.needs_review = False
            product.review_reason = None
        db.flush()
        db.refresh(product)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return product


def unparsed_price_pages(db: Session, catalog_id: UUID) -> list[int]:
    """Derive the warning from committed page text and products, across workers/restarts."""
    has_product = exists().where(Product.catalog_id == CatalogPage.catalog_id,
                                 Product.source_page == CatalogPage.page_number)
    empty_pages = select(CatalogPage.page_number, CatalogPage.text).where(
        CatalogPage.catalog_id == catalog_id, ~has_product
    ).order_by(CatalogPage.page_number)
    pages = [Page(number, text, []) for number, text in db.execute(empty_pages)]
    return find_unparsed_pages(pages, [])


def process_catalog(catalog_id: UUID) -> None:
    with get_session_factory()() as db:
        lookup = _ACTIVE.where(Catalog.id == catalog_id).with_for_update()
        try:
            catalog = db.scalar(lookup)
            if catalog is None:
                return
            catalog.status = CatalogStatus.PROCESSING
            catalog.error_message = None
            db.commit()

            # Serialize replacements and keep the previous complete extraction on failure.
            catalog = db.scalar(lookup)
            if catalog is None:
                return
            with db.begin_nested():
                pages = catalog_pages(catalog.stored_file_path, supported_edition=catalog.file_hash == CATALOG_HASH)
                db.execute(delete(Product).where(Product.catalog_id == catalog_id))
                db.execute(delete(CatalogPage).where(CatalogPage.catalog_id == catalog_id))
                pending = 0
                page_count = 0
                for page, rows in pages:
                    page_count += 1
                    db.add(CatalogPage(catalog_id=catalog_id, page_number=page.page_number, text=page.text))
                    for row in rows:
                        product = Product(catalog_id=catalog_id, **vars(row))
                        if not (product.reference or "").strip():
                            product.needs_review = True
                            product.review_reason = product.review_reason or "Missing reference"
                        db.add(product)
                        pending += 1
                        if pending == _BATCH_SIZE:
                            db.flush()
                            pending = 0
                db.flush()
                warnings = unparsed_price_pages(db, catalog_id)
                catalog.page_count = page_count
                catalog.status = CatalogStatus.VALIDATING
                catalog.error_message = None
            db.commit()
            logger.info("Catalog %s processed; unparsed price pages %s", catalog_id, warnings)
        except Exception:
            logger.exception("Processing failed for catalog %s", catalog_id)
            db.rollback()
            with db.begin():
                catalog = db.scalar(lookup)
                if catalog is not None and catalog.status == CatalogStatus.PROCESSING:
                    catalog.status = CatalogStatus.FAILED
                    catalog.error_message = "PDF processing failed. See the application log."
