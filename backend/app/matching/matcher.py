"""Match each order against verified catalog data and preserve ambiguous choices."""

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.matching import defaults
from app.matching.attributes import FILTERS, attributes, description_words, matches_parameter, normalized
from app.matching.groups import CatalogGroups, series_key
from app.matching.specs import decide, has_value
from app.models import Catalog, Product
from app.schemas.matching import Candidate, ItemMatch, MatchedOrder
from app.schemas.order import ParsedOrder, ParsedOrderItem
from app.schemas.product import ProductOut

_MAX_CANDIDATES = 5


def contains_terms(words: set[str], terms: set[str]) -> bool:
    return all(word in words or word + "s" in words or
               (word.endswith("s") and word[:-1] in words) for word in terms)


def _evaluate(item, requested, terms, series, raw_specs, entry):
    actual = entry.fields
    reasons = []
    missing = []
    exact = bool(item.reference and entry.product.reference.casefold() == item.reference.casefold())
    if item.reference:
        reasons.append(f"Exact code match: {entry.product.reference}" if exact else f"Base reference: {item.reference}")
    if series:
        reasons.append(f"Series: {item.series or series}")
    if item.manufacturer:
        reasons.append(f"Manufacturer: {entry.manufacturer}")
    if requested.kind:
        if actual.kind != requested.kind:
            if not item.reference:
                return None
            missing.append(f"Product type does not match {requested.kind}")
        else:
            reasons.append(f"Product type: {actual.kind}")

    for key, label in FILTERS.items():
        wanted = getattr(requested, key)
        if not wanted:
            continue
        if not matches_parameter(actual, key, wanted):
            missing.append(f"Requested {label} could not be confirmed")
        elif key == "current":
            ratings = [f"{value:g}{unit.upper()}" for value, unit in sorted(actual.current)]
            reasons.append(f"Catalog current rating: {' / '.join(ratings)}")
        else:
            reasons.append(f"Matches requested {label}")

    words = actual.words | set(normalized(entry.product.section or "").split())
    if terms and not contains_terms(words, terms):
        if not item.reference:
            return None
        missing.append("Additional description details could not be confirmed")
    elif terms:
        reasons.append("Matches description details")

    actual_specs = {normalized(key): str(value).casefold() for key, value in (entry.product.specs or {}).items()}
    for key, value in raw_specs:
        canonical = normalized(key)
        if has_value(actual_specs.get(canonical, ""), value) or has_value(entry.details.casefold(), value):
            reasons.append(f"Matches {value}")
        else:
            missing.append(f"{key} {value} could not be confirmed")
    return reasons, missing, "exact" if exact else "semantic"


def _alternatives(item, requested, terms, series, raw_specs, groups):
    """Offer the nearest thing when the named series lacks it. Nothing is pre-selected."""
    if item.reference or not series or not requested.kind:
        return []
    if requested.kind == "switch" and requested.current:
        # A switch may be rated higher than asked. Breakers must keep the exact rating.
        wanted = max(value for value, _ in requested.current)
        higher = []
        for entry in groups.candidates(None, "", series, attributes("switch")):
            ratings = [value for value, _ in entry.fields.current if value >= wanted]
            if entry.fields.kind == "switch" and ratings:
                higher.append((min(ratings), entry))
        if higher:
            lowest = min(rating for rating, _ in higher)
            return [(entry, ["Same series"], [f"No {wanted:g}A in {item.series}; this one is rated {lowest:g}A"],
                     "semantic") for rating, entry in higher if rating == lowest]
    found = []
    for entry in groups.candidates(None, "", "", requested):
        result = _evaluate(item, requested, terms, "", raw_specs, entry)
        if result and not result[1]:
            found.append((entry, [], [f"Not available in {item.series}; this is from another series"], result[2]))
    return found


def _match_item(item, groups, use_defaults=False):
    requested = attributes(item.description, item.specs)
    terms = (set() if item.reference and item.reference.casefold() == item.description.casefold()
             else description_words(item.description, requested.kind))
    series = series_key(item.series or next((v for k, v in item.specs.items()
                                             if normalized(k) in {"series", "range"}), ""))
    brand = normalized(item.manufacturer or "")
    raw_specs = []
    for key, value in item.specs.items():
        if normalized(key) not in {"series", "range"}:
            typed = attributes("", {key: value})
            if not any(getattr(typed, field) for field in FILTERS):
                raw_specs.append((key, value))
    has_criteria = bool(item.reference or requested.kind or terms or any(
        getattr(requested, field) for field in FILTERS
    ))
    pool = groups.candidates(item.reference, brand, series, requested) if has_criteria else ()
    qualified = []
    for entry in pool:
        evaluated = _evaluate(item, requested, terms, series, raw_specs, entry)
        if evaluated is not None:
            reasons, missing, match_type = evaluated
            qualified.append((entry, reasons, missing, match_type))

    qualified.sort(key=lambda result: (len(result[2]), result[0].product.reference.casefold(),
                                      str(result[0].product.id)))
    if not qualified:
        qualified = sorted(_alternatives(item, requested, terms, series, raw_specs, groups),
                           key=lambda result: result[0].product.reference.casefold())
    assumed = []
    full = [result for result in qualified if not result[2]]
    if use_defaults and series and len(full) > 1:
        options, assumed = defaults.narrow(item, requested, full)
        if assumed:
            note = [f"Assumed {value}" for value in assumed]
            options = [(entry, reasons + note, missing, kind) for entry, reasons, missing, kind in options]
            chosen = {entry.product.id for entry, *_ in options}
            qualified = options + [r for r in qualified if r[0].product.id not in chosen and r[2]]

    trusted_quantity = item.quantity is not None and item.quantity > 0 and not item.issues
    has_requirements = bool(series or terms or item.specs or item.manufacturer or item.reference)
    base_only = item.reference and qualified and all(kind != "exact" for _, _, _, kind in qualified)
    status, selected_index = decide(
        [(kind, not missing) for _, _, missing, kind in qualified],
        has_requirements=trusted_quantity and has_requirements and not base_only,
    )
    selected = qualified[selected_index][0].product.id if selected_index is not None else None

    return ItemMatch(item=item, status=status, selected_product_id=selected, candidates=[
        Candidate(
            product=ProductOut.model_validate(entry.product),
            manufacturer=entry.manufacturer,
            score=round(len(reasons) / (len(reasons) + len(missing)), 4) if missing else 1.0,
            match_type=match_type,
            reasons=reasons,
            mismatches=missing,
        )
        for entry, reasons, missing, match_type in qualified[:_MAX_CANDIDATES]
    ])


def match_order(db: Session, order: ParsedOrder, *, use_defaults: bool = False) -> MatchedOrder:
    rows = ()
    code_only = all(item.reference for item in order.items)
    if order.items:
        query = (
            select(Product, Catalog.manufacturer_name, Catalog.catalog_name)
            .join(Catalog, Catalog.id == Product.catalog_id)
            .where(Catalog.deleted_at.is_(None), Product.verified.is_(True),
                   Product.mrp > 0, Product.reference.is_not(None), Product.reference != "")
        )
        if code_only:
            codes = {item.reference.casefold() for item in order.items if item.reference}
            query = query.where(or_(
                func.lower(Product.reference).in_(codes),
                func.lower(Product.specs["Base reference"].as_string()).in_(codes),
            ))
        rows = db.execute(query.order_by(Product.id))

    groups = CatalogGroups(rows, reuse=not code_only)
    results = [_match_item(item, groups, use_defaults) for item in order.items]
    questions = list(order.questions)
    for result in results:
        item = result.item
        assumed = [r for r in (result.candidates[0].reasons if result.candidates else []) if r.startswith("Assumed")]
        if result.status == "single" and assumed:
            questions.append(f"For '{item.description}': {', '.join(assumed).lower()}. Is that right?")
        if result.status == "none":
            scope = f" in the {item.series} series" if item.series else ""
            requested = attributes(item.description, item.specs)
            if requested.kind == "mcb" and requested.poles == {"tpn"}:
                questions.append(
                    f"No verified TPN (3P+N) MCB matches '{item.description}'{scope}. "
                    "Do you have a TPN product code, or did you mean a standard 4-pole MCB?"
                )
            else:
                questions.append(f"No verified product matches '{item.description}'{scope}. Do you have a product code or another series?")
        elif result.status == "partial":
            questions.append(f"Please confirm the missing catalog details for '{item.description}'.")
    return MatchedOrder(items=results, questions=questions, warnings=order.warnings)
