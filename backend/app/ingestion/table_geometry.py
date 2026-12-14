"""Read priced cells using the PDF's printed column rectangles and row rules."""

from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
import re

from app.ingestion.page_reader import Word

_GREEN = (0.276, 0.716, 0.317)
_REF = re.compile(r"\b(?:references?|refs?|(?:part|item)\s+(?:number|code))\b", re.I)
_PRICE = re.compile(r"\b(?:m\.?r\.?p\.?|list price)\b", re.I)
_CODE = re.compile(r"(?=[A-Z0-9._/+*()\-]*[0-9])[A-Z0-9][A-Z0-9._/+*()\-]{2,}", re.I)
_NO_PRICE = {"-", "–", "—", "on request", "price on request", "poa", "tbd"}
_DESC = {"description", "description of reference", "product description", "product name", "particulars"}
_POLES = re.compile(r"\b(\d+)\s*poles?\b", re.I)
_STOCK = {"\uf0fe", "✔", "✓"}


@dataclass(frozen=True)
class Rule:
    left: float
    right: float
    y: float


@dataclass(frozen=True)
class Header:
    top: float
    bottom: float
    columns: tuple[tuple[float, float], ...]


@dataclass
class TableRow:
    reference: str
    price: Decimal | None
    name: str | None
    fields: dict[str, str]
    raw: str
    top: float
    header_top: float


def read_geometry(pdf_page) -> tuple[list[Header], list[Rule]]:
    rects = defaultdict(set)
    for rect in pdf_page.rects:
        color = rect["non_stroking_color"]
        if (isinstance(color, (list, tuple)) and len(color) == 3
                and all(abs(x - y) <= 0.015 for x, y in zip(color, _GREEN))
                and rect["width"] >= 12 and 10 <= rect["height"] <= 60):
            rects[(round(rect["top"], 1), round(rect["bottom"], 1))].add((rect["x0"], rect["x1"]))
    headers = [Header(top, bottom, tuple(sorted(columns))) for (top, bottom), columns in rects.items()
               if len(columns) >= 2]
    # Grid strokes distinguish a merged cell from a blank cell. A physical
    # line is stronger evidence than a rectangle used only for row shading.
    rules = [Rule(edge["x0"], edge["x1"], edge["top"]) for edge in pdf_page.horizontal_edges
             if edge["object_type"] == "line" and edge["width"] >= 12]
    return sorted(headers, key=lambda h: h.top), rules


def _text(words):
    lines = []
    for word in sorted(words, key=lambda w: (w.top, w.x0)):
        if not lines or word.top - lines[-1][0].top > 2.5:
            lines.append([])
        lines[-1].append(word)
    return " ".join(w.text for line in lines for w in sorted(line, key=lambda w: w.x0)
                    if w.text not in _STOCK).strip()


def _track(words, column, low, high):
    x0, x1 = column
    return [w for w in words if x0 <= (w.x0 + w.x1) / 2 < x1 and low <= w.top + w.size / 2 < high]


def _dividers(rules, column, low, high):
    center = sum(column) / 2
    return sorted({round(rule.y, 1) for rule in rules if rule.left <= center <= rule.right
                   and low + 0.7 < rule.y < high})


def _cell(tracks, dividers, index, y):
    stops = dividers[index]
    position = bisect_right(stops, y)
    if 0 < position < len(stops):
        return _text([w for w in tracks[index] if stops[position - 1] <= w.top + w.size / 2 < stops[position]])
    return ""


def _parse_amount(raw):
    raw = raw.replace("₹", "").replace(",", "").strip()
    return Decimal(raw) if re.fullmatch(r"\d{1,10}(?:\.\d{1,2})?", raw) else None


def _label(key):
    low = key.casefold()
    if "module width" in low and "cutout" not in low:
        return "Modules"
    if "rated current" in low:
        return "Current (A)"
    if "sensitivity" in low and "ma" in low:
        return "Sensitivity (mA)"
    if re.fullmatch(r"poles?(?: description)?", low):
        return "Poles"
    if ("operational voltage" in low or "rated voltage" in low) and "(v)" in low:
        return "Voltage (V)"
    if low in {"colour", "color"}:
        return "Finish"
    return key


def read_table_rows(words: list[Word], headers: list[Header], rules: list[Rule]) -> list[TableRow]:
    rows = []
    for i, header in enumerate(headers):
        low = header.bottom
        high = headers[i + 1].top if i + 1 < len(headers) else float("inf")
        columns = header.columns
        if any(a[1] > b[0] + 1 for a, b in zip(columns, columns[1:])):
            continue
        labels = [_text(_track(words, col, header.top - 0.3, low + 0.3)) for col in columns]
        refs = [j for j, label in enumerate(labels) if _REF.search(label) and label.casefold() not in _DESC]
        prices = [j for j, label in enumerate(labels) if _PRICE.search(label)]
        if not refs or len(refs) != len(prices) or any(a >= b for a, b in zip(refs, prices)):
            continue
        tracks = [_track(words, col, low, high) for col in columns]
        dividers = [[low] + _dividers(rules, col, low, high) for col in columns]
        for block, (sku_col, price_col) in enumerate(zip(refs, prices)):
            starts = dividers[sku_col]
            for y0, y1 in zip(starts, starts[1:]):
                if y1 - y0 > 55:
                    break
                y = (y0 + y1) / 2
                code = _cell(tracks, dividers, sku_col, y).strip(" *")
                if not _CODE.fullmatch(code) or code.isdecimal() and len(code) < 4:
                    continue
                price_text = _cell(tracks, dividers, price_col, y)
                price = _parse_amount(price_text)
                if price is None and price_text.casefold() not in _NO_PRICE:
                    continue
                fields = {}
                name = None
                prefix = tuple(j for j in range(refs[0]) if j not in prices)
                local_prefix = range(prices[block - 1] + 1, sku_col) if block else ()
                end = refs[block + 1] if block + 1 < len(refs) else len(columns)
                between = range(sku_col + 1, price_col)
                for j in (*prefix, *local_prefix, *between, *range(price_col + 1, end)):
                    label = labels[j]
                    if not label or (block and j < refs[0] and label in labels[prices[0] + 1:sku_col]):
                        continue
                    if block + 1 < len(refs) and j > price_col and any(
                        label == labels[k] for k in range(refs[0])
                    ):
                        continue
                    if block and prices[block - 1] < j < sku_col and label.casefold() == "pack":
                        continue
                    value = _cell(tracks, dividers, j, y)
                    if value and label.casefold() in _DESC:
                        name = value
                    elif value:
                        fields[_label(label)] = value
                ref_label = labels[sku_col]
                if match := _POLES.search(ref_label):
                    fields["Poles"] = match[1]
                elif match := re.search(r"\b(?:ref(?:erence)?\.?\s+for)\s+(.+)", ref_label, re.I):
                    fields.setdefault("Variant", match[1])
                sku_words = [word for word in tracks[sku_col] if y0 <= word.top + word.size / 2 < y1]
                if any(word.text in _STOCK for word in sku_words):
                    fields["Normal stock item"] = "Yes"
                if price is None:
                    fields["Price availability"] = price_text
                raw = _text([w for track in tracks for w in track if y0 <= w.top + w.size / 2 < y1])
                rows.append(TableRow(code, price, name, fields, raw, y, header.top))
    return rows
