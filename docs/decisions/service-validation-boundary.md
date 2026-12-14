
# Service Validation Error Boundary

## Decision

Services must explicitly handle Pydantic ValidationError exceptions.

When validation of extracted or application data fails, the service must:

1. Catch `pydantic.ValidationError`.
2. Raise `ValidationFailedError` with safe validation details; or
3. Mark the affected record as `needs_review` when automatic processing should not continue.

## No global Pydantic ValidationError handler

There is deliberately no global handler for `pydantic.ValidationError`.

A global handler could hide programming mistakes by treating unexpected validation failures as normal client errors.

Only FastAPI's `RequestValidationError` is handled globally as a request validation failure.

## Example

```python
try:
    product = ProductSchema.model_validate(extracted_data)
except ValidationError as exc:
    raise ValidationFailedError(
        message="Extracted product data failed validation",
        details={
            "issues": [
                {
                    "field": list(error["loc"]),
                    "message": error["msg"],
                }
                for error in exc.errors()
            ]
        },
    ) from exc
```
