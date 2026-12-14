# ADR: Modular monolith and runtime boundaries

- **Status:** Accepted (current implementation)
- **Decision owners:** Project maintainers
- **Scope:** Application packaging, service boundaries, and runtime dependencies

## Context

The product has one browser UI and one API. Its workflows span PDF parsing, product review, search, order interpretation, and quotation generation, but there is no need in the current code for independently deployed business services. The project needs a clear place for each concern while keeping local development straightforward.

## Decision

Keep one modular backend application and one frontend application. The frontend is a React/TypeScript single-page app. FastAPI owns the HTTP contract and delegates domain work to modules for ingestion, matching, semantic search, quotations, and persistence. SQLAlchemy sessions are synchronous and scoped to a request or a separately created background-task session.

PostgreSQL is the durable relational store. Uploaded PDFs use a configurable local filesystem path by default. ChromaDB is a local, rebuildable semantic index. Ollama is an optional configured local HTTP dependency for free-form order parsing. Sentence Transformers supplies embeddings. The frontend reaches the API under `/api`; Vite strips that prefix in development, and a production reverse proxy is expected to do the equivalent.

## Alternatives and tradeoffs

- **Microservices by domain:** Independent scaling and deployability, but require service-to-service contracts, distributed operations, and more failure modes than this project currently needs.
- **One unstructured application module:** Fewer directories, but weak boundaries between HTTP, business rules, extraction, and persistence.
- **A durable worker service from the start:** Better recovery and independent scaling, but adds infrastructure. Current catalog processing uses FastAPI in-process background tasks.
- **Managed object storage/vector database:** Better shared deployment and operations, but requires external credentials and services. Current storage is intentionally local and configurable.

## Consequences

- A single developer can run the main system with PostgreSQL and the two app processes; Ollama is only needed for prose parsing, while embeddings require the configured model.
- The API process is also a job runner. A restart can interrupt catalog extraction, and concurrent replicas do not provide a durable queue or distributed lock strategy for all background work.
- Local upload and Chroma directories must be backed up or rebuilt as appropriate; they are not included in source control.
- A single deployment boundary makes shared Python models and transactions simpler, but backend modules should avoid importing route/UI concerns into domain logic.
- There is no authentication or authorization layer. The current boundary is suitable for trusted local use only.

## Implementation references

- `backend/app/main.py` — FastAPI assembly, CORS, middleware, and router registration.
- `backend/app/api/routers/` and `backend/app/services/` — HTTP/domain split.
- `backend/app/db/session.py` — synchronous session factory and transaction ownership.
- `backend/app/services/catalog_service.py` — in-process catalog background processing.
- `backend/app/core/config.py` — database, file, Chroma, embedding, and Ollama settings.
- `frontend/src/` and `frontend/vite.config.ts` — SPA and development proxy.
- `docker-compose.yml` — local PostgreSQL only.

## Revisit when

Catalog jobs need reliable retry/recovery, uploads must be shared across API replicas, search load needs independent scaling, or the application gains authenticated multi-user access. Make that change around explicit contracts and operational requirements rather than splitting modules solely by directory name.
