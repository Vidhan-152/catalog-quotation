"""Parse text-layer price tables. Results are extraction candidates, before DB validation.

How a row is read (see _locate): a code with letters and digits directly followed by a
price, then the header's column positions, then a last-resort guess that is always
flagged. Anything unclear is returned with needs_review=True, never guessed.
Use unparsed_price_pages() to list pages that look like price tables but gave no rows.
"""

from bisect import bisect_right
from dataclasses import dataclass
from decimal import Decimal
import re
from statistics import median

from .page_reader import Page, Word


@dataclass
class ProductRow:
    reference: str | None
    mrp: Decimal | None
    family: str | None
    section: str | None
    name: str | None
    specs: dict[str, str]
    source_page: int
    source_text: str
    needs_review: bool
    review_reason: str | None


_PRICE = re.compile(
    r"(?:₹\s*|Rs\.?\s*|INR\s*)?"
    r"(\d+|\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})(?:\.(\d{1,2}))?",
    re.IGNORECASE,
)
_MISSING = {"", "-", "–", "—", "n/a", "na", "nil", "poa", "tbd"}
_DESCRIPTION = {"description", "product description", "name", "product name", "particulars"}


def _price(raw: str) -> Decimal | None:
    match = _PRICE.fullmatch(raw)
    if match is None:
        return None
    whole, fraction = match.groups()
    value = Decimal(whole.replace(",", "") + "." + (fraction or "0"))
    return value if value < Decimal("10000000000") else None


def _code(raw: str) -> str | None:
    if raw.casefold() in _MISSING or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/+*()\-]*", raw):
        return None
    return raw if any(ch.isdigit() for ch in raw) or raw.isupper() else None


def _lines(words: list[Word], tolerance: float):
    current = []
    for word in sorted(words, key=lambda w: (w.top, w.x0)):
        if current and word.top - current[0].top > tolerance:
            yield sorted(current, key=lambda w: w.x0)
            current = []
        current.append(word)
    if current:
        yield sorted(current, key=lambda w: w.x0)


_REF = re.compile(r"\b(?:references?|refs?|(?:catalog(?:ue)?|part|item|product)\s+(?:no|number|code))\b", re.I)
_MRP = re.compile(r"\b(?:m\.?r\.?p|list price)\b", re.I)
_UNIT = re.compile(r"^[\s\[\]()₹`'./-]*(?:rs|inr)?[\s\[\]()₹`'./-]*$", re.I)
_NOTE = re.compile(r"^(?:note\b|please contact\b|[•°]|https?://|\S+\.com/)|\bW\.E\.F\.|NORMAL STOCK ITEMS", re.I)


def _text(words):
    return " ".join(w.text for w in words)


@dataclass
class Column:
    label: str
    left: float
    right: float

    @property
    def center(self):
        return (self.left + self.right) / 2


def _columns(block, gap):
    # Group phrases horizontally first. This keeps a second-line unit from
    # splitting a multiword label printed above it.
    columns = []
    for line in block:
        groups = []
        for word in line:
            if not groups or word.x0 - groups[-1][-1].x1 > gap:
                groups.append([])
            groups[-1].append(word)
        for group in groups:
            label = _text(group)
            if _UNIT.fullmatch(label):
                continue
            col = Column(label, group[0].x0, group[-1].x1)
            overlaps = [c for c in columns if c.left < col.right and col.left < c.right]
            if len(overlaps) == 1 and not (_REF.search(label) or _MRP.search(label)):
                base = overlaps[0]
                base.label += " " + label
            else:
                columns.append(col)
    return sorted(columns, key=lambda c: c.left)


def _header_at(lines, start, gap):
    first = _text(lines[start])
    if not (_REF.search(first) or _MRP.search(first)):
        return None
    block = []
    for line in lines[start:start + 3]:
        if block and line[0].top - block[-1][0].top > 3 * max(w.size for w in line):
            break
        block.append(line)
        labels = _text([w for part in block for w in part])
        if _REF.search(labels) and _MRP.search(labels):
            cols = _columns(block, gap)
            refs = [c for c in cols
                    if _REF.search(c.label) and "description" not in c.label.casefold()]
            prices = [c for c in cols if _MRP.search(c.label)]
            if refs and len(refs) == len(prices) and all(r is not p for r,p in zip(refs, prices)):
                return cols, list(zip(refs, prices)), len(block)
            break
    return None


def _pair(words):
    """Read the price and preceding reference from the right edge."""
    if len(words) < 2:
        return None
    amount = _price(words[-1].text)
    if amount is None:
        return None
    end = len(words) - 1
    while end and words[end - 1].text.casefold() in {"₹", "rs", "rs.", "inr", "", "✓", "✔"}:
        end -= 1
    if end and (code := _code(words[end - 1].text)):
        return code, amount, words[:end - 1]
    return None


_UNIT_VALUE = re.compile(r"\d{1,3}[A-Za-z]{1,2}", re.I)


def _has_letter_and_digit(text: str) -> bool:
    """True for mixed codes like A9N61500. Values like 250V or 25A are not codes."""
    return (any(c.isalpha() for c in text) and any(c.isdigit() for c in text)
            and not _UNIT_VALUE.fullmatch(text))


def _locate(words, pair, tolerance):
    """Find (reference, price, words before ref, words between, words after price, note).

    1. A code containing letters and digits, directly followed by a price.
       The right-most such pair wins, so description words cannot be mistaken
       for the code, and a pack size after the price is never read as the price.
    2. Otherwise use the header's reference/price column positions.
    3. Last resort: last two tokens, always flagged for review.
    """
    for k in range(len(words) - 2, -1, -1):
        code = _code(words[k].text)
        amount = _price(words[k + 1].text)
        if (code and amount is not None and _has_letter_and_digit(code)
                and len(words) - (k + 2) <= 1):
            return code, amount, words[:k], [], words[k + 2:], None

    if pair:
        rcol, pcol = pair
        refs = [w for w in words
                if _code(w.text)
                and any(c.isdigit() for c in w.text)
                and (any(c.isalpha() for c in w.text) or len(w.text) >= 4)
                and rcol.left - tolerance <= (w.x0 + w.x1) / 2 <= rcol.right + tolerance]
        if refs:
            k = words.index(refs[0])
            prices = [w for w in words[k + 1:] if _price(w.text) is not None]
            if prices:
                price_word = min(prices, key=lambda w: abs((w.x0 + w.x1) / 2 - pcol.center))
                j = words.index(price_word)
                return (words[k].text, _price(price_word.text),
                        words[:k], words[k + 1:j], words[j + 1:], None)

    parsed = _pair(words)
    if parsed:
        code, amount, prefix = parsed
        return code, amount, prefix, [], [], "Verify reference and price: column positions unclear"
    return None


def unparsed_price_pages(pages: list[Page], rows: list[ProductRow]) -> list[int]:
    """Pages that look like price tables but produced no rows. Show these to the admin."""
    seen = {row.source_page for row in rows}
    return [p.page_number for p in pages
            if p.page_number not in seen and _REF.search(p.text) and _MRP.search(p.text)]


_EXTRA_LABELS = {"pack", "qty", "quantity"}


_BREAKER_FAMILY = re.compile(r"^(AC|DC) Miniature Circuit Breakers\s*-\s*(.+)$", re.I)
_CURVE_HEADING = re.compile(r"([BCD]) curve", re.I)
_STOCK_MARKS = {"", "✓", "✔"}


def _pole_table_header(lines, start):
    """Find current, pole, reference and price columns from their own labels."""
    if not _text(lines[start]).casefold().startswith("[in] rated"):
        return None
    header = [word for line in lines[start:start + 3] for word in line]
    current = next((word for word in header if word.text.casefold() == "current"), None)
    amps = next((word for word in header if word.text == "(A)"), None)
    refs = sorted([word for word in header if word.text.casefold() == "reference"], key=lambda w: w.x0)
    prices = sorted([word for word in header if word.text.casefold() == "mrp"], key=lambda w: w.x0)
    if current is None or amps is None or not refs or len(refs) != len(prices):
        return None

    first = lines[start]
    pole_labels = {
        word.x0: word.text for word, label in zip(first, first[1:])
        if word.text in {"1", "2", "3", "4"} and label.text.casefold() in {"pole", "poles"}
    }
    poles = [next((label for x, label in pole_labels.items() if abs(x - ref.x0) <= 3), None)
             for ref in refs]
    if None in poles or len(set(poles)) != len(refs):
        return None
    if any(ref.x1 >= price.x0 for ref, price in zip(refs, prices)) or any(
        price.x1 >= next_ref.x0 for price, next_ref in zip(prices, refs[1:])
    ):
        return None
    return current.x0, amps.x1, refs, prices, poles


def _pole_table(lines, page_number):
    """Extract breaker rows when the PDF explicitly labels numerical pole columns."""
    family = None
    for index, line in enumerate(lines):
        raw = _text(line)
        if match := _BREAKER_FAMILY.fullmatch(raw):
            family = (raw, match[1].upper(), match[2].split(" - ", 1)[0])
        if family is None or (header := _pole_table_header(lines, index)) is None:
            continue
        left, right, refs, prices, poles = header
        rows = []
        curve = None
        section = None
        moq = {}
        widths = {}
        for body in lines[index + 2:]:
            raw = _text(body)
            if rows and (_NOTE.search(raw) or raw.casefold().startswith("special application")):
                break
            if match := _CURVE_HEADING.fullmatch(raw):
                curve, section = match[1].upper(), raw
                continue
            if raw.casefold().startswith(("moq ", "module width")):
                target = moq if raw.casefold().startswith("moq ") else widths
                for ref, pole in zip(refs, poles):
                    value = next((w.text for w in body if abs(w.x0 - ref.x0) <= 3 and w.text.isdecimal()), None)
                    if value is not None:
                        target[pole] = value
                continue
            if not (left - 4 <= body[0].x0 and body[0].x1 <= right + 4 and _price(body[0].text) is not None):
                if not rows and family[1] == "DC" and raw.casefold().endswith("-dc"):
                    section = raw
                continue

            for col, (ref, price, pole) in enumerate(zip(refs, prices, poles)):
                start = ref.x0 - 3
                end = refs[col + 1].x0 - 3 if col + 1 < len(refs) else float("inf")
                code_cell = [w for w in body if abs(w.x0 - ref.x0) <= 3]
                if len(code_cell) != 1 or code_cell[0].text in _MISSING:
                    continue
                code = _code(code_cell[0].text)
                if not code or not any(ch.isdigit() for ch in code):
                    continue
                midpoint = (price.x0 + price.x1) / 2
                amounts = [_price(w.text) for w in body
                           if start < w.x0 < end and w.x0 > code_cell[0].x1
                           and abs((w.x0 + w.x1) / 2 - midpoint) <= 15 and w.text not in _STOCK_MARKS]
                valid = [value for value in amounts if value is not None and value > 0]
                current = body[0].text
                specs = {"Series": family[2], "Current (A)": current, "Poles": pole}
                if curve:
                    specs["Curve"] = curve
                if pole in moq:
                    specs["MOQ"] = moq[pole]
                if pole in widths:
                    specs["Modules"] = widths[pole]
                if family[1] == "DC":
                    # DC tables print width in a separate cell directly before each reference.
                    prior_price = prices[col - 1].x1 if col else right
                    width = [w.text for w in body if prior_price < w.x0 < start and w.text.isdecimal()]
                    if len(width) == 1:
                        specs["Modules"] = width[0]
                issue = None if len(valid) == 1 else "Verify MRP in the pole column"
                name = f"{current}A {pole} Pole {family[1]} MCB"
                rows.append(ProductRow(code, valid[0] if issue is None else None, family[0],
                                       section, name, specs, page_number, raw, bool(issue), issue))
        if rows:
            return rows
    return None


def parse_page(page: Page, *, line_tolerance: float = 2.5, header_gap: float = 10.0,
               label_headers: tuple[str, ...] | None = None) -> list[ProductRow]:
    """Parse right-aligned SKU/price pairs and retain incomplete rows for review."""
    lines = list(_lines(page.words, line_tolerance))
    if not lines:
        return []
    if pole_rows := _pole_table(lines, page.page_number):
        return pole_rows
    body_size = median(w.size for w in page.words)
    rows = []
    family = section = None
    attrs, pairs, groups = [], [], []
    extra_label = None
    label_keys = {s.casefold() for s in (label_headers or ("type", "pole", "poles"))}
    i = 0
    while i < len(lines):
        line = lines[i]
        raw = _text(line)
        if _NOTE.search(raw):
            attrs, pairs, groups = [], [], []
            i += 1
            continue
        header = _header_at(lines, i, header_gap)
        if header:
            cols, pairs, consumed = header
            attrs = [c for c in cols if c.left < pairs[0][0].left and not _UNIT.fullmatch(c.label)]
            groups = []
            # A "Pack" style heading sits in or just below the header, right of the first price column.
            nearby = [w for ln in lines[i:i + consumed + 2] for w in ln
                      if w.x0 >= pairs[0][1].left]
            extra_label = next((w.text.casefold().strip(".:").capitalize() for w in nearby
                                if w.text.casefold().strip(".:") in _EXTRA_LABELS), None)
            if len(pairs) > 1 and i:
                # Keep titles only when one title horizontally matches each pair.
                titles = _columns([lines[i - 1]], header_gap)
                for ref, price in pairs:
                    within = [c.label for c in titles if ref.left - header_gap <= c.center <= price.right + header_gap]
                    # A title that contains product codes is not a column title.
                    ok = len(within) == 1 and not any(
                        _has_letter_and_digit(t) for t in within[0].split())
                    groups.append(within[0] if ok else None)
            i += consumed
            continue
        i += 1
        if _UNIT.fullmatch(raw) or all(_UNIT.fullmatch(w.text) or "/" in w.text for w in line):
            continue
        if raw.isdecimal() and (not pairs or raw == str(page.page_number)):
            continue
        if len(pairs) > 1:
            cuts = [(p.center + r.center) / 2 for (_, p), (r, _) in zip(pairs, pairs[1:])]
            segments = [[] for _ in pairs]
            for w in line:
                segments[bisect_right(cuts, (w.x0 + w.x1) / 2)].append(w)
        else:
            segments = [line]

        shared = []
        emitted = False
        for index, words in enumerate(segments):
            if not words:
                continue
            words = [w for w in words if w.text in _MISSING or any(c.isalnum() for c in w.text)]
            if not words:
                continue
            issues = []
            middle, extras = [], []
            found = _locate(words, pairs[index] if pairs else None, header_gap)
            if found:
                ref, amount, prefix, middle, extras, note = found
                if note:
                    issues.append(note)
                if not pairs:
                    issues.append("Verify reference and price on headerless row")
            elif pairs:
                rcol, pcol = pairs[index]
                last = words[-1]
                center = (last.x0 + last.x1) / 2
                if _price(last.text) is not None and abs(center-pcol.center) < abs(center-rcol.center):
                    ref, amount, prefix = None, _price(last.text), words[:-1]
                    issues.append("Missing or unreadable reference")
                else:
                    # Require a code in the expected reference region for partial rows.
                    candidates = [w for w in words if _code(w.text) and
                                  (any(c.isalpha() for c in w.text) or len(w.text) >= 4) and
                                  abs((w.x0+w.x1)/2-rcol.center) <= max(rcol.right-rcol.left, header_gap)]
                    if len(candidates) != 1 or not any(ch.isdigit() for ch in candidates[0].text):
                        continue
                    candidate = candidates[0]
                    ref, amount, prefix = candidate.text, None, words[:words.index(candidate)]
                    issues.append("Missing or unreadable MRP")
            else:
                continue

            if index == 0:
                shared = prefix
            prefix = shared if index else prefix
            name = None
            specs = {}
            if attrs:
                cells = [[] for _ in attrs]
                for word in prefix:
                    pos = bisect_right([c.left - line_tolerance for c in attrs], word.x0) - 1
                    cells[max(0, pos)].append(word)
                for col, cell in zip(attrs, cells):
                    label = col.label.casefold()
                    if not cell:
                        if label in label_keys:
                            issues.append("Verify vertically merged label: " + col.label)
                    elif label in _DESCRIPTION:
                        name = _text(cell)
                    else:
                        specs[col.label] = _text(cell)
            else:
                name = _text(prefix + middle) or None
            if attrs and middle:
                name = (name + " " if name else "") + _text(middle)
            if extras:
                if extra_label:
                    specs[extra_label] = _text(extras)
                else:
                    issues.append("Unassigned text after price: " + _text(extras))
            if ref and ref.isdigit() and len(ref) < 4:
                issues.append("Reference looks too short")
            if amount is not None and amount <= 0:
                issues.append("Price is zero or negative")
            if groups:
                if groups[index]:
                    specs["Column group"] = groups[index]
                else:
                    issues.append("Verify column group")
            if not any((family, section, name)):
                issues.append("Missing product description and headings")
            rows.append(ProductRow(ref, amount, family, section, name, specs,
                                   page.page_number, raw, bool(issues), "; ".join(issues) or None))
            emitted = True
        if not emitted and len(line) <= 14 and any(w.text.isalpha() for w in line):
            if median(w.size for w in line) >= 1.3 * body_size:
                if len(line) <= 10 and not raw.endswith((".", ":", ",")):
                    family, section = raw, None
            elif not raw.endswith((".", ":", ",")) and not any(
                _code(w.text) and any(ch.isdigit() for ch in w.text) for w in line
            ):
                section = raw
    from app.ingestion.catalog_details import enrich_catalog_page

    return enrich_catalog_page(page, rows)
