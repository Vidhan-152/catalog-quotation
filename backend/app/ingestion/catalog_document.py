"""Read catalog records consistently across upload, repair, and offline export."""

from collections import defaultdict
from dataclasses import replace
import re

from app.ingestion.catalog_workbook import load_catalog_master
from app.ingestion.page_reader import read_pages
from app.ingestion.price_parser import parse_page


def _source_line(text: str, reference: str) -> str:
    code = re.compile(r"(?<![\w/-])" + re.escape(reference) + r"(?![\w/-])", re.I)
    lines = [line for line in text.splitlines() if code.search(line)]
    return max(lines, key=len, default="")


def catalog_pages(source, *, supported_edition: bool):
    if supported_edition:
        rows_by_page = defaultdict(list)
        for row in load_catalog_master().rows:
            rows_by_page[row.source_page].append(row)
        pages = read_pages(source, clean_livia=True, text_only=True)
        if rows_by_page.keys() - {page.page_number for page in pages}:
            raise ValueError("The workbook references a page that does not exist in the PDF")
        for page in pages:
            clean = replace(page, text=page.text.replace("\x00", ""))
            rows = [replace(row, source_text=_source_line(clean.text, row.reference))
                    for row in rows_by_page.get(clean.page_number, ())]
            yield clean, rows
        return

    for page in read_pages(source):
        clean = replace(page, text=page.text.replace("\x00", ""), words=[
            replace(word, text=word.text.replace("\x00", "")) if "\x00" in word.text else word
            for word in page.words if word.text.strip("\x00")
        ])
        yield clean, parse_page(clean)
