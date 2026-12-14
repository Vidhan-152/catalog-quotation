# ADR: Edition-specific catalog master data

- **Status:** Accepted (current implementation)
- **Decision owners:** Catalog ingestion maintainers
- **Scope:** Curated spreadsheet data used for one known catalog edition

## Context

PDF readers can lose table geometry, merge variant rows, or misassign a price and reference. For a known edition where a corrected and reviewed product master exists, re-deriving every row from PDF text would discard that correction work. The workbook also contains commercially useful data and is not appropriate to publish with this source repository.

## Decision

The application identifies the supported PDF edition by its SHA-256 digest. For that exact digest, `catalog_document.catalog_pages` reads the catalog's curated workbook, validates its required columns and row values, merges repeated references only when prices and key variant specifications agree, preserves page/source provenance, and associates workbook rows with page text. The workbook is an explicit input to that edition-specific path, stored locally at `backend/catalog_data/schneider-product-details-corrected.xlsx`.

Other PDF digests use the generic PDF page/table extraction path. Do not apply the curated rows to a different edition by manufacturer name alone: prices, codes, page numbers, and variants can change between editions.

## Alternatives and tradeoffs

- **Always parse PDFs:** No separate master asset to provision, but loses human corrections and can reduce reliability for a known complex edition.
- **Use the workbook for every catalog from the same manufacturer:** Unsafe because row identity and values are edition-specific.
- **Publish the workbook alongside source:** Easiest clone experience, but redistributes commercial product/pricing data and its corrections.
- **Treat the workbook as optional and silently fall back for the same digest:** Avoids a missing-file error but could downgrade a deliberately curated import without telling the operator. Current code requires the workbook for the recognized edition.

## Consequences and limits

- A clone does not include the matching catalog PDF or master workbook. Operators must provide the workbook locally and have permission to use it if they import that exact edition.
- Without the workbook, the recognized-edition path fails rather than silently switching to a different parser. Other PDFs use generic extraction.
- The workbook loader rejects missing columns, duplicate headings, malformed references, invalid prices/statuses, and conflicting repeated reference data. Correct a source workbook deliberately; do not weaken these checks to make malformed rows pass.
- Workbook rows still enter as unverified candidates. A curated master does not bypass the application's product review/verification gate.
- The importer uses page numbers and the PDF digest as edition-specific coupling. A new edition needs a reviewed mapping and regression data before being added to this path.
- Catalog-specific workbook assertions are kept out of the public repository when they expose product/pricing data; use authorized private fixtures for those checks.

## Implementation references

- `backend/app/ingestion/livia.py` — supported-edition digest and edition-specific page handling.
- `backend/app/services/catalog_service.py` — selects the path using the uploaded file digest.
- `backend/app/ingestion/catalog_document.py` — workbook versus generic PDF dispatch and source-page association.
- `backend/app/ingestion/catalog_workbook.py` — workbook schema validation and row reconciliation.
- `docs/decisions/repository-data-boundary.md` — asset exclusion policy.

## Revisit when

The workbook may be redistributed under an explicit license, edition updates need a formal master-data release process, or a generic parser reaches the required accuracy. Preserve provenance and human verification if the input source changes.
