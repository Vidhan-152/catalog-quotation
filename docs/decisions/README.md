# Architecture decision records

Accepted decisions that constrain implementation behavior:

| Decision | Summary |
| --- | --- |
| [Primary key strategy](database-primary-key-strategy.md) | UUIDv4 identifiers for externally visible resources; integer identities for internal-only records |
| [Timestamp management](database-timestamp-management.md) | Timezone-aware timestamps with database defaults and ORM-managed update times |
| [Error response contract](error-response-contract.md) | Stable error envelope, safe messages, request IDs, and decimal serialization |
| [Service validation boundary](service-validation-boundary.md) | Handle extracted-data validation explicitly at the service boundary |

When changing an accepted decision, update the relevant record with its new status and consequences, and add a record for significant cross-cutting choices.
