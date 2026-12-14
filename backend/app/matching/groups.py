"""Build searchable catalog branches and parameter indexes for an order."""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from typing import Any

from app.matching.attributes import FILTERS, Attributes, attributes, indexed_values, normalized
from app.models import Product

# Printed headings in this edition may include product types or marketing text.
# Only known range names are mapped across those headings.
_RANGE_HEADINGS = {
    "introducing unica pure plus switches": "unica pure plus",
    "pratika plugs and sockets": "pratika",
    "56 series plugs and sockets": "56",
    "56 series": "56",
    "kaedra enclosures weather proof": "kaedra",
}


def series_key(value: str) -> str:
    return normalized(value.replace("+", " plus ")).removesuffix(" series")


@lru_cache(maxsize=8192)
def _profile(name: str, section: str, family: str, specs: tuple[tuple[str, str], ...]):
    specs = dict(specs)
    details = name or next((v for k, v in specs.items() if normalized(k) == "description"), "")
    fields = attributes(details, specs, fallback_kind=section)
    fields.words.update(word for key, value in specs.items()
                        if normalized(key) in {"standards", "variant", "type", "rcd type", "brand range", "series", "colour code"}
                        for word in normalized(value).split())
    # The corrected workbook's structured ratings outrank description text.
    explicit = attributes("", {key: value for key, value in specs.items()
                               if normalized(key) in {
                                   "current a", "voltage v", "poles", "pole", "number of poles",
                                   "no of poles", "sensitivity ma", "modules", "finish", "ways",
                                   "pins", "gangs", "curve", "ip rating", "rcd type",
                               }})
    for key in FILTERS:
        if value := getattr(explicit, key):
            setattr(fields, key, value)
    if explicit.voltage_ranges:
        fields.voltage = explicit.voltage
        fields.voltage_ranges = explicit.voltage_ranges
    table_kind = attributes(specs.get("Table product type", "")).kind
    group = normalized(specs.get("Product type", ""))
    # A workbook group can describe several distinct products.
    # Use the printed description and section within those groups.
    broad = {"industrial plug socket switch", "industrial plug socket", "weatherproof switch socket",
             "fan regulator dimmer", "accessory", "control and command device",
             "smart control device", "enclosure accessory", "distribution board accessory"}
    special = {"tv socket", "switched socket", "surge cartridge", "bell push", "motor starter",
               "occupancy sensor", "plaque", "auxiliary"}
    if table_kind:
        fields.kind = table_kind
    elif group and group not in broad and fields.kind not in special:
        fields.kind = attributes(specs["Product type"]).kind or fields.kind
    heading = normalized(family)
    if fields.kind is None and not any(phrase in heading for phrase in (
        "plugs and sockets", "plugs sockets", "switches and sockets", "accessories",
    )):
        fields.kind = attributes(family).kind
    if fields.kind in {"mcb", "rcbo"}:
        fields.curve.update(attributes(section).curve)
    if (heading.startswith("ac miniature circuit breakers xc60")
            and details.isdecimal() and fields.kind == "mcb"):
        # The printed xC60 table labels the numeric description column as rated current in A.
        fields.current.add((Decimal(details), "a"))

    aliases = {series_key(family)} if family else set()
    if family:
        title = series_key(family.split(" - ", 1)[0])
        aliases.add(_RANGE_HEADINGS.get(title, title))
        if heading.startswith("ac miniature circuit breakers xc60"):
            aliases.update(("xc60", "acti 9", "acti9"))
        if heading.startswith("ac residual current circuit breakers xid"):
            aliases.update(("xid", "acti 9", "acti9"))
        if heading.startswith("acti 9"):
            aliases.update(("acti 9", "acti9"))
    aliases.update(series_key(v) for k, v in specs.items() if normalized(k) in {"series", "range", "brand range"})
    return details, fields, frozenset(aliases)


@dataclass
class CatalogEntry:
    product: Product
    manufacturer: str
    details: str
    fields: Attributes


class GroupIndex:
    def __init__(self, metadata):
        self.profiles = tuple(_profile(name, section, family, specs)
                              for _, name, section, family, specs, _, _ in metadata)
        self.branches: dict[tuple[str, str, str], set[int]] = defaultdict(set)
        self.references: dict[str, set[int]] = defaultdict(set)
        self.base_references: dict[str, set[int]] = defaultdict(set)
        self.voltage_ranges: dict[tuple[Decimal, Decimal], set[int]] = defaultdict(set)
        self.parameters: dict[tuple[str, Any], set[int]] = defaultdict(set)

        for index, (sku, _, _, _, specs, manufacturer, catalog_name) in enumerate(metadata):
            _, fields, series = self.profiles[index]
            self.references[sku.casefold()].add(index)
            if base := dict(specs).get("Base reference"):
                self.base_references[base.casefold()].add(index)
            for interval in fields.voltage_ranges:
                self.voltage_ranges[interval].add(index)
            brand_words = normalized(manufacturer).split()
            brands = [" ".join(brand_words[:end]) for end in range(len(brand_words) + 1)]
            ranges = {""} | (set(series) if series else {series_key(catalog_name)})
            kinds = {"", fields.kind} if fields.kind else {""}
            for brand in brands:
                for range_name in ranges:
                    for kind in kinds:
                        self.branches[(brand, range_name, kind)].add(index)
            for key in FILTERS:
                for value in indexed_values(fields, key) or {None}:
                    self.parameters[(key, value)].add(index)


@lru_cache(maxsize=2)
def _catalog_index(metadata) -> GroupIndex:
    # Cache positions and normalized metadata only. Prices, review status and
    # visibility always come from the current database query.
    return GroupIndex(metadata)


class CatalogGroups:
    def __init__(self, rows, *, reuse: bool = True):
        self.rows = tuple(rows)
        metadata = tuple(
            (product.reference, product.name or "", product.section or "", product.family or "",
             tuple((key, str(value)) for key, value in (product.specs or {}).items()),
             manufacturer, catalog_name)
            for product, manufacturer, catalog_name in self.rows
        )
        self.index = _catalog_index(metadata) if reuse and len(metadata) <= 10000 else GroupIndex(metadata)

    def _entry(self, index: int) -> CatalogEntry:
        product, manufacturer, _ = self.rows[index]
        details, fields, _ = self.index.profiles[index]
        return CatalogEntry(product, manufacturer, details, fields)

    def candidates(self, reference: str | None, brand: str, series: str, fields: Attributes):
        if reference:
            # Keep exact-code results for spec conflict explanations.
            hits = self.index.references.get(reference.casefold(), set())
            scope = self.index.branches.get((brand, series, ""), set())
            hits = hits & scope
            if not hits:
                hits = self.index.base_references.get(reference.casefold(), set()) & scope
            return (self._entry(index) for index in hits)

        hits = self.index.branches.get((brand, series, fields.kind or ""), set()).copy()
        for key in FILTERS:
            values = getattr(fields, key)
            if not values or not hits:
                continue
            known = [self.index.parameters.get((key, value), set()) for value in values]
            if key == "voltage":
                for value in values:
                    covering = (posting for (low, high), posting in self.index.voltage_ranges.items()
                                if low <= value <= high)
                    hits.intersection_update(set().union(self.index.parameters.get((key, value), set()), *covering))
            elif key == "current":
                # Every explicitly requested rating must be established by the catalog.
                for posting in known:
                    hits.intersection_update(posting)
            else:
                # Retain rows missing a field so users can see partial matches.
                known.append(self.index.parameters.get((key, None), set()))
                hits = set().union(*(hits & posting for posting in known))
        return (self._entry(index) for index in hits)
