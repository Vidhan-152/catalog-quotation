
# ADR: Service validation boundary

- **Status:** Accepted
- **Decision owners:** Backend maintainers
- **Scope:** Pydantic validation for HTTP requests versus data created inside the application

## Context

FastAPI validates request bodies, path parameters, and query parameters before calling a route. The application also validates data it extracts from PDFs, receives from Ollama, loads from an edition-specific workbook, and constructs while executing service operations. Those are not all client mistakes: an unexpected internal `ValidationError` can signal a programming defect or a malformed source document.

Treating every Pydantic error as a 4xx response would make programming mistakes look like ordinary user input errors. Returning parser exceptions verbatim could expose source text or implementation details.

## Decision

FastAPI's `RequestValidationError` is handled globally as `request_validation_failed`. Pydantic `ValidationError` raised inside application services is not converted by a global catch-all. The service that understands the source and expected recovery must either:

1. Translate the failure into a safe domain `ValidationFailedError` with deliberately selected, structured details; or
2. Mark the affected extracted record for review and stop automatic acceptance.

Unexpected validation errors continue to the generic internal-error handler, where the safe response is returned and the failure is logged for operators.

## Alternatives and tradeoffs

- **One global Pydantic handler:** Simpler response handling, but can hide defects and lose the distinction between bad requests and corrupt internal data.
- **Let every exception escape to the generic 500 handler:** Preserves the defect signal, but gives the caller no actionable domain-level feedback for recoverable extraction errors.
- **Service-owned translation:** Requires explicit handling at each boundary, but keeps error meaning and data exposure specific to the operation.

## Consequences

- Request schema problems have a stable, client-correctable 422 contract.
- Workbook, PDF, and model output must be validated close to where their meaning is known.
- Only safe fields should be included in error details; source values may contain private catalog or customer data.
- If a new extraction step introduces Pydantic models, its code must decide whether a validation failure means review, a safe domain error, or a genuine internal defect.
- Do not add a global `ValidationError` handler without changing this decision and reviewing the client contract.

## Implementation references

- `backend/app/core/errors.py` — `RequestValidationError` and generic handlers.
- `backend/app/ingestion/catalog_workbook.py` — explicit row parsing and contextual failures.
- `backend/app/llm/order_parser.py` — model-schema and source-evidence validation.
- `backend/app/services/` — domain rules and error translation.
- `docs/decisions/error-response-contract.md` — public error format.

## Revisit when

The application introduces a central ingestion-result type or a documented error taxonomy for worker jobs. Such a layer may centralize translation without erasing the distinction between request, source-data, and programmer errors.
