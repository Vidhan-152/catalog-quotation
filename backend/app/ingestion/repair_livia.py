"""Repair existing LIVIA rows in place for the exact supported catalog PDF."""

import argparse
from dataclasses import asdict
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import UUID

import pdfplumber
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_session_factory
from app.ingestion.livia import CATALOG_HASH, PAGES, read_livia_rows
from app.ingestion.page_reader import visible_livia_page
from app.models import Catalog, CatalogPage, Product
from app.models.catalog import CatalogStatus

_SUPERSEDED = "Superseded LIVIA extraction. Use the corrected row from the visible PDF table."


def repair_livia(db: Session, catalog_id: UUID, *, verify: bool = False) -> dict[str, int]:
    """Stage a repair in the caller's transaction, preserving existing product IDs."""
    catalog = db.scalar(select(Catalog).where(
        Catalog.id == catalog_id, Catalog.deleted_at.is_(None),
    ).with_for_update())
    if catalog is None or catalog.file_hash != CATALOG_HASH:
        raise ValueError("Select the active catalog imported from the supplied Schneider PDF")
    if catalog.status not in {CatalogStatus.VALIDATING, CatalogStatus.INDEXED}:
        raise ValueError("Wait for catalog ingestion to finish before repairing LIVIA")

    data = Path(catalog.stored_file_path).read_bytes()
    if sha256(data).digest() != CATALOG_HASH:
        raise ValueError("The stored PDF differs from the supported catalog edition")
    rows = read_livia_rows(BytesIO(data))
    old = list(db.scalars(
        select(Product).where(Product.catalog_id == catalog_id, Product.source_page.in_(PAGES))
        .order_by(Product.id).with_for_update()
    ))
    by_ref: dict[tuple[int, str], list[Product]] = {}
    for product in old:
        if product.reference:
            by_ref.setdefault((product.source_page, product.reference.casefold()), []).append(product)

    keep = set()
    counts = dict(created=0, corrected=0, superseded=0, verified=0, pages_updated=0)
    page = db.scalar(select(CatalogPage).where(
        CatalogPage.catalog_id == catalog_id, CatalogPage.page_number == 49,
    ))
    if page:
        with pdfplumber.open(BytesIO(data)) as pdf:
            visible_text = visible_livia_page(pdf.pages[48]).extract_text() or ""
        if page.text != visible_text:
            page.text = visible_text
            counts["pages_updated"] = 1
    for page, entries in rows.items():
        for row in entries:
            values = asdict(row)
            existing = by_ref.get((page, row.reference.casefold()), [])
            if existing:
                # Prefer corrected data on reruns, then the closest original row.
                product = min(existing, key=lambda product: (
                    product.family != row.family, product.mrp != row.mrp, not product.verified,
                ))
                keep.add(product.id)
                fields = {key: value for key, value in values.items()
                          if key not in {"specs", "needs_review", "review_reason"}}
                if any(getattr(product, key) != value for key, value in fields.items()) or (
                    any((product.specs or {}).get(key) != value for key, value in row.specs.items())
                ):
                    for key, value in fields.items():
                        setattr(product, key, value)
                    product.specs = row.specs
                    product.verified = False
                    product.needs_review = False
                    product.review_reason = None
                    counts["corrected"] += 1
            else:
                product = Product(catalog_id=catalog_id, **values)
                db.add(product)
                counts["created"] += 1

            if verify and not product.verified:
                product.verified = True
                product.needs_review = False
                product.review_reason = None
                counts["verified"] += 1

    for product in old:
        if product.id not in keep and (product.verified or not product.needs_review
                                       or product.review_reason != _SUPERSEDED):
            product.verified = False
            product.needs_review = True
            product.review_reason = _SUPERSEDED
            counts["superseded"] += 1
    if any(counts.values()):
        catalog.status = CatalogStatus.VALIDATING
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog_id", type=UUID)
    parser.add_argument("--apply", action="store_true", help="Commit database updates")
    parser.add_argument("--verify", action="store_true", help="Approve the corrected LIVIA rows")
    args = parser.parse_args()
    with get_session_factory()() as db:
        try:
            counts = repair_livia(db, args.catalog_id, verify=args.verify)
            if args.apply:
                db.commit()
            else:
                db.rollback()
        except (ValueError, OSError) as exc:
            parser.exit(1, f"{exc}\n")
    action = "Applied" if args.apply else "Dry run"
    print(f"{action} | " + ", ".join(f"{key}={value}" for key, value in counts.items()))


if __name__ == "__main__":
    main()
