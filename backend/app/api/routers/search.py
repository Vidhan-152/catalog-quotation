from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.rag.indexer import index_catalog
from app.rag.search import search_pages, search_products
from app.schemas.search import IndexResult, PageHit, ProductHit

router = APIRouter(tags=["search"])


@router.post("/catalogs/{catalog_id}/index", response_model=IndexResult)
def index(catalog_id: UUID, db: Session = Depends(get_db)):
    """Rebuild the vectors for a catalog. Run it again after verifying more products."""
    products, passages = index_catalog(db, catalog_id)
    return IndexResult(products=products, passages=passages)


@router.get("/search/products", response_model=list[ProductHit])
def find_products(
    q: str = Query(..., min_length=2, max_length=300),
    top_k: int | None = Query(None, ge=1, le=20),
    catalog_id: UUID | None = None,
    manufacturer: str | None = None,
    min_score: float | None = Query(None, ge=0, le=1),
    db: Session = Depends(get_db),
):
    return search_products(
        db, q, top_k=top_k, catalog_id=catalog_id,
        manufacturer=manufacturer, min_score=min_score,
    )


@router.get("/search/pages", response_model=list[PageHit])
def find_pages(
    q: str = Query(..., min_length=2, max_length=300),
    top_k: int | None = Query(None, ge=1, le=20),
    catalog_id: UUID | None = None,
    min_score: float | None = Query(None, ge=0, le=1),
):
    return search_pages(q, top_k=top_k, catalog_id=catalog_id, min_score=min_score)