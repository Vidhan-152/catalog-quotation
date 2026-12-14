"""Apply the corrected catalog workbook to an existing Schneider catalog."""

import argparse
from dataclasses import asdict
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_session_factory
from app.ingestion.catalog_document import catalog_pages
from app.ingestion.catalog_workbook import load_catalog_master
from app.ingestion.livia import CATALOG_HASH
from app.models import Catalog, CatalogPage, Product
from app.models.catalog import CatalogStatus

_SUPERSEDED = "This reference is superseded by the corrected catalog workbook."


def repair_catalog_details(db: Session, catalog_id: UUID) -> dict[str, int]:
    catalog = db.scalar(select(Catalog).where(
        Catalog.id == catalog_id, Catalog.deleted_at.is_(None),
    ).with_for_update())
    if catalog is None or catalog.file_hash != CATALOG_HASH:
        raise ValueError("Select the active catalog from the supplied Schneider PDF edition")
    if catalog.status not in {CatalogStatus.VALIDATING, CatalogStatus.INDEXED}:
        raise ValueError("Wait for the catalog import to finish")
    data = Path(catalog.stored_file_path).read_bytes()
    if sha256(data).digest() != CATALOG_HASH:
        raise ValueError("The stored PDF differs from the supported edition")

    products = list(db.scalars(select(Product).where(Product.catalog_id == catalog_id)
                               .order_by(Product.id).with_for_update()))
    by_ref = {}
    by_code = {}
    former_codes = load_catalog_master().former_codes
    for product in products:
        if product.reference:
            key = (product.source_page, product.reference.strip("*").casefold())
            by_ref.setdefault(key, []).append(product)
            by_code.setdefault(key[1], []).append(product)
    pages = {page.page_number: page for page in db.scalars(
        select(CatalogPage).where(CatalogPage.catalog_id == catalog_id)
    )}
    totals = dict(updated=0, created=0, held_for_review=0, pages_updated=0)
    keep = set()
    seen = set()
    page_count = 0
    for page, rows in catalog_pages(BytesIO(data), supported_edition=True):
        page_count += 1
        old_page = pages.get(page.page_number)
        if old_page is None:
            db.add(CatalogPage(catalog_id=catalog_id, page_number=page.page_number, text=page.text))
            totals["pages_updated"] += 1
        elif old_page.text != page.text:
            old_page.text = page.text
            totals["pages_updated"] += 1
        for row in rows:
            if not row.reference:
                continue
            key = (row.source_page, row.reference.casefold())
            if key in seen:
                continue
            seen.add(key)
            old = by_ref.get(key) or by_code.get(key[1])
            if not old and (former := former_codes.get(key[1])):
                old = by_ref.get(former)
            old = [product for product in (old or ()) if product.id not in keep]
            if not old:
                db.add(Product(catalog_id=catalog_id, **asdict(row)))
                totals["created"] += 1
                continue
            product = min(old, key=lambda item: (item.mrp != row.mrp, not item.verified))
            keep.add(product.id)
            fields = asdict(row)
            fields["verified"] = (
                product.verified and not row.needs_review and product.mrp == row.mrp
                and product.reference.casefold() == row.reference.casefold()
            )
            if any(getattr(product, key) != value for key, value in fields.items()):
                for field, value in fields.items():
                    setattr(product, field, value)
                totals["updated"] += 1
    for product in products:
        if product.id not in keep and (
            product.verified or not product.needs_review or product.review_reason != _SUPERSEDED
        ):
            product.verified = False
            product.needs_review = True
            product.review_reason = _SUPERSEDED
            totals["held_for_review"] += 1
    if any(totals.values()) or catalog.page_count != page_count:
        catalog.page_count = page_count
        catalog.status = CatalogStatus.VALIDATING
    return totals


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog_id", type=UUID)
    parser.add_argument("--apply", action="store_true", help="Commit database updates")
    args = parser.parse_args()
    with get_session_factory()() as db:
        try:
            counts = repair_catalog_details(db, args.catalog_id)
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
