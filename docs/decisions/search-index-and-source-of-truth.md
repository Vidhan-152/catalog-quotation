# ADR: Search index and source of truth

- **Status:** Accepted (current implementation)
- **Decision owners:** Backend maintainers
- **Scope:** Product search, page passage search, embeddings, and Chroma persistence

## Context

Product records need exact reference lookup, explicit electrical/specification filtering, and approximate natural-language discovery. Catalog pages also contain notes and feature text that is not represented by product rows. Embedding search is useful for candidate retrieval, but it must not make the current database price or verification state stale.

## Decision

Keep PostgreSQL authoritative for catalog state, product data, prices, review/verification, and page text. Use ChromaDB as a derived local index with separate `products` and `pages` collections. An explicit index operation replaces the vectors for a catalog from the current database state.

Index only verified products. Product embedding text is composed from manufacturer, product name, specifications, and reference; it intentionally omits price and tax. Split catalog page text into bounded line-aware passages and keep catalog/page provenance in metadata. Apply catalog/manufacturer filters in Chroma metadata. Use the configured Sentence Transformers model to create vectors and record its name beside the persistent index; refuse to compare/query vectors when the configured model differs from the stored marker.

Product retrieval combines exact code lookup and specification-aware deterministic filtering with semantic candidates. Chroma returns candidates, not authority: load each product from PostgreSQL and discard missing, inactive, or unverified rows before returning it. Page results are textual evidence with a source page, not a pricing source.

## Alternatives and tradeoffs

- **PostgreSQL full-text/trigram search only:** Fewer stores and easier transactional consistency, but does not provide the same semantic similarity behavior.
- **Vector database as the product record store:** Convenient for retrieval, but poor authority for price, review, relational constraints, and current product state.
- **One collection for products and page text:** Fewer collections, but mixes ranking, metadata, result meaning, and trust rules for different document types.
- **Automatically update vectors on every product edit:** Fresher results, but adds vector operations to transactional review paths and still cannot make PostgreSQL and Chroma commit atomically. The current explicit rebuild is operationally visible and rebuildable.

## Consequences and limits

- Chroma can lag behind PostgreSQL until reindexing; stale results are filtered by current product visibility and verification but may omit newly eligible products.
- A vector index can be recreated from PostgreSQL products/page text, though the original PDF is still needed for source re-import and audit.
- Changing the embedding model requires rebuilding the local index; mixing vector spaces is rejected.
- Semantic similarity scores are ranking evidence, not calibrated probabilities or product correctness guarantees.
- Product embeddings exclude prices so price changes do not require semantic re-embedding; API product output is read from PostgreSQL.
- Page search can return source text from proprietary catalogs. Access and deployment controls must protect results and vector files.

## Implementation references

- `backend/app/rag/indexer.py` — index eligibility, product text, passage chunking, and replacement.
- `backend/app/rag/embeddings.py` — configured local embedding model.
- `backend/app/rag/vector_store.py` — persistent Chroma collections, metadata filters, and model marker.
- `backend/app/rag/search.py` — exact, typed, and semantic product search; page search.
- `backend/app/services/catalog_service.py` and `backend/app/api/routers/search.py` — explicit indexing boundary.

## Revisit when

Multiple API replicas need shared index availability, incremental updates become necessary, product freshness requirements change, or vector size/latency requires a managed service. Preserve PostgreSQL authority and model-version isolation through any migration.
