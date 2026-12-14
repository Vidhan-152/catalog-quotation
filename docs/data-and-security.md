# Data handling and repository boundaries

## What belongs in Git

The public repository should contain source code, migrations, tests, safe configuration templates, and documentation. The root `.gitignore` prevents common local state and catalog material from entering a commit.

| Excluded path or pattern | Reason |
| --- | --- |
| `.env`, `backend/.env`, `frontend/.env` | Local credentials, secrets, and private settings |
| `backend/storage/` | Uploaded PDFs, local Chroma collections, SQLite metadata, and runtime data |
| `backend/catalog.pdf` | Supplied catalog source document |
| `backend/catalog_data/` | Supplied product master workbook and related source data |
| `backend/catalog_extraction/`, `backend/extraction_report.txt` | Catalog-specific extraction and review exports |
| `backend/tests/unit/test_livia_order.py` | Regression cases contain catalog-specific product references, specifications, and prices |
| `.venv/`, `node_modules/`, `dist/`, caches | Reproducible dependencies, build output, and generated state |
| `.github/modernize/` | Local tooling/runtime state rather than repository source |

The checked-in `backend/.env.example` contains placeholders and local-safe defaults. Never replace placeholders with credentials. If a real credential has already been committed, removing it in a later commit does not make it secret again: rotate it and remove it from repository history as needed.

Before pushing, inspect the exact staged file list and scan it for accidental secrets or private data. `.gitignore` is a guardrail, not a secret scanner.

## Runtime data locations

- PostgreSQL stores catalog metadata, extracted candidate products, page text, and quotations.
- `UPLOAD_DIRECTORY` stores original catalog PDFs; its default is `backend/storage/uploads`.
- `CHROMA_PERSIST_DIRECTORY` stores local product and page vector indexes; its default is `backend/storage/chroma`.
- The frontend keeps selected preferences in versioned browser `localStorage`. The order workflow and quotation basket are in memory.

The source PDF and product master may contain copyrighted or commercially sensitive manufacturer data. Keep them in a controlled local environment unless you have permission to redistribute them. Search indexes and extraction exports can also reveal the source catalog, so treat them accordingly.

The application includes edition-specific import and repair code for a supported Schneider catalog. The matching source PDF and corrected product workbook are excluded. That edition-specific path expects the workbook at `backend/catalog_data/schneider-product-details-corrected.xlsx`; provision it locally only if you have permission to use it. Other catalog PDFs use the generic extraction path. The catalog-specific regression test file is excluded because its assertions disclose product data; use authorized local fixtures for those checks.

## Operational security boundaries

- The current API has no authentication or authorization. Run it only in a trusted development environment unless access controls and deployment security have been added.
- Keep PostgreSQL and Ollama bound to trusted interfaces; the supplied Compose file binds PostgreSQL to loopback.
- Use HTTPS and appropriate reverse-proxy limits, request logging, access controls, and backup policies for any network deployment.
- Use a unique random secret for each deployment. Do not reuse development credentials in production.
- Treat uploaded PDFs, order text, customer information, prices, generated quotations, and database backups as sensitive business data.
- Error responses are designed to avoid returning stack traces, SQL, local file paths, or secrets. Keep logs access-controlled because operational logs can still contain useful diagnostic context.
- PostgreSQL, PDF storage, and Chroma persistence require their own retention and backup policies. Chroma can be rebuilt from the database, but a missing source PDF cannot be reconstructed from its vector index.
