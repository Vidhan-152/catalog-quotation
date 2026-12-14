"""Build the documents that go into ChromaDB and (re)index one catalog.

Only verified products are indexed. Page passages are always indexed,
because they hold notes and features, not prices.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.models import Catalog, CatalogPage, Product
from app.models.catalog import CatalogStatus
from app.rag import vector_store

_READY = {CatalogStatus.VALIDATING, CatalogStatus.INDEXED}
_CHUNK_CHARS = 800
_MIN_CHUNK_CHARS = 20


def product_text(manufacturer: str, product: Product) -> str:
    """The text that gets embedded. Names and specs only, never prices."""
    parts = [f"{manufacturer} {product.full_name}".strip()]
    if product.specs:
        parts.append("; ".join(f"{key}: {value}" for key, value in product.specs.items()))
    parts.append(f"Code: {product.reference}")
    return ". ".join(parts)


def chunk_text(text: str, size: int = _CHUNK_CHARS) -> list[str]:
    """Split page text into passages of about `size` characters, on line breaks."""
    chunks, current = [], ""
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        while len(line) > size:  # a single very long line
            if current:
                chunks.append(current)
                current = ""
            chunks.append(line[:size])
            line = line[size:]
        if current and len(current) + len(line) + 1 > size:
            chunks.append(current)
            current = ""
        current = f"{current}\n{line}".strip()
    if current:
        chunks.append(current)
    return [c for c in chunks if len(c) >= _MIN_CHUNK_CHARS]


def index_catalog(db: Session, catalog_id: UUID) -> tuple[int, int]:
    """Rebuild a catalog's vectors from the database. Returns (products, passages)."""
    catalog = db.scalar(
        select(Catalog).where(Catalog.id == catalog_id, Catalog.deleted_at.is_(None))
    )
    if catalog is None:
        raise NotFoundError("Catalog not found")
    if catalog.status not in _READY:
        raise ConflictError("The catalog is not ready for indexing", details={"status": catalog.status.value})

    manufacturer = catalog.manufacturer_name
    manufacturer_key = " ".join(manufacturer.split()).lower()
    catalog_key = str(catalog_id)

    products = [
        {
            "id": str(product.id),
            "text": product_text(manufacturer, product),
            "metadata": {
                "product_id": str(product.id),
                "catalog_id": catalog_key,
                "manufacturer_key": manufacturer_key,
                "reference": product.reference,
                "source_page": product.source_page,
            },
        }
        for product in db.scalars(
            select(Product).where(Product.catalog_id == catalog_id, Product.verified.is_(True))
        )
    ]

    passages = []
    for page in db.scalars(
        select(CatalogPage).where(CatalogPage.catalog_id == catalog_id).order_by(CatalogPage.page_number)
    ):
        for number, chunk in enumerate(chunk_text(page.text)):
            passages.append({
                "id": f"{catalog_key}:{page.page_number}:{number}",
                "text": chunk,
                "metadata": {
                    "catalog_id": catalog_key,
                    "manufacturer_key": manufacturer_key,
                    "page_number": page.page_number,
                },
            })

    vector_store.replace_catalog(catalog_key, products, passages)

    catalog.status = CatalogStatus.INDEXED
    db.commit()
    return len(products), len(passages)