"""Build the quotation as an Excel workbook with live formulas.

The "Quotation" sheet is compact so it fits a laptop screen; where each price
came from is on a second sheet. Everything the customer or the admin may want to
change (quantity, price, the discount on the whole bill, GST %, supply type, additional charges) is an input cell, and every
amount is a formula, so edits recalculate. The formulas follow calculator.py.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

INTRA = "Intra-state"
INTER = "Inter-state"
_FONT = "Arial"


@dataclass
class ExcelLine:
    reference: str
    description: str
    quantity: Decimal
    unit: str | None
    unit_price: Decimal
    gst_rate: Decimal | None
    source: str


@dataclass
class ExcelQuotation:
    number: str
    is_draft: bool
    quote_date: date
    valid_until: date | None
    intra_state: bool
    customer_name: str
    customer_address: str | None
    customer_gstin: str | None
    company_name: str
    company_address: str
    company_gstin: str
    additional_charges: Decimal
    additional_charges_gst_rate: Decimal
    terms: str | None
    discount_percent: Decimal = Decimal("0")
    lines: list[ExcelLine] = field(default_factory=list)


# Column letters of the item table: A to H
_COLUMNS = ["S.No", "Reference", "Description", "Qty", "Unit", "Rate", "Amount", "GST %"]
_WIDTHS = [6, 17, 50, 8, 7, 12, 15, 8]

_HEADER_ROW = 11
_MONEY = '#,##0.00;-#,##0.00;"-"'
_PERCENT = "0.00%"
_QTY = "#,##0.###"

_thin = Side(style="thin", color="BBBBBB")
_BORDER = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)
_INPUT_FILL = PatternFill("solid", fgColor="FFF9C4")
_ALERT_FILL = PatternFill("solid", fgColor="FFCDD2")
_HEAD_FILL = PatternFill("solid", fgColor="1F3864")


def _font(**kw) -> Font:
    return Font(name=_FONT, size=kw.pop("size", 10), **kw)


def _input(cell, value, number_format=None, align=None):
    """An editable cell: blue text on a light yellow fill."""
    cell.value = value
    cell.font = _font(color="0000FF")
    cell.fill = _INPUT_FILL
    cell.border = _BORDER
    if number_format:
        cell.number_format = number_format
    if align:
        cell.alignment = Alignment(horizontal=align)


def _formula(cell, formula, number_format=None, bold=False):
    cell.value = formula
    cell.font = _font(bold=bold)
    cell.border = _BORDER
    if number_format:
        cell.number_format = number_format


def _text(cell, value, **font):
    """Plain text. A value starting with "=" is stored as text, never as a formula."""
    cell.value = value
    if isinstance(value, str) and value.startswith("="):
        cell.data_type = "s"
    cell.font = _font(**font)
    cell.alignment = Alignment(wrap_text=True, vertical="top")


def _height(text: str, width: float, line_height: float = 13.0) -> float:
    """Row height for wrapped text (Excel does not size it for files made this way)."""
    per_line = max(int(width * 1.05), 1)
    lines = sum(max(-(-len(part) // per_line), 1) for part in text.split("\n"))
    return min(lines * line_height + 4, 409)


def build_workbook(q: ExcelQuotation) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Quotation"
    ws.sheet_view.showGridLines = False

    for index, width in enumerate(_WIDTHS, start=1):
        ws.column_dimensions[chr(64 + index)].width = width

    def block(row, first_col, last_col, value, **font):
        ws.merge_cells(start_row=row, start_column=first_col, end_row=row, end_column=last_col)
        cell = ws.cell(row, first_col)
        _text(cell, value, **font)
        return cell

    # ---- seller block and title -----------------------------------------
    block(1, 1, 8, q.company_name or "SET COMPANY NAME IN SETTINGS",
          bold=True, size=14, color="000000" if q.company_name else "FF0000")
    address = q.company_address or "Set the company address in settings"
    block(2, 1, 8, address)
    ws.row_dimensions[2].height = _height(address, sum(_WIDTHS))
    block(3, 1, 8, f"GSTIN: {q.company_gstin}" if q.company_gstin else "GSTIN: not set (add it in settings)",
          color="000000" if q.company_gstin else "FF0000")

    title = block(4, 1, 8, "QUOTATION (DRAFT)" if q.is_draft else "QUOTATION", bold=True, size=14, color="FFFFFF")
    title.fill = _HEAD_FILL
    title.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[4].height = 24

    # ---- customer (left) and quotation details (right) --------------------
    for row, label, value in (
        (6, "Customer", q.customer_name),
        (7, "Address", q.customer_address),
        (8, "GSTIN", q.customer_gstin),
    ):
        block(row, 1, 2, label, bold=True)
        _text(ws.cell(row, 3), value)
        ws.row_dimensions[row].height = _height(value or "", _WIDTHS[2])

    for row, label, value, fmt in (
        (6, "Quotation no.", q.number, None),
        (7, "Date", q.quote_date, "dd-mmm-yyyy"),
        (8, "Valid until", q.valid_until, "dd-mmm-yyyy"),
    ):
        block(row, 4, 6, label, bold=True).alignment = Alignment(horizontal="right", vertical="top")
        cell = block(row, 7, 8, value)
        cell.alignment = Alignment(horizontal="left", vertical="top")
        if fmt:
            cell.number_format = fmt

    block(9, 1, 2, "Supply type", bold=True)
    _input(ws.cell(9, 3), INTRA if q.intra_state else INTER, align="left")
    supply = "$C$9"
    validation = DataValidation(type="list", formula1=f'"{INTRA},{INTER}"', allow_blank=False)
    ws.add_data_validation(validation)
    validation.add("C9")

    # ---- item table -----------------------------------------------------
    first = _HEADER_ROW + 1
    last = _HEADER_ROW + max(len(q.lines), 1)
    amounts, rates = f"G{first}:G{last}", f"H{first}:H{last}"

    for index, heading in enumerate(_COLUMNS, start=1):
        cell = ws.cell(_HEADER_ROW, index, heading)
        cell.font = _font(bold=True, color="FFFFFF")
        cell.fill = _HEAD_FILL
        cell.border = _BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[_HEADER_ROW].height = 20

    for offset, line in enumerate(q.lines):
        r = first + offset
        for col, value in ((1, offset + 1), (2, line.reference), (3, line.description), (5, line.unit or "")):
            _text(ws.cell(r, col), value)
            ws.cell(r, col).border = _BORDER
        _input(ws.cell(r, 4), float(line.quantity), _QTY)
        _input(ws.cell(r, 6), float(line.unit_price), _MONEY)
        _formula(ws.cell(r, 7), f"=ROUND(D{r}*F{r},2)", _MONEY)
        _input(ws.cell(r, 8), None if line.gst_rate is None else float(line.gst_rate / 100), _PERCENT)
        if line.gst_rate is None:
            ws.cell(r, 8).fill = _ALERT_FILL
        for col in (1, 4, 6, 7, 8):
            ws.cell(r, col).alignment = Alignment(vertical="top")
        ws.row_dimensions[r].height = max(_height(line.description, _WIDTHS[2]), _height(line.reference, _WIDTHS[1]))

    # ---- summary ----------------------------------------------------------
    keys = ["subtotal", "discount", "charges", "charges_gst", "taxable",
            "cgst", "sgst", "igst", "round", "grand"]
    rows = {key: last + 1 + i for i, key in enumerate(keys)}
    labels = {
        "subtotal": "Subtotal", "discount": "Less: discount on bill (enter %)",
        "charges": "Additional charges, e.g. freight", "charges_gst": "GST % on additional charges",
        "taxable": "Taxable value", "cgst": "CGST", "sgst": "SGST", "igst": "IGST",
        "round": "Round off", "grand": "GRAND TOTAL (Rs.)",
    }
    for key, row in rows.items():
        # The discount row keeps column F free for its percentage input.
        label = block(row, 3, 5 if key == "discount" else 6, labels[key], bold=key in ("taxable", "grand"))
        label.alignment = Alignment(horizontal="right")

    def value_cell(key):
        return ws.cell(rows[key], 7)

    def ref(key):
        return f"$G${rows[key]}"

    pct = f"$F${rows['discount']}"
    _input(ws.cell(rows["discount"], 6), float(q.discount_percent / 100), _PERCENT)

    # Each line's share of the discount, rounded like calculator.py, so GST is on the discounted value.
    share = f"ROUND({amounts}*{pct},2)"
    net = f"({amounts}-{share})"
    charges, charges_gst = ref("charges"), ref("charges_gst")

    _formula(value_cell("subtotal"), f"=ROUND(SUM({amounts}),2)", _MONEY)
    _formula(value_cell("discount"), f"=-SUMPRODUCT({share})", _MONEY)
    _input(value_cell("charges"), float(q.additional_charges), _MONEY)
    _input(value_cell("charges_gst"), float(q.additional_charges_gst_rate / 100), _PERCENT)
    _formula(value_cell("taxable"), f"=ROUND({ref('subtotal')}+{ref('discount')}+{charges},2)", _MONEY, bold=True)

    half = (f'=IF({supply}="{INTRA}",ROUND(SUMPRODUCT(ROUND({net}*{rates}/2,2))'
            f'+ROUND({charges}*{charges_gst}/2,2),2),0)')
    _formula(value_cell("cgst"), half, _MONEY)
    _formula(value_cell("sgst"), half, _MONEY)
    _formula(value_cell("igst"),
             f'=IF({supply}="{INTER}",ROUND(SUMPRODUCT(ROUND({net}*{rates},2))'
             f'+ROUND({charges}*{charges_gst},2),2),0)', _MONEY)

    before = f"({ref('taxable')}+{ref('cgst')}+{ref('sgst')}+{ref('igst')})"
    _formula(value_cell("round"), f"=ROUND(ROUND({before},0)-ROUND({before},2),2)", _MONEY)
    _formula(value_cell("grand"), f"=ROUND({before}+{ref('round')},2)", _MONEY, bold=True)
    value_cell("grand").font = _font(bold=True, size=12)
    value_cell("grand").fill = PatternFill("solid", fgColor="E8EAF6")

    check = block(rows["grand"] + 1, 1, 8, None, bold=True, color="C00000")
    problem = '"CHECK: company details are not set"' if not (q.company_name and q.company_gstin) else '""'
    check.value = f'=IF(COUNTBLANK({rates})>0,"CHECK: GST % is missing on some lines",{problem})'

    # ---- terms and legend -------------------------------------------------
    n = rows["grand"] + 3
    block(n, 1, 8, "Terms and conditions", bold=True)
    terms = q.terms or "Add your terms here (set QUOTATION_TERMS in settings)."
    block(n + 1, 1, 8, terms)
    ws.row_dimensions[n + 1].height = _height(terms, sum(_WIDTHS))
    block(n + 3, 1, 8, "Yellow cells can be edited; all totals update automatically.",
          size=9, color="666666")

    # ---- second sheet: where each price came from ---------------------------
    src = wb.create_sheet("Price sources")
    src.sheet_view.showGridLines = False
    for letter, width in (("A", 6), ("B", 18), ("C", 70)):
        src.column_dimensions[letter].width = width
    for col, heading in enumerate(("S.No", "Reference", "Source (catalog and page)"), start=1):
        cell = src.cell(1, col, heading)
        cell.font = _font(bold=True, color="FFFFFF")
        cell.fill = _HEAD_FILL
        cell.border = _BORDER
    for number, line in enumerate(q.lines, start=1):
        for col, value in enumerate((number, line.reference, line.source), start=1):
            _text(src.cell(number + 1, col), value)
            src.cell(number + 1, col).border = _BORDER
        src.row_dimensions[number + 1].height = _height(line.source, 70)
    src.freeze_panes = "A2"

    # ---- print settings (no frozen panes on the quotation, so it scrolls freely) ----
    ws.print_title_rows = f"{_HEADER_ROW}:{_HEADER_ROW}"
    for sheet in (ws, src):
        sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
        sheet.page_setup.orientation = "landscape"
        sheet.page_setup.fitToWidth = 1
        sheet.page_setup.fitToHeight = 0
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
    wb.calculation.fullCalcOnLoad = True

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
