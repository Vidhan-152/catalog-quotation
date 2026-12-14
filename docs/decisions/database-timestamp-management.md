
# ADR: Timestamp management

- **Status:** Accepted
- **Decision owners:** Backend maintainers
- **Scope:** `created_at` and `updated_at` fields on SQLAlchemy records

## Context

Catalogs, products, catalog pages, quotations, and quotation lines inherit common timestamp fields. Initial timestamps should exist even if a row is inserted outside the normal Python object-construction path. Update timestamps should change when application code edits a row.

The application currently uses synchronous SQLAlchemy sessions. PostgreSQL is the runtime database, while SQLite is used in portions of the test suite. The timestamps are operational metadata; they do not currently provide a complete audit history.

## Decision

`TimestampMixin` declares timezone-aware `DateTime` columns. Both columns get a database `now()` server default at insert. SQLAlchemy supplies `onupdate=func.now()` for ORM-generated updates to `updated_at`. Services that need server-generated or computed values refresh the row where required.

## Alternatives and tradeoffs

- **Application-only timestamps:** Simple, but inserts from scripts or another writer can omit values or use inconsistent clocks.
- **Database triggers for all updates:** Covers raw SQL writers, but adds database-specific behavior that must be migrated, tested, and understood alongside ORM behavior.
- **Audit/event tables:** Preserve every prior change, but are a different requirement from “last changed at” and are not currently implemented.

The current mix of server defaults and ORM-managed updates gives reliable initial values with modest schema complexity. It does not claim to cover every possible writer.

## Consequences and limits

- Timestamp columns are timezone-aware and inserts receive values from the database.
- ORM update statements refresh `updated_at` through SQLAlchemy's column behavior.
- Raw SQL, bulk updates, or an external database client can change a row without changing `updated_at`.
- In PostgreSQL, `now()` denotes transaction start time; multiple updates in one transaction can share a timestamp.
- Timestamps do not identify who changed a record and do not preserve old field values.
- If sessions become asynchronous or writes move to workers using raw SQL, server-generated value refresh behavior must be reviewed.

## Implementation references

- `backend/app/db/base.py` — `TimestampMixin`.
- `backend/app/db/session.py` — session factory and explicit service transaction policy.
- `backend/app/services/` — commits and explicit refreshes after writes.

## Revisit when

Every writer must maintain `updated_at`, compliance needs a change history, or timestamp values become part of externally relied-on ordering/consistency guarantees. A trigger or audit mechanism should be a deliberate migration, not an incidental model change.
