# ADR: Catalog upload, processing, and review

- **Status:** Accepted (current implementation)
- **Decision owners:** Backend maintainers and catalog reviewers
- **Scope:** Upload identity, extraction lifecycle, verification, and search publication

## Context

PDF table extraction is imperfect. A plausible-looking product row can still have an incorrect reference, price, rating, or page association. Search and quotations must not treat parser output as approved commercial data. Uploads also need duplicate handling under concurrent requests, and a failed reprocessing attempt should not leave a half-written set of products.

## Decision

Treat an uploaded PDF as a versioned source document. The upload service checks the size limit, PDF signature, and non-empty catalog identity fields; normalizes metadata whitespace; computes a SHA-256 fingerprint; writes the PDF to a generated-ID path; then persists the catalog. Partial unique indexes reject a duplicate active PDF fingerprint or normalized manufacturer/catalog/version identity, including races between concurrent uploads. The service removes the just-written file if the database insert fails.

Process the PDF in a separate FastAPI in-process background task with its own SQLAlchemy session. Persist page text and candidate product rows to PostgreSQL. Product rows begin unverified. A reviewer can edit and verify a product; any edit clears verification. A verified row must have a reference and a positive price. Bulk approval is limited to unflagged rows with a reference and positive price. Indexing is explicit and follows review.

The catalog model defines uploaded, processing, extracting, validating, indexed, and failed states. The current processor sets uploaded on creation, then processing, followed by validating on success or failed on error; it does not currently publish detailed extraction progress. Product/page replacement occurs inside a nested database transaction so a failed replacement does not commit a partial new extraction.

## Alternatives and tradeoffs

- **Trust extraction and index immediately:** Less reviewer work, but extraction errors could become quoteable prices or specifications.
- **Make every row require manual verification:** Stronger review but high effort even for clearly parsed rows. The current bulk action allows selective approval of rows that pass basic completeness checks; this is still a human action.
- **Use PDF bytes as the only duplicate rule:** Detects identical files regardless of names, while the version uniqueness rule also catches differently encoded/repacked files declared as the same version. Both rules are retained.
- **Run extraction inline in the request:** Simpler lifecycle, but large PDFs would hold the HTTP request open.
- **Durable task queue:** More reliable across restarts, but requires additional infrastructure; current background tasks can be interrupted by process exit.

## Consequences and limits

- `verified` means a reviewer-approved row satisfying the code's minimum checks; it is not a guarantee of legal or commercial correctness.
- Reference and positive-price checks do not prove a description or each specification is correct. Review UI and catalog quality remain important.
- Upload file storage and PostgreSQL cannot participate in one atomic transaction. The service compensates for insert failure by deleting the file; operators should monitor orphaned files if the process fails between filesystem and database operations.
- A process restart may leave a catalog in `processing`. There is no durable job recovery/retry mechanism in the current service.
- Archiving a catalog hides it from active API queries; database source records and quote snapshots have separate lifecycle behavior.
- A reindex is required after product edits/verification if users need updated semantic product vectors.

## Implementation references

- `backend/app/api/routers/catalogs.py` — upload endpoint and processing schedule.
- `backend/app/services/catalog_service.py` — validation, duplicate handling, background extraction transaction, review mutation.
- `backend/app/services/product_service.py` — edit, single verification, and bulk verification rules.
- `backend/app/storage/file_store.py` — generated local PDF paths.
- `backend/app/models/catalog.py` — statuses and active uniqueness constraints.
- `backend/app/rag/indexer.py` — publication of verified products.

## Revisit when

The system is deployed with multiple API replicas, catalog processing must survive restarts, a reviewer identity/audit trail is required, or catalog import volume makes bulk approval unsafe. Those changes require durable job state, shared object storage, authorization, and/or explicit review history.
