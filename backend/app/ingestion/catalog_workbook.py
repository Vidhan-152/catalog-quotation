"""Validated product master for the supported Schneider catalog edition."""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from functools import lru_cache
import json
from pathlib import Path
import re

from openpyxl import load_workbook

from app.core.config import BACKEND_DIR
from app.ingestion.price_parser import ProductRow

WORKBOOK_PATH = BACKEND_DIR / "catalog_data" / "schneider-product-details-corrected.xlsx"
_FIELDS = (
    "Product type", "Brand range", "Series", "Base reference", "Colour code", "Finish",
    "Price status", "Availability", "Current (A)", "Voltage (V)", "Poles",
    "Sensitivity (mA)", "RCD Type", "Curve", "Modules", "Ways", "Pins", "Gangs",
    "IP Rating", "Pack", "MOQ", "Standards", "Range notes", "Review status",
)
_REQUIRED = set(_FIELDS) | {
    "Reference", "Product name", "Family", "MRP (INR)", "Section", "PDF page",
    "Additional printed specs", "Review reason",
}
_REVIEW = {"Passed automated checks", "Corrected", "Added from PDF", "Needs review"}
_PRICE = {"Listed", "On request / not listed"}


@dataclass(frozen=True)
class CatalogMaster:
    rows: tuple[ProductRow, ...]
    former_codes: dict[str, tuple[int, str]]


def _text(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def _parse_row(cells, line_number):
    code = _text(cells["Reference"])
    if not code:
        raise ValueError(f"Workbook row {line_number} has no reference")
    page = int(cells["PDF page"])
    if page < 1 or Decimal(str(cells["PDF page"])) != page:
        raise ValueError(f"Workbook row {line_number} has an invalid page number")

    price_status = _text(cells["Price status"])
    review_status = _text(cells["Review status"])
    if price_status not in _PRICE or review_status not in _REVIEW:
        raise ValueError(f"Workbook row {line_number} has an unrecognized price or review status")
    raw_price = cells["MRP (INR)"]
    price = Decimal(str(raw_price)) if raw_price is not None else None
    if price is not None and (
        not price.is_finite() or not 0 < price < 10**10 or price != price.quantize(Decimal(".01"))
    ):
        raise ValueError(f"Workbook row {line_number} has an invalid MRP")
    if (price_status == "Listed") != (price is not None):
        raise ValueError(f"Workbook row {line_number} has inconsistent MRP and price status")

    extra = _text(cells["Additional printed specs"])
    specs = json.loads(extra) if extra else {}
    if not isinstance(specs, dict):
        raise ValueError(f"Workbook row {line_number} has invalid additional specs")
    # Keep more specific table labels separately when the workbook assigns a broader category.
    if specs.get("Product type") and _text(specs["Product type"]) != _text(cells["Product type"]):
        specs["Table product type"] = specs["Product type"]
    for key in _FIELDS:
        if value := _text(cells[key]):
            specs[key] = value
        else:
            specs.pop(key, None)

    reason = _text(cells["Review reason"])
    needs_review = review_status == "Needs review" or price is None
    if needs_review and not reason:
        reason = "Workbook has no listed MRP" if price is None else "Workbook marks this row for review"
    return ProductRow(
        reference=code, mrp=price, family=_text(cells["Family"]) or None,
        section=_text(cells["Section"]) or None, name=_text(cells["Product name"]) or None,
        specs=specs, source_page=page, source_text="", needs_review=needs_review,
        review_reason=reason or None,
    )


def _merge_reference(rows):
    first = min(row.source_page for row in rows)
    primary = max(
        (row for row in rows if row.source_page == first),
        key=lambda row: (not row.needs_review, len(row.name or ""), bool(row.section), len(row.specs)),
    )
    for row in rows:
        if row.mrp != primary.mrp:
            raise ValueError(f"Workbook lists conflicting prices for {primary.reference}")
        for key in ("Current (A)", "Voltage (V)", "Poles", "Sensitivity (mA)", "Modules", "Finish"):
            if key in row.specs and key in primary.specs and row.specs[key] != primary.specs[key]:
                raise ValueError(f"Workbook lists conflicting {key} for {primary.reference}")
        for key, value in row.specs.items():
            primary.specs.setdefault(key, value)
    if len(pages := sorted({row.source_page for row in rows})) > 1:
        primary.specs["Also listed on PDF pages"] = ", ".join(str(page) for page in pages if page != first)
    if any(row.needs_review for row in rows):
        primary.needs_review = True
        primary.review_reason = next((row.review_reason for row in rows if row.needs_review), None)
    return primary


@lru_cache(maxsize=2)
def load_catalog_master(path: Path = WORKBOOK_PATH) -> CatalogMaster:
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        data = book["Products"].values
        headers = next(data)
        if len(set(headers)) != len(headers) or not _REQUIRED.issubset(headers):
            raise ValueError("The Products sheet is missing required columns or has duplicate headings")
        by_ref = defaultdict(list)
        for number, raw in enumerate(data, start=2):
            if not any(cell is not None for cell in raw):
                continue
            try:
                row = _parse_row(dict(zip(headers, raw)), number)
            except (TypeError, InvalidOperation, ValueError) as exc:
                raise ValueError(f"Invalid Products row {number}: {exc}") from exc
            by_ref[row.reference.casefold()].append(row)
        if not by_ref:
            raise ValueError("The Products sheet contains no catalog records")
        former_codes = {}
        for action, reference, page, detail in list(book["Change log"].values)[1:]:
            if action == "Fixed" and (change := re.match(r"Reference (.+?) -> ([^;]+);", _text(detail))):
                key = _text(reference).casefold()
                if change[2].strip().casefold() == key and key in by_ref:
                    former_codes[key] = int(page), change[1].strip().casefold()
        rows = tuple(sorted((_merge_reference(group) for group in by_ref.values()),
                            key=lambda row: (row.source_page, row.reference.casefold())))
        return CatalogMaster(rows, former_codes)
    finally:
        book.close()
