# Architecture decision records

These records explain the design rules the code currently follows, why they matter, the tradeoffs they create, and where to find the implementation. They are reconstructed from the working system and its existing notes. Where there is no record of a historical discussion, “Alternatives” describes the tradeoffs of plausible choices; it does not claim that a formal review happened at the time.

The records describe the current implementation, including limits that should be addressed before a public or multi-user deployment. A decision is not proof that a feature is production-ready.

## Application structure and data

| Decision | Status | Governs |
| --- | --- | --- |
| [Modular monolith and runtime boundaries](architecture-and-runtime-boundaries.md) | Accepted (current implementation) | React SPA, FastAPI process, PostgreSQL, local files, Chroma, Ollama, and background work |
| [Database schema evolution](database-schema-evolution.md) | Accepted (current implementation) | SQLAlchemy models, Alembic migrations, PostgreSQL constraints, and migration review |
| [Primary key strategy](database-primary-key-strategy.md) | Accepted | UUID resource identifiers and internal identity keys |
| [Timestamp management](database-timestamp-management.md) | Accepted | Creation and update timestamps and their database/ORM behavior |
| [Repository data boundary](repository-data-boundary.md) | Accepted | What is source, what is local/private data, and what Git must exclude |

## Catalog ingestion, search, and order matching

| Decision | Status | Governs |
| --- | --- | --- |
| [Catalog upload, processing, and review](catalog-processing-and-review.md) | Accepted (current implementation) | PDF identity, extraction state, human verification, and index publication |
| [Edition-specific catalog master data](catalog-master-data.md) | Accepted (current implementation) | Curated workbook use, source provenance, and catalog-specific input handling |
| [Search index and source of truth](search-index-and-source-of-truth.md) | Accepted (current implementation) | Chroma collections, embeddings, exact/typed search, and PostgreSQL authority |
| [Order parsing and match safety](order-parsing-and-match-safety.md) | Accepted (current implementation) | Rule-based parsing, Ollama fallback, evidence checks, candidate confidence, and user choice |

## API, UI, and quotation behavior

| Decision | Status | Governs |
| --- | --- | --- |
| [Error response contract](error-response-contract.md) | Accepted | API error envelope, request IDs, safe messages, and client handling |
| [Service validation boundary](service-validation-boundary.md) | Accepted | Request validation versus extracted-data and internal validation failures |
| [Frontend state and API access](frontend-state-and-api-access.md) | Accepted (current implementation) | Typed API client, query caching, retries, local preferences, and in-memory workflows |
| [Quotation snapshots and calculation](quotation-snapshots-and-calculation.md) | Accepted (current implementation) | Price snapshots, draft/confirmed transitions, GST, discount, rounding, and Excel parity |

## How to use and change these records

- Read the related decision before changing a cross-cutting contract or data boundary.
- Keep the decision, its code references, and tests aligned when behavior changes.
- If the choice changes, update the existing record and state the new status; do not leave contradictory “accepted” records.
- Add a new record for a durable choice that affects multiple modules, persistence, externally visible behavior, or operational responsibilities.
- Keep feature usage and setup instructions in the root README or `docs/`; keep this directory focused on the reason for a design rule and the consequences of changing it.

These documents describe the system as checked in. For a high-risk change, confirm the referenced implementation and migrations still match the record before relying on it.
