"""Usage: uv run python test_my_pdf.py catalog.pdf"""
import csv
import json
import sys
from hashlib import sha256
from pathlib import Path

from app.ingestion.catalog_document import catalog_pages
from app.ingestion.livia import CATALOG_HASH


def main(pdf: Path) -> None:
    with pdf.open("rb") as source:
        clean_livia = sha256(source.read()).digest() == CATALOG_HASH
    folder = pdf.with_name(pdf.stem + "_extraction")
    folder.mkdir(exist_ok=True)
    with (
        (folder / "products.jsonl").open("w", encoding="utf-8") as products,
        (folder / "review.jsonl").open("w", encoding="utf-8") as review,
        (folder / "page_text.jsonl").open("w", encoding="utf-8") as text_pages,
        (folder / "pages.csv").open("w", newline="", encoding="utf-8") as audit,
    ):
        writer = csv.writer(audit)
        writer.writerow(["page", "candidates", "flagged", "has_text"])
        for page, rows in catalog_pages(pdf, supported_edition=clean_livia):
            print(json.dumps({"page": page.page_number, "text": page.text}, ensure_ascii=False), file=text_pages)
            for row in rows:
                record = vars(row).copy()
                if row.mrp is not None:
                    record["mrp"] = str(row.mrp)
                record["verified"] = False
                target = review if row.needs_review else products
                print(json.dumps(record, ensure_ascii=False), file=target)
            writer.writerow([page.page_number, len(rows), sum(r.needs_review for r in rows),
                             bool(page.text)])
    print(f"Extraction written to {folder}")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "catalog.pdf"))