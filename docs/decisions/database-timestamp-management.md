
# ADR: Timestamp Management

- Status: Accepted
- Decision: Use database server defaults and SQLAlchemy-managed updates.

## Context

Application records need creation and update timestamps.
Timestamps should be timezone-aware and should have initial values
even when records are inserted outside the ORM.

## Decision

- created_at uses DateTime(timezone=True) and server_default=func.now().
- updated_at uses DateTime(timezone=True), server_default=func.now(),
  and onupdate=func.now().

The database provides initial timestamp values.
SQLAlchemy updates updated_at for ORM-generated UPDATE statements.

PostgreSQL now() represents the start of the current transaction.
Multiple updates within one transaction may therefore have the same
timestamp.

## Limitations

Raw SQL updates and manual changes made outside SQLAlchemy do not
automatically update updated_at.

A database trigger may be introduced later if all database writers
must maintain updated_at consistently.

The application currently uses synchronous SQLAlchemy sessions.
If asynchronous sessions are introduced, server-generated timestamp
refresh behavior must be reviewed. In particular, consider eager
defaults and explicit refreshes.

## Consequences

- Timestamps are timezone-aware.
- Inserts outside the ORM still receive initial timestamps.
- ORM updates maintain updated_at automatically.
- External database writers must manage updated_at themselves.
