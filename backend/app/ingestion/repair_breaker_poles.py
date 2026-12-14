"""Update pole metadata in an existing import of the supplied Schneider PDF."""

import argparse
from dataclasses import asdict
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_session_factory
from app.ingestion.livia import CATALOG_HASH
from app.ingestion.page_reader import read_pages
from app.ingestion.price_parser import parse_page
from app.models import Catalog, Product
from app.models.catalog import CatalogStatus

_PAGES = [8, 9, 10]
_EXTRACTOR_FLAGS = {"Verify column group", "Unassigned text after price: 2"}


def repair_breaker_poles(db: Session, catalog_id: UUID) -> dict[str, int]:
    """Update matching products in place. The caller controls the transaction."""
    catalog = db.scalar(select(Catalog).where(
        Catalog.id == catalog_id, Catalog.deleted_at.is_(None),
    ).with_for_update())
    if catalog is None or catalog.file_hash != CATALOG_HASH:
        raise ValueError("Select the active catalog imported from the supplied Schneider PDF")
    if catalog.status not in {CatalogStatus.VALIDATING, CatalogStatus.INDEXED}:
        raise ValueError("Wait for the catalog import to finish before repairing poles")

    data = Path(catalog.stored_file_path).read_bytes()
    if sha256(data).digest() != CATALOG_HASH:
        raise ValueError("The stored PDF does not match the supported edition")
    pages = read_pages(BytesIO(data), page_numbers=_PAGES)
    rows_by_page = {page.page_number: parse_page(page) for page in pages}
    if {page: len(rows) for page, rows in rows_by_page.items()} != {8: 120, 9: 111, 10: 30}:
        raise ValueError("Unexpected number of breaker rows in the stored PDF")
    rows = {(row.source_page, row.reference): row
            for entries in rows_by_page.values() for row in entries}
    if len(rows) != 261 or any(not row.specs.get("Poles") for row in rows.values()):
        raise ValueError("Incomplete or duplicate pole data in the stored PDF")

    products = db.scalars(select(Product).where(
        Product.catalog_id == catalog_id, Product.source_page.in_(_PAGES),
    ).with_for_update()).all()
    counts = dict(updated=0, created=0)
    for product in products:
        row = rows.get((product.source_page, product.reference))
        if row is None:
            continue
        specs = {key: value for key, value in (product.specs or {}).items()
                 if key not in {"Column group", "Module Width 18mm/ 1 Pole module"}}
        specs.update(row.specs)
        changes = {"specs": specs}
        if product.name is None or product.name == row.specs["Current (A)"]:
            changes["name"] = row.name
        if not product.section:
            changes["section"] = row.section
        old_reasons = set((product.review_reason or "").split("; "))
        if product.needs_review and old_reasons <= _EXTRACTOR_FLAGS and (
            row.mrp is not None and product.mrp == row.mrp
        ):
            changes.update(needs_review=False, review_reason=None)
        if any(getattr(product, field) != value for field, value in changes.items()):
            for field, value in changes.items():
                setattr(product, field, value)
            counts["updated"] += 1

    existing = {(product.source_page, product.reference) for product in products}
    for key in rows.keys() - existing:
        db.add(Product(catalog_id=catalog_id, **asdict(rows[key])))
        counts["created"] += 1
    if any(counts.values()):
        catalog.status = CatalogStatus.VALIDATING
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog_id", type=UUID)
    parser.add_argument("--apply", action="store_true", help="Commit database updates")
    args = parser.parse_args()
    with get_session_factory()() as db:
        try:
            counts = repair_breaker_poles(db, args.catalog_id)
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
