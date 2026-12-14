"""Parse numbered or quantity-delimited trade orders without calling Ollama."""

import re
from collections.abc import Callable
from decimal import Decimal

from app.matching.attributes import attributes, description_words, order_specs, reference_token
from app.schemas.order import ParsedOrder, ParsedOrderItem

_SERIES = re.compile(r"(?:series\s*:\s*(?P<prefix>[^=:\n]+)|(?P<suffix>[^=:\n]+?)\s+series\s*:?)$", re.I)
_BRAND = re.compile(r"(?:manufacturer|brand)\s*:\s*([^=:\n]+)$", re.I)
_MCB_HEADING = re.compile(
    r"(?:(?:all\s+)?mcbs?)\b\s*(?:(?:are|is)\s+)?"
    r"(?:(?:in|of)\s+)?(?:[:\-]\s*)?(?P<curve>[bcdkz]\s*[-–]?\s*curve)\s*:?",
    re.I,
)
_NUMBER = re.compile(r"^\s*(?:\d+\s*(?:[-)\u2013:]|\.(?!\d))|[-*•])\s*")
_UNIT = r"nos?\.?|pcs?\.?|pieces?|units?|ea\.?|each|sets?|rolls?|box(?:es)?|packs?|cartons?|pairs?|m|met(?:er|re)s?"
_AMOUNT_UNIT = re.compile(rf"\s*(?P<unit>{_UNIT})(?![\w-])", re.I)
_AMOUNT = re.compile(rf"\s*(?P<qty>\d+(?:\.\d+)?)\s*(?P<unit>{_UNIT})?\s*$", re.I)
_DOTTED = re.compile(rf"(?:\.{{2,}}|…+)\s*(?P<qty>\d+(?:\.\d+)?)\s*(?P<unit>{_UNIT})?\s*$", re.I)
_TRAILING = re.compile(rf"\s+(?P<qty>\d+(?:\.\d+)?)\s*(?P<unit>{_UNIT})\s*$", re.I)
_INLINE_LINES = re.compile(r"(?<=[\s;])(?=\d{1,2}\s*[-.)]\s*(?!\d+\s*[mM]\b))")


_PROSE = re.compile(r"^(?:please|kindly|need|send|get|can you|could you|i need|we need|i want)\b", re.I)


# Range names that clients write without the word "series", e.g. "ALL LIVIA:".
_RANGES = r"livia|miluz lara|opale|unica pure|unica x|zencelo|avataron|xc60|acti ?9|kaedra|pratika"
_BARE_RANGE = re.compile(rf"(?:all\s+|only\s+|in\s+)?({_RANGES})(?:\s+(?:items?|range|only))?\s*[:\-]?", re.I)
# A heading typed on the same line as the first item: "ALL LIVIA SERIES 1- 40A MCB".
_JOINED_HEADING = re.compile(
    rf"^(.*?(?:\bseries\b|\b(?:{_RANGES})\b))\s*[:\-]?\s+(?=\d{{1,2}}\s*[-.)](?!\d*\s*m\b))", re.I)
_LEAD_WORDS = re.compile(r"^(?:(?:all|only|in|of|items?|are|is|material)\s+)+", re.I)
_GREETING = re.compile(r"(?:hi|hello|dear|sir|madam|thanks|thank you|regards|good (?:morning|evening)|"
                       r"(?:pls|please|kindly) (?:find|send|share|quote))[^\d]*", re.I)
_SEPARATED = re.compile(rf"\s+[-–:x×]\s*(?P<qty>\d+(?:\.\d+)?)\s*(?P<unit>{_UNIT})?\s*$", re.I)


def read_heading(line: str) -> tuple[str, str] | None:
    line = line.strip()
    if header := _BARE_RANGE.fullmatch(line):
        return "series", header[1]
    if header := _MCB_HEADING.fullmatch(line):
        return "curve", header["curve"][0].upper()
    if header := _SERIES.fullmatch(line):
        return "series", _LEAD_WORDS.sub("", (header["prefix"] or header["suffix"]).strip())
    if header := _BRAND.fullmatch(line):
        return "manufacturer", header[1].strip()
    return None


def read_amount(text: str) -> tuple[Decimal | None, str | None]:
    """Read one verbatim quantity and optional order unit."""
    amount = _AMOUNT.fullmatch(text.strip())
    if amount is None:
        return None, None
    quantity = Decimal(amount["qty"])
    return (quantity if quantity > 0 else None), amount["unit"]


def amount_unit_at(text: str, start: int) -> re.Match | None:
    """Find a unit immediately after an already confirmed count."""
    return _AMOUNT_UNIT.match(text, start)


def parse_order_list(text: str, fallback: Callable | None = None) -> ParsedOrder | None:
    """Read list lines by rule. `fallback(line, context)` reads only the lines rules cannot."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) == 1 and (lines[0].count("=") > 1 or re.search(r"\bseries\s*:?\s+\d", lines[0], re.I)):
        lines = [part.strip(" ;") for part in _INLINE_LINES.split(lines[0])]
        # A prefix like "LIVIA SERIES" is its own line.
        lines = [part for part in lines if part]
    lines = [part for line in lines for part in _JOINED_HEADING.sub(r"\1\n", line).split("\n")]
    if not lines:
        return None
    unread = []
    series = None
    manufacturer = None
    breaker_curve = None
    items = []
    questions = []
    for line in lines:
        if heading := read_heading(line):
            kind, value = heading
            if kind == "curve":
                breaker_curve = value
            elif kind == "series":
                series = value
            else:
                manufacturer = value
                series = None
                breaker_curve = None
            continue
        if _GREETING.fullmatch(line):
            continue
        context = {"series": series, "manufacturer": manufacturer, "curve": breaker_curve}
        marker = _NUMBER.match(line)
        row = line[marker.end():] if marker else line
        if "=" in row:
            description, _, raw_quantity = row.partition("=")
            amount = _AMOUNT.fullmatch(raw_quantity)
        elif marker or series or manufacturer or breaker_curve:
            amount = _DOTTED.search(row)
            if not amount and _PROSE.match(row):
                unread.append((len(items), line, context))
                continue
            amount = amount or _SEPARATED.search(row) or _TRAILING.search(row)
            # A chatty line with no clear count is for the model, not for guessing.
            if not amount and not marker and description_words(row, attributes(row).kind):
                unread.append((len(items), line, context))
                continue
            description = row[:amount.start()] if amount else row
        elif not _PROSE.match(row) and (amount := _SEPARATED.search(row) or _TRAILING.search(row)):
            description = row[:amount.start()]
        else:
            unread.append((len(items), line, context))
            continue
        description = description.strip()
        if amount and "=" not in row:
            description = re.sub(r"\s+[x×-]$", "", description, flags=re.I)
        if not description:
            unread.append((len(items), line, context))
            continue
        qty = Decimal(amount["qty"]) if amount else None
        quantity = qty if qty is not None and qty > 0 else None
        issues = [] if quantity is not None else ["Quantity missing or invalid"]
        if issues:
            questions.append(f"How many '{description}' do you need?")
        reference = reference_token(description)
        specs = order_specs(description)
        kind = attributes(description).kind
        if breaker_curve and not reference:
            if not kind and specs and not description_words(description, None):
                description += " MCB"
                kind = "mcb"
            if kind == "mcb":
                specs.setdefault("Curve", breaker_curve)
        items.append(ParsedOrderItem(
            description=description, quantity=quantity, unit=amount["unit"] if amount else None,
            manufacturer=manufacturer, reference=reference, series=series,
            specs=specs, issues=issues,
        ))
    warnings = []
    if unread:
        # Pure prose goes to the model as one piece.
        if not items or fallback is None:
            return None
        added = 0
        for position, line, context in unread:
            found, notes = fallback(line, context)
            items[position + added:position + added] = found
            added += len(found)
            warnings.extend(notes)
            questions.extend(f"How many '{item.description}' do you need?" for item in found if item.quantity is None)
    if not items:
        questions.append("What products would you like to order?")
    return ParsedOrder(items=items, questions=questions, warnings=warnings)
