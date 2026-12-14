from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO

import pdfplumber

@dataclass(frozen=True)
class Word:
    text: str
    x0: float
    x1: float
    top: float
    size: float

@dataclass(frozen=True)
class Page:
    page_number: int
    text: str
    words: list[Word]
    headers: list = field(default_factory=list)
    rules: list = field(default_factory=list)


def visible_livia_page(page):
    # The supported PDF's hidden 2024 form starts at character 2399.
    visible_chars = {id(char) for char in page.chars[:2399]}
    return page.filter(lambda obj: obj["object_type"] != "char" or id(obj) in visible_chars)


def read_pages(source: str | Path | BinaryIO, *, clean_livia: bool = False, page_numbers: list[int] | None = None,
               text_only: bool = False) -> list[Page]:
    from app.ingestion.table_geometry import read_geometry

    result = []
    with pdfplumber.open(source, pages=page_numbers) as pdf:
        for original in pdf.pages:
            page = visible_livia_page(original) if clean_livia and original.page_number == 49 else original
            if text_only:
                result.append(Page(page.page_number, page.extract_text() or "", []))
                original.close()
                continue
            words = [
                Word(**{key: item[key] for key in ("text", "x0", "x1", "top", "size")})
                for item in page.extract_words(extra_attrs=["size"])
            ]
            headers, rules = read_geometry(page) if page.page_number != 49 or not clean_livia else ([], [])
            result.append(Page(page.page_number, page.extract_text() or "", words, headers, rules))
            original.close()

    return result