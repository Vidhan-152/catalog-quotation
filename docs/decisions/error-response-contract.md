
# ADR: Error response contract

- **Status:** Accepted
- **Decision owners:** Backend and frontend maintainers
- **Scope:** HTTP error payloads, request correlation, and user-facing client behavior

## Context

The browser calls a typed FastAPI client. Without one stable error shape, each screen would need to understand FastAPI validation bodies, domain exceptions, and generic HTTP responses separately. Errors also need to help operators correlate a report with server logs without returning SQL, local paths, stack traces, rejected input, or business data.

## Decision

All API errors use the envelope:

```json
{
  "error": {
    "code": "product_not_found",
    "message": "Product was not found",
    "details": null,
    "request_id": "..."
  }
}
```

The request ID is also returned in `X-Request-ID`. The middleware accepts a printable incoming ID within its length limit, or creates a UUID when the header is missing or invalid. Error codes are stable machine identifiers; messages are safe display text; optional details are structured and constrained to the error case.

FastAPI request-shape failures use `request_validation_failed`. Application and business-rule failures use domain `AppError` subclasses such as `validation_failed`, `not_found`, and `conflict`. Unexpected failures return a generic 500 response and are logged server-side with the request ID. Rejected request values are omitted from validation details. Monetary `Decimal` values included in details must serialize as strings, not floats.

## Alternatives and tradeoffs

- **Expose framework exceptions directly:** Less handler code, but couples clients to framework details and may leak implementation information.
- **Return only an HTTP status:** Minimal contract, but gives users and operators too little context.
- **Return arbitrary exception text:** Convenient during development, unsafe as an external contract.

The envelope adds a small amount of handler and client code in exchange for consistent display, stable client branching, and safer diagnostics.

## Consequences

- The frontend can distinguish validation, conflict, not-found, network, and server failures consistently.
- `ApiError.uncertain` marks network/5xx mutation outcomes where the client cannot know if a write completed; mutations are not automatically retried.
- A request ID is diagnostic only; it is not a user identity, secret, or authorization token.
- Avoid putting raw order text, customer details, product prices, or rejected values into error messages and logs. Server logs require access controls too.
- New exception handlers must preserve the envelope, request ID header, safe message rules, and HTTP status semantics.

## Implementation references

- `backend/app/api/middleware.py` — request ID propagation.
- `backend/app/core/errors.py` — exception types and response handlers.
- `frontend/src/api/client.ts` — `ApiError`, envelope parsing, and uncertain mutations.
- `docs/decisions/service-validation-boundary.md` — distinction between request and internal validation.

## Revisit when

The API adds authentication-specific error behavior, a public machine-to-machine client, or a versioned error schema. Preserve compatibility or version the contract rather than changing payload fields implicitly.
