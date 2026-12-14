"""Quotation arithmetic with Decimal. The Excel formulas follow exactly these rules.

Rules (the same as the formulas in the Excel file):
- amount of a line = quantity x unit price, rounded to 2 decimals
- one discount % applies to the whole bill (items only, not additional charges).
  It is shared across the lines so that GST is charged on the discounted value,
  even when lines have different GST rates: each line's share is amount x discount %,
  rounded to 2 decimals, and the discount shown is the sum of the shares
- taxable value of a line = amount - its share of the discount
- intra-state: CGST and SGST are each (taxable x GST % / 2), rounded to 2 decimals
- inter-state: IGST is (taxable x GST %), rounded to 2 decimals
- additional charges are taxed the same way, with their own GST %
- the grand total is rounded to a whole rupee, and the round-off is shown
Rounding is half up (half away from zero for positive amounts, like Excel's ROUND).
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

_ZERO = Decimal("0")
_CENT = Decimal("0.01")
_HUNDRED = Decimal("100")


def money(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class LineInput:
    quantity: Decimal
    unit_price: Decimal
    gst_rate: Decimal | None  # None = not set yet; treated as 0 and flagged elsewhere


@dataclass(frozen=True)
class LineResult:
    amount: Decimal
    discount: Decimal
    taxable: Decimal
    cgst: Decimal
    sgst: Decimal
    igst: Decimal
    total: Decimal


@dataclass(frozen=True)
class Totals:
    subtotal: Decimal  # items before discount
    discount_percent: Decimal
    discount_amount: Decimal
    additional_charges: Decimal
    taxable_total: Decimal
    cgst: Decimal
    sgst: Decimal
    igst: Decimal
    total_before_round_off: Decimal
    round_off: Decimal
    grand_total: Decimal


def _tax(taxable: Decimal, rate_percent: Decimal | None, intra_state: bool) -> tuple[Decimal, Decimal, Decimal]:
    rate = (rate_percent or _ZERO) / _HUNDRED
    if intra_state:
        half = money(taxable * rate / 2)
        return half, half, _ZERO
    return _ZERO, _ZERO, money(taxable * rate)


def calculate_line(line: LineInput, intra_state: bool, discount_percent: Decimal = _ZERO) -> LineResult:
    amount = money(line.quantity * line.unit_price)
    discount = money(amount * discount_percent / _HUNDRED)
    taxable = amount - discount
    cgst, sgst, igst = _tax(taxable, line.gst_rate, intra_state)
    return LineResult(amount, discount, taxable, cgst, sgst, igst, taxable + cgst + sgst + igst)


def calculate(
    lines: list[LineInput],
    intra_state: bool,
    additional_charges: Decimal = _ZERO,
    additional_charges_gst_rate: Decimal = _ZERO,
    discount_percent: Decimal = _ZERO,
) -> tuple[list[LineResult], Totals]:
    results = [calculate_line(line, intra_state, discount_percent) for line in lines]

    subtotal = sum((r.amount for r in results), _ZERO)
    discount_amount = sum((r.discount for r in results), _ZERO)
    charge_cgst, charge_sgst, charge_igst = _tax(additional_charges, additional_charges_gst_rate, intra_state)

    taxable_total = subtotal - discount_amount + additional_charges
    cgst = sum((r.cgst for r in results), _ZERO) + charge_cgst
    sgst = sum((r.sgst for r in results), _ZERO) + charge_sgst
    igst = sum((r.igst for r in results), _ZERO) + charge_igst
    before = taxable_total + cgst + sgst + igst
    grand = before.quantize(Decimal("1"), rounding=ROUND_HALF_UP)

    return results, Totals(
        subtotal=subtotal,
        discount_percent=discount_percent,
        discount_amount=discount_amount,
        additional_charges=additional_charges,
        taxable_total=taxable_total,
        cgst=cgst,
        sgst=sgst,
        igst=igst,
        total_before_round_off=before,
        round_off=grand - before,
        grand_total=grand,
    )