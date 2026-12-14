"""Pure helpers for checking a customer's requirements against a product.

No database and no language model here, so every rule is easy to test.
"""

import re

_PIECES = re.compile(r"\d+(?:\.\d+)?|[a-z]+|[^a-z\d\s]")
_UNIT_IN_KEY = re.compile(r"\(([^)]+)\)")


def haystack(full_name: str | None, reference: str | None, specs: dict) -> str:
    """All the text of a product that a requirement may be found in.

    Only values are included, never column titles: otherwise "NO" would match
    the title "No. of Contacts". Catalogs often print the unit in the title,
    e.g. {"Rating (A)": "25"}, so "25" is also added as "25 A".
    """
    parts = [full_name or "", reference or ""]
    for key, value in specs.items():
        value = str(value)
        parts.append(value)
        for unit in _UNIT_IN_KEY.findall(key):
            parts.append(f"{value} {unit}")
    return " ".join(parts).lower()


def has_value(text: str, value: str) -> bool:
    """True if `value` (like "6A" or "1.5 sq mm") appears in `text` as a whole value.

    "6A" must not match inside "16A", "0.6A" or "6AX"; spaces are optional ("6 A").
    """
    pieces = _PIECES.findall(value.lower())
    if not pieces:
        return False
    pattern = r"(?<![a-z\d.])" + r"\s*".join(re.escape(p) for p in pieces) + r"(?![a-z\d])"
    return re.search(pattern, text) is not None


def decide(candidates: list[tuple[str, bool]], has_requirements: bool) -> tuple[str, int | None]:
    """Decide what to tell the user about one requested item.

    `candidates` are (match_type, fully_matches) in display order.
    Returns (status, index of the pre-selected candidate or None):
      exact   one candidate matches the customer's product code and everything else asked
      single  exactly one candidate meets every stated requirement
      choose  several candidates meet the requirements (or nothing was specified): the user picks
      partial candidates exist but none meets every requirement: nothing is pre-selected
      none    nothing found
    """
    if not candidates:
        return "none", None
    full = [i for i, (_, ok) in enumerate(candidates) if ok]
    if len(full) == 1 and has_requirements:
        index = full[0]
        return ("exact" if candidates[index][0] == "exact" else "single"), index
    if full:
        return "choose", None
    return "partial", None