"""Small pure rules for quotations: GSTIN format, supply type, product description."""

import re

GSTIN_PATTERN = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][A-Z\d]Z[A-Z\d]$")


def valid_gstin(value: str | None) -> bool:
    """Checks the format only. It does not prove the number is registered."""
    return bool(value) and GSTIN_PATTERN.fullmatch(value) is not None


def derive_intra_state(company_gstin: str | None, customer_gstin: str | None) -> bool | None:
    """True for intra-state, False for inter-state, None if it cannot be decided.

    The first two digits of a GSTIN are the state code. Both numbers must be valid.
    """
    if valid_gstin(company_gstin) and valid_gstin(customer_gstin):
        return company_gstin[:2] == customer_gstin[:2]
    return None


def describe_product(full_name: str | None, reference: str | None, specs: dict) -> str:
    """The product text printed on the quotation: name, then the specs in brackets."""
    name = (full_name or "").strip() or (reference or "").strip()
    details = "; ".join(f"{key}: {value}" for key, value in specs.items())
    if name and details:
        return f"{name} ({details})"
    return name or details