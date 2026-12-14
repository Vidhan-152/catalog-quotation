# Catalog Quotation

Catalog Quotation is a local web application for turning manufacturer product catalogs into a reviewed product database, finding products from searches or written order lists, and preparing customer quotations with an Excel export.

The project has a React and TypeScript frontend, a FastAPI backend, PostgreSQL for application records, and a local Chroma index for semantic search. Order parsing can use a local Ollama model. The app is designed around review: extracted data is not automatically treated as verified product data, and matching does not silently choose among ambiguous products.

> **Repository data policy:** This repository contains application code and documentation. It intentionally excludes local credentials, uploaded PDFs, generated catalog exports, proprietary product workbooks, and runtime databases/vector indexes. Supply your own catalog data locally. See [Data handling and repository boundaries](docs/data-and-security.md).

## Contents

- [What the application does](#what-the-application-does)
- [Architecture](#architecture)
- [Catalog and quotation lifecycle](#catalog-and-quotation-lifecycle)
- [Project layout](#project-layout)
- [Requirements](#requirements)
- [Run locally](#run-locally)
- [Configuration](#configuration)
- [API overview](#api-overview)
- [Data model and search behavior](#data-model-and-search-behavior)
- [Tests and checks](#tests-and-checks)
- [Documentation map](#documentation-map)
- [Current boundaries](#current-boundaries)

## What the application does

1. Upload a manufacturer catalog PDF and extract page text and candidate products.
2. Review product descriptions, references, prices, and specifications; verify usable rows.
3. Build a search index from verified products and catalog page passages.
4. Search products or catalog text, or parse a written order and find candidate products.
5. Create and edit a draft quotation, calculate GST and discounts, confirm it, and download an Excel workbook.

## Architecture

```mermaid
flowchart LR
    Person[User]
    Browser[React + TypeScript\nVite frontend]
    API[FastAPI application\nrouters and services]
    DB[(PostgreSQL\nSQLAlchemy + Alembic)]
    Files[(Local file storage\nuploaded PDFs)]
    Chroma[(ChromaDB\nlocal vector index)]
    Embed[Sentence Transformers\nembeddings]
    Ollama[Ollama\nlocal order parser]

    Person --> Browser
    Browser -->|/api via development proxy\nor production reverse proxy| API
    API --> DB
    API --> Files
    API -->|index verified products\nand page passages| Embed
    Embed --> Chroma
    API -->|semantic retrieval| Chroma
    API -. prose order parsing .-> Ollama
```

The browser uses a typed API client and React Query hooks. FastAPI routes validate requests and delegate application rules to services. SQLAlchemy persists catalogs, products, page text, and quotations in PostgreSQL; Alembic manages schema changes. PDF uploads and Chroma's persistent index are local runtime data, not source files.

The parser has two paths. Recognized structured order lists can be parsed directly. Free-form prose uses the configured Ollama model; the backend validates the result before matching. Product matching and quotation totals are deterministic backend operations. The embedding model is used for semantic retrieval, not pricing.

## Catalog and quotation lifecycle

```mermaid
flowchart TD
    A[Upload PDF] --> B[Persist catalog metadata and PDF]
    B --> C[Background extraction]
    C --> D[Candidate products + page text in PostgreSQL]
    D --> E[Human review and verification]
    E --> F[Build or rebuild Chroma index]
    F --> G[Search catalog or products]
    G --> H[Parse order and show match candidates]
    H --> I[User selects products and quantities]
    I --> J[Draft quotation]
    J --> K[Edit lines, customer, terms, tax and discount]
    K --> L[Confirm quotation]
    L --> M[Download Excel]
```

PDF processing is scheduled as a FastAPI in-process background task. A deployment that needs durable retries or job recovery should move that work to a persistent worker queue. A catalog must be in a ready state before indexing. Only verified products are indexed as product documents; catalog page passages are indexed separately and may include text beyond product rows.

## Project layout

```text
catalog-quotation/
├── README.md
├── docker-compose.yml          # Local PostgreSQL service
├── docker/postgres/             # PostgreSQL initialization helper
├── docs/                        # Architecture, setup, data policy, decisions
├── backend/
│   ├── app/
│   │   ├── api/                 # FastAPI app, middleware, routers
│   │   ├── core/                # Settings, errors, logging
│   │   ├── db/                  # SQLAlchemy base and sessions
│   │   ├── ingestion/           # PDF/table parsing and normalization
│   │   ├── llm/                 # Order parsing and Ollama adapter
│   │   ├── matching/            # Requirement extraction and product matching
│   │   ├── models/ and schemas/ # Database entities and API contracts
│   │   ├── quotations/          # Totals and Excel generation
│   │   ├── rag/                 # Embeddings, indexing, vector search
│   │   ├── services/             # Catalog, product, quotation operations
│   │   └── storage/              # PDF file-store adapter
│   ├── alembic/                 # Database migrations
│   ├── tests/                   # Unit, integration, and end-to-end suites
│   ├── .env.example
│   └── pyproject.toml
└── frontend/
    ├── src/api/                 # Typed HTTP client and endpoint hooks
    ├── src/app/                 # Routes, shell, app state
    ├── src/features/            # Catalogs, products, search, orders, quotes
    └── src/lib/                 # Formatting, validation, browser preferences
```

## Requirements

- Python 3.10 or newer and [uv](https://docs.astral.sh/uv/)
- Node.js and npm (use a current LTS release)
- Docker Compose, or a separately managed PostgreSQL 16 database
- Ollama and a pulled model only when using the free-form prose parser

The backend dependency list includes PDF parsing, SQLAlchemy/PostgreSQL, ChromaDB, sentence-transformers, and FastAPI. First use of the embedding model may download model files; keep those in the local runtime/cache environment rather than committing them.

## Run locally

### 1. Start PostgreSQL

At the repository root, create a local `.env` file with the values Compose requires:

```dotenv
POSTGRES_DB=catalog_db
POSTGRES_USER=catalog_user
POSTGRES_PASSWORD=choose-a-local-password
```

Start the database:

```shell
docker compose up -d postgres
```

Compose binds PostgreSQL to `127.0.0.1` by default. The named volume persists local database data.

### 2. Configure and start the backend

From `backend/`, copy `.env.example` to `.env` and set a real local database URL and a random secret of at least 32 characters. The database URL must point to the PostgreSQL service above. Then run:

```shell
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

The API documentation is served at <http://127.0.0.1:8000/docs>.

### 3. Start the frontend

In another terminal:

```shell
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The Vite development server proxies `/api` requests to `http://127.0.0.1:8000` and removes the `/api` prefix. To change the target, set `VITE_API_PROXY_TARGET`; to change the browser API base, set `VITE_API_BASE`.

For production, serve the frontend build and configure a reverse proxy to forward `/api/` to FastAPI with the prefix stripped. The browser should still call the same origin. See [Local development and deployment](docs/development.md).

## Configuration

Backend configuration is loaded from `backend/.env` and environment variables. Start from [`backend/.env.example`](backend/.env.example); it contains placeholders only. Important settings include:

| Setting | Purpose |
| --- | --- |
| `DATABASE_URL` | PostgreSQL connection string |
| `SECRET_KEY` | Application secret; use a random secret and keep it out of Git |
| `LLM_PROVIDER`, `LLM_MODEL`, `OLLAMA_BASE_URL` | Local prose parsing through Ollama |
| `EMBEDDING_MODEL`, `CHROMA_PERSIST_DIRECTORY` | Semantic search model and local index location |
| `UPLOAD_DIRECTORY`, `MAX_UPLOAD_MB` | Local PDF storage and size limit |
| `CORS_ALLOWED_ORIGINS` | Browser origins allowed by FastAPI |
| `COMPANY_NAME`, `COMPANY_ADDRESS`, `COMPANY_GSTIN` | Seller details printed in quotations |
| `DEFAULT_GST_RATE`, `QUOTATION_VALID_DAYS`, `QUOTATION_TERMS` | Quotation defaults |

See the [configuration reference](docs/development.md#backend-configuration) for the full list and behavior.

## API overview

The API is grouped by resource; FastAPI's OpenAPI schema at `/openapi.json` is the detailed, generated contract.

| Area | Routes | Responsibility |
| --- | --- | --- |
| Catalogs | `/catalogs` | Upload, list, inspect, and review catalog imports |
| Products | `/products` | Read, edit, and verify extracted products |
| Search | `/search/products`, `/search/pages`; `/catalogs/{id}/index` | Search indexed products/passages and rebuild an index |
| Orders | `/orders/parse`, `/orders/match` | Parse text and find verified product candidates |
| Quotations | `/quotations` | Draft, edit, confirm, list, and export quotations |

Errors use a shared envelope with a stable code, safe message, optional structured details, and request ID. The request ID is also returned in `X-Request-ID`. See [error-response-contract](docs/decisions/error-response-contract.md).

## Data model and search behavior

```mermaid
erDiagram
    CATALOG ||--o{ PRODUCT : extracts
    CATALOG ||--o{ CATALOG_PAGE : contains
    QUOTATION ||--o{ QUOTATION_LINE : has
    PRODUCT o|--o{ QUOTATION_LINE : may_reference

    CATALOG {
        uuid id PK
        string manufacturer_name
        string catalog_name
        string version_label
        string status
        string file_hash
    }
    PRODUCT {
        uuid id PK
        uuid catalog_id FK
        string reference
        decimal mrp
        json specs
        boolean needs_review
        boolean verified
    }
    CATALOG_PAGE {
        uuid catalog_id FK
        integer page_number
        text text
    }
    QUOTATION {
        uuid id PK
        string status
        decimal discount_percent
        decimal grand_total
    }
    QUOTATION_LINE {
        uuid id PK
        uuid quotation_id FK
        uuid product_id FK
        string reference
        decimal quantity
        decimal unit_price
    }
```

Product and catalog search uses a local Chroma collection populated by the explicit index operation. Product documents are built from the manufacturer, product description, specifications, and reference; prices are deliberately omitted from embeddings. Product eligibility, current price, and verification status come from PostgreSQL. Page search returns passages with catalog/page provenance. Order matching first applies known identifiers and structured attributes against catalog products and only offers verified candidates; uncertain and ambiguous lines stay for user review.

Quotation arithmetic uses `Decimal` and half-up rounding. The backend computes line amounts, discounts, intra-state CGST/SGST or inter-state IGST, additional charges, round-off, and grand total. Quotation lines snapshot product description/reference/price details so later catalog edits do not silently rewrite an existing quote. Confirmed quotations become read-only through the service layer.

## Tests and checks

Run the backend suite from `backend/`:

```shell
uv run pytest -q
```

Integration tests use a separate test database; configure `TEST_DATABASE_URL` as documented in the [development guide](docs/development.md#tests). Do not point it at a database containing data you need.

Run frontend checks from `frontend/`:

```shell
npm run typecheck
npm test
npm run build
```

The frontend API contract test compares the client calls to the checked-in OpenAPI fixture. Regenerate or review that fixture when the backend API changes.

## Documentation map

- [Architecture and runtime flows](docs/architecture.md)
- [Local development, configuration, and deployment](docs/development.md)
- [Data handling and repository boundaries](docs/data-and-security.md)
- [Architecture decision records](docs/decisions/README.md)

## Current boundaries

- There is no authentication or authorization layer in the current API. Do not expose an instance to untrusted networks without adding and reviewing access controls.
- Catalog extraction is asynchronous from the HTTP response's perspective, but runs in the API process; it is not a durable job queue.
- PostgreSQL, uploaded PDFs, and Chroma persistence need independent backup and retention policies in any real deployment.
- Catalog input data is edition-specific. A product must be reviewed and verified before it can be selected for a quote.
