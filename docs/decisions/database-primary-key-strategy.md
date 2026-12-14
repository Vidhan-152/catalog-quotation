
# ADR: Database primary key strategy

- **Status:** Accepted
- **Decision owners:** Backend maintainers
- **Scope:** Primary keys and foreign keys for persisted application records

## Context

The API exposes identifiers for catalogs, products, and quotations. Those identifiers appear in URLs, request bodies, and frontend state. The order parser is currently a request/response workflow; there is no persisted `orders` table. Quotation lines refer to a product when it remains available, but also keep their own product details for historical continuity.

The ID type affects API contracts, foreign-key compatibility, database indexes, and whether clients can guess neighboring IDs. An ID is only an identifier: it does not prove that the caller is allowed to read or change a record.

## Decision

Persisted resource records use application-generated UUIDv4 primary keys through `IdMixin` and SQLAlchemy's `Uuid(as_uuid=True)`. Foreign keys to those records use compatible UUID columns. Integer identity keys are reserved for internal tables whose IDs are not public resource identifiers; the current main resource tables do not use them.

## Alternatives and tradeoffs

### Sequential integer IDs

They produce compact indexes and are easy to inspect. They also expose ordering and approximate record counts when used in public URLs, and require coordinating ID allocation with the database. An integer ID would still need authorization checks.

### UUIDv7 or another ordered identifier

Time-ordered identifiers can improve index locality while preserving opaque-looking IDs. The current models and migrations use UUIDv4, so changing the generation strategy would require compatibility review and a clear database/library policy.

## Consequences

- IDs can be generated before insert and are suitable for API references across services.
- UUID indexes and foreign keys take more space than integer equivalents; UUIDv4 also has weaker insertion locality in a B-tree.
- Foreign-key column types must remain consistent across migrations and models.
- UUIDs are not an access-control mechanism. The current API has no authentication or ownership enforcement.
- Human-facing quotation numbers are separate from UUIDs. They use a database identity sequence and a formatted `Q-` number.

## Implementation references

- `backend/app/db/base.py` — `IdMixin` and UUID mapping.
- `backend/app/models/catalog.py`, `product.py`, and `quotation.py` — resource keys and relations.
- `backend/app/models/quotation.py` — sequence-backed quotation number and nullable product link for quotation snapshots.
- `backend/alembic/versions/` — persisted key types and constraints.

## Revisit when

Large write volumes make UUIDv4 index locality measurable, internal event/audit tables are introduced, or authentication and tenant ownership are added. Any ID migration must account for API clients, stored browser IDs, and all foreign keys.
