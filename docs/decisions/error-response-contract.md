
# Error Response Contract

## Decision

All API errors use one consistent JSON structure:

{
  "error": {
    "code": "product_not_found",
    "message": "Product was not found",
    "details": null,
    "request_id": "..."
  }
}

## Rules

- `code` is a stable machine-readable identifier.
- `message` is safe for client display.
- `details` contains optional structured information.
- `request_id` identifies the request for debugging.
- An `X-Request-ID` response header carries the same ID.
- Internal exceptions, stack traces, SQL, file paths, and secrets must never be returned.

## Decimal precision

Decimal values in error details are serialized as strings.

For example:

{
  "amount": "10.50"
}

Do not convert monetary Decimal values into floating-point numbers.

## Validation error codes

- `request_validation_failed`: request body, query, or path validation failed.
- `validation_failed`: application or business-rule validation failed.

These codes are intentionally distinct.
