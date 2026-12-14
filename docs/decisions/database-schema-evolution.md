# ADR: Relational schema and migration workflow

- **Status:** Accepted (current implementation)
- **Decision owners:** Backend maintainers
- **Scope:** PostgreSQL schema, SQLAlchemy models, and Alembic migrations

## Context

Catalogs, products, page text, quotations, and quotation lines have relational identity and integrity requirements. Products belong to catalogs; quotation lines belong to a quotation and may point to a product. Search vectors are not the authoritative record for these entities. Schema changes must be reproducible when a developer or deployment creates a database from scratch.

## Decision

Use SQLAlchemy declarative models as the application's mapping and Alembic revisions as the ordered schema change history. Run `alembic upgrade head` against the configured database to create/update the schema. Autogeneration may propose a migration, but the generated revision must be reviewed and committed. PostgreSQL is the target runtime database. SQLite appears in selected unit tests and is not a substitute for validating PostgreSQL-specific migration behavior.

Use database constraints and indexes for invariants that must survive concurrent requests: unique active catalog fingerprints/versions, valid numeric ranges, referential integrity, and quotation numbering. Use PostgreSQL JSONB for flexible product specifications while keeping fields used for identity, price, review, and provenance in explicit columns. A persisted computed `full_name` is derived from product labels.

## Alternatives and tradeoffs

- **Create tables from ORM metadata at startup:** Convenient for prototypes, but does not provide a reviewed, ordered upgrade path for existing data.
- **Hand-written SQL only:** Precise, but duplicates mapping knowledge and makes schema state harder to discover in the ORM.
- **Trust autogeneration without review:** Fast for ordinary columns, but database tools do not infer all semantic changes or safely transform existing data.
- **Store all product fields in JSON:** Flexible, but weakens constraints and query clarity for fields that drive matching, verification, and pricing.

## Consequences and migration rules

- Model and migration edits are a pair. A code-only schema change can work on one developer database and fail on a clean installation.
- Review generated SQL and data migration behavior, especially when changing nullable fields, enums, check constraints, computed columns, or indexes.
- Alembic does not reliably detect all check-constraint changes; current model comments call out hand-written migration needs for catalog/quotation enums.
- Partial unique indexes and deferrable constraints are database-specific. Keep migrations and integration coverage aligned with PostgreSQL semantics.
- Do not edit an already-applied migration to represent a new state; add a forward revision.
- Keep historical quotation snapshots independent of future product catalog edits.

## Implementation references

- `backend/alembic/env.py` — loads all mapped models and compares types/defaults.
- `backend/alembic/versions/` — versioned schema history.
- `backend/app/db/base.py` — metadata and naming convention.
- `backend/app/models/` — relational model definitions and constraints.
- `backend/tests/integration/conftest.py` — isolated integration-test database setup.

## Revisit when

The application changes relational database, introduces tenant partitioning, moves high-volume flexible attributes into a different index, or requires online zero-downtime migrations. Re-evaluate migration ordering, locking, data backfills, and rollback limits for that deployment model.
