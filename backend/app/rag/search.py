"""Hybrid product search.

1. Exact: code-like words in the query are matched against product references
   in PostgreSQL. Only an exact reference match counts as an exact match.
2. Semantic: ChromaDB finds similar descriptions. These are candidates only.
Every hit is loaded from PostgreSQL, so prices and verification status come
from the source of truth, and an out-of-date vector can never leak a product
that is no longer verified.
"""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ValidationFailedError
from app.matching.attributes import FILTERS, attributes, description_words, matches_parameter, normalized, reference_token
from app.matching.groups import CatalogGroups
from app.matching.matcher import contains_terms
from app.models import Catalog, Product
from app.rag import vector_store
from app.schemas.product import ProductOut
from app.schemas.search import PageHit, ProductHit


def _visible_products(catalog_id: UUID | None, manufacturer_key: str | None):
    """Verified products of active catalogs, optionally filtered."""
    statement = (
        select(Product)
        .join(Catalog, Catalog.id == Product.catalog_id)
        .where(Catalog.deleted_at.is_(None), Product.verified.is_(True))
    )
    if catalog_id:
        statement = statement.where(Product.catalog_id == catalog_id)
    if manufacturer_key:
        statement = statement.where(func.lower(func.trim(Catalog.manufacturer_name)) == manufacturer_key)
    return statement


def _code_tokens(query: str) -> set[str]:
    """Words that look like product codes: at least 4 characters, with a digit."""
    tokens = {word.strip(".,;:\"'").lower() for word in query.split()}
    return {t for t in tokens if len(t) >= 4 and any(c.isdigit() for c in t)}


def _manufacturer_key(manufacturer: str | None) -> str | None:
    return " ".join(manufacturer.split()).lower() if manufacturer and manufacturer.strip() else None


def _parameter_hits(db, statement, query: str, requested, limit: int) -> list[ProductHit]:
    rows = db.execute(statement.add_columns(Catalog.manufacturer_name, Catalog.catalog_name)
                      .where(Product.mrp > 0, Product.reference.is_not(None))
                      .order_by(Product.id))
    groups = CatalogGroups(rows)
    terms = description_words(query, requested.kind)
    hits = []
    for entry in groups.candidates(None, "", "", requested):
        words = entry.fields.words | set(normalized(
            f"{entry.product.family or ''} {entry.product.section or ''} {entry.manufacturer}"
        ).split())
        if not contains_terms(words, terms):
            continue
        if any(not matches_parameter(entry.fields, key, values)
               for key in FILTERS if (values := getattr(requested, key))):
            continue
        hits.append(entry.product)
    hits.sort(key=lambda product: (product.reference.casefold(), str(product.id)))
    return [ProductHit(product=ProductOut.model_validate(product), score=1.0, match_type="semantic")
            for product in hits[:limit]]


def search_products(
    db: Session,
    query: str,
    *,
    top_k: int | None = None,
    catalog_id: UUID | None = None,
    manufacturer: str | None = None,
    min_score: float | None = None,
) -> list[ProductHit]:
    """min_score overrides RETRIEVAL_SIMILARITY_THRESHOLD for this call (handy for tuning)."""
    query = " ".join(query.split())
    if not query:
        raise ValidationFailedError("Search text is required")

    settings = get_settings()
    top_k = top_k or settings.RETRIEVAL_TOP_K
    threshold = settings.RETRIEVAL_SIMILARITY_THRESHOLD if min_score is None else min_score
    manufacturer_key = _manufacturer_key(manufacturer)
    statement = _visible_products(catalog_id, manufacturer_key)
    # A lone base reference is a variant lookup. Preserve exact SKU precedence.
    if reference_token(query):
        exact = db.scalars(statement.where(func.lower(Product.reference) == query.casefold())
                           .order_by(Product.id).limit(top_k)).all()
        if exact:
            return [ProductHit(product=ProductOut.model_validate(row), score=1.0, match_type="exact")
                    for row in exact]
        variants = db.scalars(statement.where(func.lower(Product.specs["Base reference"].as_string())
                                               == query.casefold())
                              .order_by(Product.reference, Product.id).limit(top_k)).all()
        if variants:
            return [ProductHit(product=ProductOut.model_validate(row), score=1.0, match_type="semantic")
                    for row in variants]
    requested = attributes(query)
    if any(getattr(requested, key) for key in FILTERS):
        # For explicit specifications, match catalog fields before any result can be returned.
        # Similar-looking products with different ratings are excluded from this branch.
        return _parameter_hits(db, statement, query, requested, top_k)

    hits: list[ProductHit] = []
    seen: set[UUID] = set()

    tokens = _code_tokens(query)
    if tokens:
        rows = db.scalars(
            _visible_products(catalog_id, manufacturer_key)
            .where(func.lower(Product.reference).in_(tokens))
            .order_by(Product.reference)
            .limit(top_k)
        ).all()
        for row in rows:
            hits.append(ProductHit(product=ProductOut.model_validate(row), score=1.0, match_type="exact"))
            seen.add(row.id)

    if len(hits) < top_k:
        where = vector_store.build_where(str(catalog_id) if catalog_id else None, manufacturer_key)
        found = vector_store.query(vector_store.PRODUCTS, query, top_k + len(seen), where)
        found = [f for f in found if f["score"] >= threshold]

        ids = [UUID(f["metadata"]["product_id"]) for f in found]
        rows = {}
        if ids:
            rows = {
                row.id: row
                for row in db.scalars(_visible_products(catalog_id, manufacturer_key).where(Product.id.in_(ids)))
            }

        for item in found:
            product_id = UUID(item["metadata"]["product_id"])
            row = rows.get(product_id)
            if row is None or product_id in seen:
                continue
            hits.append(ProductHit(
                product=ProductOut.model_validate(row),
                score=round(item["score"], 4),
                match_type="semantic",
            ))
            seen.add(product_id)
            if len(hits) >= top_k:
                break

    return hits


def search_pages(
    query: str,
    *,
    top_k: int | None = None,
    catalog_id: UUID | None = None,
    min_score: float | None = None,
) -> list[PageHit]:
    """Find catalog passages (notes, features, conditions). Not a source of prices."""
    query = " ".join(query.split())
    if not query:
        raise ValidationFailedError("Search text is required")

    settings = get_settings()
    threshold = settings.RETRIEVAL_SIMILARITY_THRESHOLD if min_score is None else min_score
    found = vector_store.query(
        vector_store.PAGES,
        query,
        top_k or settings.RETRIEVAL_TOP_K,
        vector_store.build_where(str(catalog_id) if catalog_id else None),
    )
    return [
        PageHit(
            catalog_id=UUID(item["metadata"]["catalog_id"]),
            page_number=item["metadata"]["page_number"],
            score=round(item["score"], 4),
            text=item["text"],
        )
        for item in found
        if item["score"] >= threshold
    ]