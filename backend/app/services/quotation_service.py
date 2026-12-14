"""Create, edit, confirm and export quotations.

Prices, GST and names are copied from the verified product into each line,
so later catalog changes never change a quotation. Amounts are calculated
with Decimal (quotations/calculator.py) and by formulas in the Excel file.
"""

from datetime import date, datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ConflictError, NotFoundError, ValidationFailedError
from app.models import Catalog, Product
from app.models.quotation import Quotation, QuotationLine, QuotationStatus, SupplyType
from app.quotations.calculator import LineInput, calculate
from app.quotations.excel import ExcelLine, ExcelQuotation, build_workbook
from app.quotations.rules import derive_intra_state, describe_product
from app.schemas.quotation import (
    LineIn,
    LineOut,
    QuotationCreate,
    QuotationOut,
    TotalsOut,
)

_QUOTATION_FIELDS = {
    "customer_name", "customer_address", "customer_gstin", "supply_type",
    "valid_until", "terms", "discount_percent", "additional_charges", "additional_charges_gst_rate",
}
_LINE_FIELDS = {"quantity", "unit", "gst_rate"}


# ---------------------------------------------------------------- loading

def _get(db: Session, quotation_id: UUID, *, lock: bool = False) -> Quotation:
    statement = select(Quotation).where(Quotation.id == quotation_id)
    if lock:
        statement = statement.with_for_update()
    quotation = db.scalar(statement)
    if quotation is None:
        raise NotFoundError("Quotation not found")
    return quotation


def _lines(db: Session, quotation_id: UUID) -> list[QuotationLine]:
    return list(db.scalars(
        select(QuotationLine)
        .where(QuotationLine.quotation_id == quotation_id)
        .order_by(QuotationLine.line_no)
    ))


def _editable(db: Session, quotation_id: UUID) -> Quotation:
    quotation = _get(db, quotation_id, lock=True)
    if quotation.status != QuotationStatus.DRAFT:
        raise ConflictError("A confirmed quotation cannot be changed")
    return quotation


def _is_intra(quotation: Quotation) -> bool:
    return quotation.supply_type == SupplyType.INTRA_STATE


# ---------------------------------------------------------------- output

def _to_out(db: Session, quotation: Quotation) -> QuotationOut:
    settings = get_settings()
    lines = _lines(db, quotation.id)
    results, totals = calculate(
        [LineInput(l.quantity, l.unit_price, l.gst_rate) for l in lines],
        _is_intra(quotation),
        quotation.additional_charges,
        quotation.additional_charges_gst_rate,
        quotation.discount_percent,
    )

    warnings = []
    missing_gst = [str(l.line_no) for l in lines if l.gst_rate is None]
    if missing_gst:
        warnings.append("GST rate is missing on line(s): " + ", ".join(missing_gst))
    if not settings.COMPANY_NAME or not settings.COMPANY_GSTIN:
        warnings.append("Company name and GSTIN are not set in the settings")

    return QuotationOut(
        id=quotation.id,
        number=quotation.number,
        status=quotation.status,
        supply_type=quotation.supply_type,
        customer_name=quotation.customer_name,
        customer_address=quotation.customer_address,
        customer_gstin=quotation.customer_gstin,
        valid_until=quotation.valid_until,
        terms=quotation.terms,
        discount_percent=quotation.discount_percent,
        additional_charges=quotation.additional_charges,
        additional_charges_gst_rate=quotation.additional_charges_gst_rate,
        confirmed_at=quotation.confirmed_at,
        created_at=quotation.created_at,
        lines=[
            LineOut(
                id=l.id, line_no=l.line_no, product_id=l.product_id, reference=l.reference,
                description=l.description, manufacturer=l.manufacturer, source=l.source,
                source_page=l.source_page, unit=l.unit, quantity=l.quantity,
                unit_price=l.unit_price, gst_rate=l.gst_rate,
                amount=r.amount, discount=r.discount, taxable=r.taxable, cgst=r.cgst, sgst=r.sgst, igst=r.igst, total=r.total,
            )
            for l, r in zip(lines, results)
        ],
        totals=TotalsOut(**vars(totals)),
        warnings=warnings,
    )


def get_quotation(db: Session, quotation_id: UUID) -> QuotationOut:
    return _to_out(db, _get(db, quotation_id))


def list_quotations(db: Session) -> list[Quotation]:
    return list(db.scalars(select(Quotation).order_by(Quotation.created_at.desc(), Quotation.id)))


# ---------------------------------------------------------------- creating lines

def _load_products(db: Session, product_ids: set[UUID]) -> dict[UUID, tuple[Product, Catalog]]:
    rows = db.execute(
        select(Product, Catalog)
        .join(Catalog, Catalog.id == Product.catalog_id)
        .where(
            Product.id.in_(product_ids),
            Product.verified.is_(True),
            Catalog.deleted_at.is_(None),
        )
    ).all()
    return {product.id: (product, catalog) for product, catalog in rows}


def _make_line(quotation_id: UUID, line_no: int, line: LineIn, product: Product, catalog: Catalog) -> QuotationLine:
    if product.mrp is None or product.mrp <= 0:
        raise ValidationFailedError("A product without a price cannot be quoted", details={"product_id": str(product.id)})

    # The catalog has no GST column, so the rate is the product's own, else the admin's default (may be None).
    gst_rate = product.gst_rate if product.gst_rate is not None else get_settings().DEFAULT_GST_RATE

    return QuotationLine(
        quotation_id=quotation_id,
        line_no=line_no,
        product_id=product.id,
        reference=product.reference or "",
        description=describe_product(product.full_name, product.reference, product.specs),
        manufacturer=catalog.manufacturer_name,
        source=f"{catalog.catalog_name} {catalog.version_label}",
        source_page=product.source_page,
        unit=line.unit or product.unit,
        quantity=line.quantity,
        unit_price=product.mrp,
        gst_rate=gst_rate,
    )


def _products_for(db: Session, lines: list[LineIn]) -> dict[UUID, tuple[Product, Catalog]]:
    wanted = {line.product_id for line in lines}
    found = _load_products(db, wanted)
    missing = sorted(str(pid) for pid in wanted - set(found))
    if missing:
        raise ValidationFailedError(
            "Some products cannot be quoted: they are not verified, or their catalog is archived",
            details={"product_ids": missing},
        )
    return found


# ---------------------------------------------------------------- quotation actions

def create_quotation(db: Session, body: QuotationCreate) -> QuotationOut:
    settings = get_settings()
    products = _products_for(db, body.lines)

    # The state codes in the two GSTINs decide the tax type when both are known.
    derived = derive_intra_state(settings.COMPANY_GSTIN, body.customer_gstin)
    if derived is None:
        supply_type = body.supply_type
    else:
        supply_type = SupplyType.INTRA_STATE if derived else SupplyType.INTER_STATE

    quotation = Quotation(
        supply_type=supply_type,
        discount_percent=body.discount_percent,
        customer_name=body.customer_name,
        customer_address=body.customer_address,
        customer_gstin=body.customer_gstin,
        valid_until=date.today() + timedelta(days=settings.QUOTATION_VALID_DAYS),
        terms=settings.QUOTATION_TERMS or None,
    )
    db.add(quotation)
    db.flush()
    db.refresh(quotation)  # loads sequence_no
    quotation.number = f"Q-{quotation.sequence_no:05d}"

    for number, line in enumerate(body.lines, start=1):
        product, catalog = products[line.product_id]
        db.add(_make_line(quotation.id, number, line, product, catalog))

    db.commit()
    return _to_out(db, quotation)


def update_quotation(db: Session, quotation_id: UUID, changes: dict[str, Any]) -> QuotationOut:
    unknown = set(changes) - _QUOTATION_FIELDS
    if unknown or not changes:
        raise ValidationFailedError("Nothing valid to change", details={"fields": sorted(unknown)})

    quotation = _editable(db, quotation_id)
    for field, value in changes.items():
        if field in {"discount_percent", "additional_charges", "additional_charges_gst_rate", "supply_type", "customer_name"} and value is None:
            continue  # these cannot be cleared
        setattr(quotation, field, value)

    # A new customer GSTIN may decide the tax type, unless the caller chose one.
    if "customer_gstin" in changes and "supply_type" not in changes:
        derived = derive_intra_state(get_settings().COMPANY_GSTIN, quotation.customer_gstin)
        if derived is not None:
            quotation.supply_type = SupplyType.INTRA_STATE if derived else SupplyType.INTER_STATE

    db.commit()
    return _to_out(db, quotation)


def add_line(db: Session, quotation_id: UUID, line: LineIn) -> QuotationOut:
    quotation = _editable(db, quotation_id)
    product, catalog = _products_for(db, [line])[line.product_id]
    last = db.scalar(select(func.max(QuotationLine.line_no)).where(QuotationLine.quotation_id == quotation_id)) or 0
    db.add(_make_line(quotation_id, last + 1, line, product, catalog))
    db.commit()
    return _to_out(db, quotation)


def _find_line(db: Session, quotation_id: UUID, line_id: UUID) -> QuotationLine:
    line = db.scalar(
        select(QuotationLine).where(QuotationLine.id == line_id, QuotationLine.quotation_id == quotation_id)
    )
    if line is None:
        raise NotFoundError("Quotation line not found")
    return line


def update_line(db: Session, quotation_id: UUID, line_id: UUID, changes: dict[str, Any]) -> QuotationOut:
    unknown = set(changes) - _LINE_FIELDS
    if unknown or not changes:
        raise ValidationFailedError("Nothing valid to change", details={"fields": sorted(unknown)})

    quotation = _editable(db, quotation_id)
    line = _find_line(db, quotation_id, line_id)
    for field, value in changes.items():
        if field in {"quantity"} and value is None:
            continue  # these cannot be cleared
        setattr(line, field, value)
    db.commit()
    return _to_out(db, quotation)


def delete_line(db: Session, quotation_id: UUID, line_id: UUID) -> QuotationOut:
    quotation = _editable(db, quotation_id)
    line = _find_line(db, quotation_id, line_id)
    if len(_lines(db, quotation_id)) == 1:
        raise ValidationFailedError("A quotation needs at least one line")
    db.delete(line)
    db.flush()
    for number, remaining in enumerate(_lines(db, quotation_id), start=1):
        remaining.line_no = number  # the unique constraint is deferred, so any order works
    db.commit()
    return _to_out(db, quotation)


def confirm_quotation(db: Session, quotation_id: UUID) -> QuotationOut:
    settings = get_settings()
    quotation = _editable(db, quotation_id)
    lines = _lines(db, quotation_id)

    if not lines:
        raise ValidationFailedError("A quotation needs at least one line")
    if not settings.COMPANY_NAME or not settings.COMPANY_GSTIN:
        raise ValidationFailedError("Set the company name and GSTIN in the settings before confirming")
    missing = [line.line_no for line in lines if line.gst_rate is None]
    if missing:
        raise ValidationFailedError(
            "Every line needs a GST rate before confirming", details={"lines_missing_gst": missing}
        )

    quotation.status = QuotationStatus.CONFIRMED
    quotation.confirmed_at = datetime.now(timezone.utc)
    db.commit()
    return _to_out(db, quotation)


# ---------------------------------------------------------------- Excel export

def export_excel(db: Session, quotation_id: UUID) -> tuple[str, bytes]:
    """Returns (file name, workbook bytes). Drafts can be exported too; they are marked DRAFT."""
    settings = get_settings()
    quotation = _get(db, quotation_id)

    data = ExcelQuotation(
        number=quotation.number or "",
        is_draft=quotation.status != QuotationStatus.CONFIRMED,
        quote_date=quotation.created_at.date(),
        valid_until=quotation.valid_until,
        intra_state=_is_intra(quotation),
        customer_name=quotation.customer_name,
        customer_address=quotation.customer_address,
        customer_gstin=quotation.customer_gstin,
        company_name=settings.COMPANY_NAME,
        company_address=settings.COMPANY_ADDRESS,
        company_gstin=settings.COMPANY_GSTIN,
        discount_percent=quotation.discount_percent,
        additional_charges=quotation.additional_charges,
        additional_charges_gst_rate=quotation.additional_charges_gst_rate,
        terms=quotation.terms,
        lines=[
            ExcelLine(
                reference=l.reference,
                description=l.description,
                quantity=l.quantity,
                unit=l.unit,
                unit_price=l.unit_price,
                gst_rate=l.gst_rate,
                source=f"{l.source}, p.{l.source_page}",
            )
            for l in _lines(db, quotation_id)
        ],
    )
    return f"{quotation.number or 'quotation'}.xlsx", build_workbook(data)