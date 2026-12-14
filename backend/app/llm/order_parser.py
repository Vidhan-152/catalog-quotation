"""Parse order lists locally and validate Ollama's evidence for free-form orders."""

import json
import logging
import re
from dataclasses import dataclass

from pydantic import ValidationError

from app.core.errors import ValidationFailedError
from app.llm.ollama import LLMResponseError, LLMUnavailableError, chat_json
from app.llm.order_list import amount_unit_at, parse_order_list, read_amount, read_heading
from app.llm.prompts.order import SCHEMA, SYSTEM, ItemEvidence, OrderEvidence
from app.matching.attributes import attributes, description_words, normalized, order_spec_matches, order_specs, reference_token
from app.schemas.order import ParsedOrder, ParsedOrderItem

logger = logging.getLogger(__name__)

_RESERVED_SPECS = {"manufacturer", "brand", "series", "range", "product type", "reference", "sku",
                   "quantity", "unit", "price", "mrp"}


def _span(phrase: str, source: str, start: int = 0) -> re.Match | None:
    words = phrase.split()
    if not words:
        return None
    pattern = r"(?<![\w-])" + r"\s+".join(re.escape(word) for word in words) + r"(?![\w-])"
    return re.compile(pattern, re.I).search(source, start)


def _without(text: str, phrase: str | None) -> str:
    match = _span(phrase or "", text)
    return text if not match else (text[:match.start()] + " " + text[match.end():]).strip(" ,:-")


@dataclass
class OrderContext:
    manufacturer: str | None = None
    series: str | None = None
    curve: str | None = None

    def update(self, text: str) -> str:
        remaining = []
        for line in text.splitlines():
            if heading := read_heading(line):
                key, value = heading
                if key == "manufacturer":
                    self.series = self.curve = None
                setattr(self, key, value)
            else:
                remaining.append(line)
        return "\n".join(remaining)


def _count_span(phrase: str, source: str, description: re.Match, reference: str | None) -> re.Match | None:
    excluded = [description.span(), *(match.span() for _, match in order_spec_matches(source))]
    if code := _span(reference or "", source):
        excluded.append(code.span())
    start = 0
    while count := _span(phrase, source, start):
        left, right = count.span()
        if not any(left < end and begin < right for begin, end in excluded):
            # A count must not be a fragment of a decimal value.
            if not (re.search(r"\d\.$", source[:left]) or re.match(r"\.\d", source[right:])):
                return count
        start = right
    return None


def _clean_item(raw: ItemEvidence, source: str, context: OrderContext) -> tuple[ParsedOrderItem | None, list[str]]:
    warnings = []
    description = _span(raw.description, source)
    if description is None:
        return None, ["Skipped a product description that could not be located in its order clause"]

    reference = None
    if raw.reference.strip():
        written = _span(raw.reference, source)
        if written and reference_token(written.group()):
            reference = written.group()
        else:
            warnings.append("Ignored a product code that could not be confirmed in its order clause")

    tags = {}
    for key in ("manufacturer", "series"):
        value = getattr(raw, key)
        inherited = getattr(context, key)
        written = _span(value, source)
        distinct_value = written and not (
            (order_specs(written.group()) or attributes(written.group()).kind)
            and not description_words(written.group(), attributes(written.group()).kind)
        )
        tags[key] = written.group() if distinct_value else inherited
        if value.strip() and not distinct_value and normalized(value) != normalized(inherited or ""):
            warnings.append(f"Ignored a {key} that could not be confirmed in its order clause or heading")

    quantity = unit = None
    technical = source
    if raw.quantity_text.strip():
        count = _count_span(raw.quantity_text, source, description, reference)
        if count:
            quantity, unit = read_amount(count.group())
            if quantity is not None:
                end = count.end()
                if unit is None and (written_unit := amount_unit_at(source, end)):
                    if not (end < description.end() and description.start() < written_unit.end()):
                        unit = written_unit["unit"]
                        end = written_unit.end()
                technical = source[:count.start()] + " " + source[end:]
        if quantity is None:
            warnings.append("Ignored a quantity that could not be confirmed in its order clause")

    name = description.group()
    for value in (*tags.values(), reference):
        name = _without(name, value)
        technical = _without(technical, value)

    specs = order_specs(technical)
    for spec in raw.specs:
        key = " ".join(spec.name.split())
        canonical = normalized(key)
        if not canonical or canonical in _RESERVED_SPECS:
            continue
        if value := _span(spec.value, technical):
            if all(normalized(existing) != canonical for existing in specs):
                specs[key] = value.group()
        else:
            warnings.append("Ignored a specification that could not be confirmed in its order clause")

    kind = attributes(name).kind
    if context.curve and not reference:
        if not kind and specs and not description_words(name, None):
            name += " MCB"
            kind = "mcb"
        if kind == "mcb":
            specs.setdefault("Curve", context.curve)
    if not name.strip() and not reference:
        return None, warnings + ["Skipped a clause without a product description or code"]

    issues = ["Review the quantity and requirements parsed from free-form text"]
    if quantity is None:
        issues.append("Quantity missing")
    return ParsedOrderItem(
        description=name or reference, quantity=quantity, unit=unit,
        reference=reference, specs=specs, issues=issues, **tags,
    ), warnings


def _possibly_an_item(text: str) -> bool:
    return bool(re.search(r"\b\d+(?:\.\d+)?\s+\w", text) or attributes(text).kind or order_specs(text) or any(
        reference_token(word.strip(".,;:")) for word in text.split()
    ))


def _ground_order(order: OrderEvidence, text: str) -> ParsedOrder:
    items = []
    warnings = []
    cursor = 0
    uncovered = []
    context = OrderContext()
    for raw in order.items:
        clause = _span(raw.source, text, cursor)
        if clause is None:
            warnings.append("Skipped an item whose source clause was unconfirmed or overlapped another item")
            continue
        uncovered.append(context.update(text[cursor:clause.start()]))
        item, notes = _clean_item(raw, clause.group(), context)
        warnings.extend(notes)
        if item:
            items.append(item)
        cursor = clause.end()
    uncovered.append(context.update(text[cursor:]))
    if any(_possibly_an_item(gap) for gap in uncovered):
        warnings.append("Some order text may contain an item Ollama did not capture")

    questions = [f"How many '{item.description}' do you need?" for item in items if item.quantity is None]
    if not items:
        questions.append("I could not find any products in that text. What would you like to order?")
    return ParsedOrder(items=items, questions=questions, warnings=list(dict.fromkeys(warnings)))


def parse_order(text: str) -> ParsedOrder:
    text = text.strip()
    if not text:
        raise ValidationFailedError("Order text is required")

    structured = parse_order_list(text, _read_line)
    if structured is not None:
        return structured
    return _ask_model(text)


def _read_line(line: str, context: dict) -> tuple[list[ParsedOrderItem], list[str]]:
    """Send one unclear line to the model and give it the list's shared heading."""
    try:
        parsed = _ask_model(line)
    except (LLMResponseError, LLMUnavailableError):
        parsed = None
    if parsed is None or not parsed.items:
        return [], [f"Could not read this line, please check it: {line}"]
    for item in parsed.items:
        item.series = item.series or context["series"]
        item.manufacturer = item.manufacturer or context["manufacturer"]
        if context["curve"] and attributes(item.description).kind == "mcb":
            item.specs.setdefault("Curve", context["curve"])
    return parsed.items, parsed.warnings


def _ask_model(text: str) -> ParsedOrder:
    user = json.dumps({"order": text}, ensure_ascii=False)
    best = None
    best_quality = None
    system = SYSTEM
    for _ in range(2):
        try:
            grounded = _ground_order(OrderEvidence.model_validate(chat_json(system, user, SCHEMA)), text)
        except (ValidationError, LLMResponseError):
            system = SYSTEM + "\nRetry: return the required JSON object and include every required field."
            continue
        if not grounded.warnings and (grounded.items or best is None or not best.items):
            return grounded
        quality = (len(grounded.items), sum(item.quantity is not None for item in grounded.items),
                   -len(grounded.warnings))
        if best_quality is None or quality > best_quality:
            best, best_quality = grounded, quality
        system = SYSTEM + ("\nRetry: use one exact, non-overlapping source clause per product. "
                           "Check that each count, code, brand, series and spec is copied from that clause.")
    if best is None:
        raise LLMResponseError()

    logger.info("Parsed %d order items with %d review warnings", len(best.items), len(best.warnings))
    return best
