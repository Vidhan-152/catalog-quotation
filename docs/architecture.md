# Architecture

## Component view

```mermaid
flowchart TB
    U[User] --> FE[React / TypeScript browser app]
    FE -->|JSON and multipart HTTP| API[FastAPI routes]
    API --> S[Application services]
    S --> ORM[SQLAlchemy models and sessions]
    ORM --> PG[(PostgreSQL)]
    S --> ING[PDF and table ingestion]
    ING --> FS[(Local uploaded PDF files)]
    S --> MATCH[Product matching]
    MATCH --> PG
    S --> QUOTE[Quotation rules and Excel export]
    QUOTE --> PG
    API --> RAG[Search and indexing]
    RAG --> EMB[Sentence Transformers]
    EMB --> VDB[(ChromaDB persistent collections)]
    RAG --> VDB
    API --> PARSE[Order parser]
    PARSE -->|free-form prose| OLLAMA[Local Ollama endpoint]
```

`backend/app/main.py` creates the FastAPI application, middleware, exception handlers, and routers. Routers define HTTP contracts in `backend/app/api/routers/`. Business operations live under `backend/app/services/`, with separate packages for ingestion, matching, semantic search, LLM parsing, and quotation calculation/export.

The frontend is organized by application shell, typed API access, and user-facing features. React Query owns server data/cache behavior. Search scope, filters, and selected preferences can use versioned local storage; raw order text, customer data, uploaded files, and match results remain in memory according to the frontend documentation.

## Catalog ingestion and review

```mermaid
sequenceDiagram
    actor User
    participant UI as React UI
    participant API as FastAPI
    participant Service as Catalog service
    participant FS as Local file storage
    participant PDF as PDF/table readers
    participant DB as PostgreSQL

    User->>UI: Select PDF and catalog metadata
    UI->>API: POST /catalogs (multipart)
    API->>Service: Validate bytes, metadata, duplicate hash
    Service->>FS: Save PDF under generated catalog ID
    Service->>DB: Insert catalog record
    API-->>UI: 202 Accepted with catalog status
    API->>Service: Schedule process_catalog background task
    Service->>PDF: Extract pages and candidate products
    PDF-->>Service: Page text and product rows
    Service->>DB: Persist pages and products transactionally
    UI->>API: GET catalog and product pages
    User->>UI: Correct fields and verify records
    UI->>API: PATCH product / POST verify
    API->>DB: Persist reviewed state
```

The upload endpoint stores the document before scheduling extraction and returns an accepted response. Processing state and errors are represented on the catalog. Extraction candidates require human review; bulk clean verification exists, but product quality depends on the source document and parser output. Indexing is a separate explicit action after review.

## Search and matching

`POST /catalogs/{catalog_id}/index` rebuilds a catalog's Chroma entries. Verified product documents include manufacturer, normalized product description, specifications, and reference. They do not contain prices. Catalog pages are chunked into passages and stored with catalog and page metadata. Embeddings are produced by the configured Sentence Transformers model.

Search routes apply catalog/manufacturer filters and retrieval thresholds to Chroma results. Product hits are joined back to current database products so current verification and price data remain authoritative. Page hits preserve page provenance. Chroma persistence is local under `backend/storage/` by default and is rebuildable from PostgreSQL page text and verified products.

Order parsing and matching are distinct steps. Structured lists may be recognized directly; otherwise the backend asks the configured local Ollama model for structured output. Python validates source spans and extracted item fields. Matching uses catalog data and explicit requirements, and reports candidates for user resolution where information is missing or more than one product qualifies.

## Quotations

Quotation endpoints call the quotation service for draft creation, edits, line changes, confirmation, and Excel download. A quotation line keeps a snapshot of the selected product details used for the quote. Arithmetic uses `Decimal` and the same documented rounding rules for returned totals and the generated workbook. The service rejects writes after confirmation.

## Persistence and process boundaries

| Data | Store | Source of truth |
| --- | --- | --- |
| Catalog metadata, extraction products, page text, quotations | PostgreSQL | Relational database and Alembic schema |
| Uploaded source PDFs | Local filesystem by default | `UPLOAD_DIRECTORY` |
| Semantic product/page vectors | Local Chroma persistence by default | Rebuildable from PostgreSQL records |
| Browser preferences | Browser `localStorage` | Per-browser convenience state |
| In-flight order parsing and quote basket | Browser memory | Current UI session |

The catalog processor is a FastAPI in-process background task. A process restart can interrupt work; for deployments requiring durable jobs, retries, or independent worker scaling, move ingestion to a persistent queue/worker architecture. The app uses synchronous SQLAlchemy database sessions.
