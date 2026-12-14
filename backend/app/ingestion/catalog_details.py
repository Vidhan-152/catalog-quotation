"""Reconcile catalog extraction with visible cells and preserve row and range details."""

from collections import Counter
from dataclasses import replace
import re

from app.ingestion.page_reader import Page
from app.ingestion.price_parser import ProductRow, _lines, _text
from app.ingestion.table_geometry import read_table_rows
from app.matching.attributes import attributes, normalized

_RESIDUAL = re.compile(r"^(?:AC|SI Type) Residual Current (?:Circuit Breakers?|Breaker Overload).+ - .+|^Vigi Block for .+\)$", re.I)
_CURVE = re.compile(r"tripping characteristics\s*-\s*([BCD]) curve", re.I)
_OLD_METADATA = {
    "column group", "earth leakage sensitivity ma", "in rated current a",
    "pole description", "poles description", "description description", "operational voltage v",
    "ue rated", "module width 18mm module", "module width 18mm 1 pole module",
    "color", "colour", "module width", "earth leakage", "rated voltage v",
}
# These fields refer to variants, so the printed cells outrank the older parser.
_CELL_FIELDS = {"Current (A)", "Poles", "Sensitivity (mA)", "Modules", "Voltage (V)",
                "Finish", "Pack", "Type", "Variant", "MOQ", "Price availability"}
_TABLE_CATEGORY = re.compile(r"^functional plaques$|^mini enclosures(?: for modular devices)?$", re.I)
_NO_FAMILY = {"", "n", "new", "product", "products"}


def _residual_context(page: Page, headers):
    contexts = {}
    lines = list(_lines(page.words, 2.5))
    headings = [(line[0].top, _text(line)) for line in lines if _RESIDUAL.fullmatch(_text(line))]
    for top in headers:
        match = next(((y, heading) for y, heading in reversed(headings) if y < top), None)
        if not match:
            continue
        y, heading = match
        notes = []
        for line in lines:
            if not y < line[0].top < top:
                continue
            if line[0].x0 < 245:
                continue
            words = line
            text = _text(words)
            if text.startswith(("•", "°")):
                notes.append(text)
            elif notes and text:
                notes[-1] += " " + text
        fields = {}
        if " - " in heading:
            fields["Series"] = heading.rsplit(" - ", 1)[1]
        elif heading.startswith("Vigi Block"):
            fields["Series"] = "Vigi Block"
        if heading.startswith("SI Type"):
            fields["RCD Type"] = "SI"
        inspection = " ".join(notes)
        if re.search(r"\bAC (?:Type|Class)\b", inspection, re.I):
            fields["RCD Type"] = "AC"
        if curve := _CURVE.search(inspection):
            fields["Curve"] = curve[1].upper()
        standards = [re.sub(r"^[•°]\s*Complies to\s+", "", note, flags=re.I)
                     for note in notes if re.match(r"^[•°]\s*Complies to\s+", note, re.I)]
        if standards:
            fields["Standards"] = "; ".join(standards)
        if notes:
            fields["Range notes"] = "\n".join(notes)
        contexts[top] = (heading, fields)
    return contexts


def typed_specs(name, fields):
    """Expose measured attributes separately while preserving the printed wording."""
    normalized = attributes(name or "", fields)
    for key, values in (
        ("Current (A)", [f"{v:f}{u.upper()}" for v, u in sorted(normalized.current)]),
        ("Voltage (V)", [f"{v:f}" for v in sorted(normalized.voltage)]),
        ("Poles", sorted(normalized.poles)),
        ("Sensitivity (mA)", [f"{v:f}" for v in sorted(normalized.sensitivity)]),
        ("Modules", sorted(normalized.modules)),
        ("Ways", sorted(normalized.ways)),
        ("Pins", sorted(normalized.pins)),
        ("Gangs", sorted(normalized.gangs)),
        ("Curve", sorted(v.upper() for v in normalized.curve)),
        ("IP Rating", sorted(v.upper() for v in normalized.ip)),
        ("Finish", [v.title() for v in sorted(normalized.finish)]),
    ):
        if len(values) == 1:
            fields.setdefault(key, values[0])
    return fields


def _name_for(family, section, fields):
    if "Sensitivity (mA)" in fields and "Current (A)" in fields:
        label = "RCBO" if "RCBO" in (family or "") else "RCCB"
        if (family or "").startswith("Vigi Block"):
            label = "Vigi Block"
        pole = fields.get("Poles", "")
        pole = f"{pole} Pole" if pole.isdecimal() else pole
        return " ".join(part for part in (
            f"{fields['Current (A)']}A", pole, f"{fields['Sensitivity (mA)']}mA", label,
            fields.get("RCD Type"), fields.get("Series") if fields.get("Series") != label else None,
        ) if part)
    core = [fields.get(key) for key in ("Type", "Current (A)", "Voltage (V)", "Poles", "Modules")]
    details = [f"{value}{suffix}" for value, suffix in zip(core, ("", "A", "V", " poles", " modules")) if value]
    return " ".join(details) or section or None


def enrich_catalog_page(page: Page, legacy: list[ProductRow]) -> list[ProductRow]:
    cells = read_table_rows(page.words, page.headers, page.rules)
    if not cells:
        if any("wiring diagram" in line.casefold() for line in page.text.splitlines()[:2]):
            return []
        issue = "Verify row against the PDF: table cells could not be confirmed"
        return [replace(row, specs=typed_specs(row.name, dict(row.specs)),
                        needs_review=True, review_reason=row.review_reason or issue) for row in legacy]
    by_ref = {}
    for old in legacy:
        if old.reference:
            by_ref.setdefault(old.reference.strip("*").casefold(), []).append(old)
    residuals = _residual_context(page, {cell.header_top for cell in cells}) if page.page_number in {12, 13} else {}
    headings = [(line[0].top, _text(line)) for line in _lines(page.words, 2.5)
                if _TABLE_CATEGORY.fullmatch(_text(line))]
    categories = {}
    previous_end = 0
    for top in sorted({cell.header_top for cell in cells}):
        category = next((label for y, label in reversed(headings) if previous_end < y < top), None)
        if category:
            categories[top] = category
        previous_end = max(cell.top for cell in cells if cell.header_top == top)
    names = Counter(row.family for row in legacy if (row.family or "").casefold() not in _NO_FAMILY)
    default_family = names.most_common(1)[0][0] if names else (page.text.splitlines() or [None])[0]
    frequencies = Counter(cell.reference.casefold() for cell in cells)
    output = []
    matched = set()
    for cell in cells:
        code = cell.reference.casefold()
        if frequencies[code] != 1:
            continue
        existing = by_ref.get(code, [])
        base = min(existing, key=lambda row: (row.mrp != cell.price, row.needs_review)) if existing else None
        # Keep reportable provenance from the prior row, while dropping malformed duplicate labels.
        fields = {key: value for key, value in (base.specs if base else {}).items()
                  if normalized(key) not in _OLD_METADATA and key not in _CELL_FIELDS}
        fields.update(cell.fields)
        family = base.family if base and (base.family or "").casefold() not in _NO_FAMILY else default_family
        section = base.section if base else None
        if category := categories.get(cell.header_top):
            section = category
            fields["Product type"] = category
            if (default_family or "").casefold().startswith("kaedra"):
                family = default_family
        if cell.header_top in residuals:
            family, context_fields = residuals[cell.header_top]
            fields.update(context_fields)
            section = None
        first_line = (page.text.splitlines() or [""])[0]
        if first_line.casefold().startswith("pratika"):
            fields.setdefault("Series", "PratiKa")
        if "Variant" in fields and re.search(
            r"white|gr[ae]y|bronze|wood|glass|black|silver|champagne|gold|anthracite",
            fields["Variant"], re.I
        ):
            fields.setdefault("Finish", fields["Variant"])
        name = cell.name or (base.name if base else None) or _name_for(family, section, fields)
        issue = None
        if cell.price is None or cell.price <= 0:
            issue = "Price is unavailable in the source table"
        elif not name and not fields:
            issue = "Verify missing description and specs"
        elif "Sensitivity (mA)" in fields and ("Current (A)" not in fields or "Poles" not in fields):
            issue = "Verify missing current rating or pole count"
        output.append(ProductRow(cell.reference, cell.price, family, section, name,
                                 typed_specs(name, fields), page.page_number, cell.raw,
                                 bool(issue), issue))
        matched.add(code)
    for row in legacy:
        source_tokens = set(row.source_text.casefold().split())
        if row.reference is None and source_tokens & matched:
            continue
        if row.reference and row.needs_review and source_tokens & matched and row.reference.isdecimal():
            other = [cell for cell in cells if cell.reference.casefold() in source_tokens]
            if any(str(cell.price) == row.reference or cell.fields.get("Pack") == row.reference for cell in other):
                continue
        if row.needs_review and (re.search(r"\b(?:reference MOQ|Tel\.)", row.source_text, re.I)
                                 or row.reference and row.reference.endswith("_") and row.mrp is None):
            continue
        if row.reference and row.reference.strip("*").casefold() in matched:
            continue
        # Keep unresolved candidates visible to reviewers. They must not pass bulk approval.
        fields = typed_specs(row.name, dict(row.specs))
        issue = row.review_reason or "Verify row against the PDF: table cells could not be confirmed"
        output.append(replace(row, specs=fields, needs_review=True, review_reason=issue))
    return output
