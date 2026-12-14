"""Read the visible LIVIA tables in the supplied Schneider Electric PDF edition."""

from bisect import bisect_right
from decimal import Decimal
from io import BytesIO
from pathlib import Path
import re

import pdfplumber

from app.ingestion.page_reader import Word, visible_livia_page
from app.ingestion.price_parser import ProductRow, _lines

CATALOG_HASH = bytes.fromhex("943a368530d60b59b93ea6853c39ad025366a48a53e1a0be9b4709ea1f4a3047")
PAGES = (49, 50)

_STANDARD_FINISHES = ("White", "Pristine Grey")
_SECTIONS = {
    "switches 10ax / 16ax", "switches 20a / 32a", "bell push", "sockets",
    "fan regulators & dimmers", "usb charger", "accessories", "mini mcb",
    "motor starter switch", "hotel series", "cover plates", "cover frame",
}


def _table(words, top, bottom, cuts, finishes, page_number):
    section = None
    for line in _lines([word for word in words if top <= word.top < bottom], 2):
        cells = [[] for _ in range(len(cuts) + 1)]
        for word in line:
            cells[bisect_right(cuts, word.x0)].append(word.text)
        name, *values = (" ".join(cell) for cell in cells)
        if not any(values) and name.casefold() in _SECTIONS:
            section = name
            continue
        if not name or not section:
            raise ValueError(f"Unexpected LIVIA table row on page {page_number}")
        source = " ".join(word.text for word in line)
        for finish, reference, amount in zip(finishes, values[::2], values[1::2]):
            if reference == amount == "-":
                continue
            if not re.fullmatch(r"P[A-Z\d]+(?:_[A-Z\d]+)*", reference):
                raise ValueError(f"Unreadable LIVIA reference on page {page_number}")
            if not amount.isdecimal() or int(amount) <= 0:
                raise ValueError(f"Unreadable LIVIA price on page {page_number}")
            specs = {"Finish": finish}
            if section.casefold() in {"cover plates", "cover frame"}:
                # The first size can describe a shared 1–2 module grid. Use the cover size.
                sizes = re.findall(r"\b(\d+)\s*m\b", name, re.I)
                if sizes:
                    specs["Modules"] = sizes[-1]
            yield ProductRow(reference, Decimal(amount), "LIVIA", section, name, specs,
                             page_number, source, False, None)


def read_livia_rows(source: str | Path | BytesIO) -> dict[int, list[ProductRow]]:
    """Read the three table layouts using coordinates for this exact PDF hash."""
    with pdfplumber.open(source) as pdf:
        page = visible_livia_page(pdf.pages[48]).crop((185, 207, 553, 762))
        words = [Word(**{key: w[key] for key in Word.__dataclass_fields__})
                 for w in page.extract_words(extra_attrs=["size"])]
        first = list(_table(words, 207, 762, (315, 397, 430, 510), _STANDARD_FINISHES, 49))

        page = pdf.pages[49].crop((172, 112, 542, 689))
        words = [Word(**{key: w[key] for key in Word.__dataclass_fields__})
                 for w in page.extract_words(extra_attrs=["size"])]
        second = list(_table(words, 112, 225, (310, 390, 425, 500), _STANDARD_FINISHES, 50))
        second += _table(words, 285, 453, (310, 390, 425, 500), _STANDARD_FINISHES, 50)
        second += _table(words, 515, 689, (289, 340, 365, 418, 445, 510),
                         ("Antique Bronze", "Frosted Silver", "Champagne Mist"), 50)
    rows = first + second
    if (len(first), len(second)) != (68, 65) or len({row.reference for row in rows}) != len(rows):
        raise ValueError("Unexpected product count or duplicate references in the LIVIA tables")
    return {49: first, 50: second}
