from __future__ import annotations

import logging
from decimal import Decimal
from typing import TYPE_CHECKING, Any, ClassVar

from app.core.logging import request_id_var

if TYPE_CHECKING:
    from fastapi import FastAPI


logger = logging.getLogger(__name__)


# ==========================================
# APPLICATION EXCEPTIONS
# ==========================================

class AppError(Exception):
    """Base class for expected application errors.

    Rule: never put input values (prices, customer data, tokens)
    into `message`. It is sent to the client.
    """

    code: str = "app_error"
    status_code: ClassVar[int] = 500
    default_message: ClassVar[str] = "An application error occurred"

    def __init__(
        self,
        message: str | None = None,
        *,
        details: dict[str, Any] | None = None,
        code: str | None = None,
    ):
        self.code = code or type(self).code
        self.message = message or type(self).default_message
        self.details = details

        super().__init__(self.message)


class NotFoundError(AppError):
    code = "not_found"
    status_code = 404
    default_message = "Resource not found"


class ProductNotFound(NotFoundError):
    code = "product_not_found"
    default_message = "Product was not found"


class ValidationFailedError(AppError):
    code = "validation_failed"
    status_code = 422
    default_message = "Validation failed"


class ConflictError(AppError):
    code = "conflict"
    status_code = 409
    default_message = "Resource already exists"


class AuthenticationError(AppError):
    code = "authentication_required"
    status_code = 401
    default_message = "Authentication required"


class PermissionDeniedError(AppError):
    code = "permission_denied"
    status_code = 403
    default_message = "Permission denied"


# ==========================================
# ERROR RESPONSE
# ==========================================

def error_response(
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
    request_id: str = "-",
) -> dict[str, Any]:
    """Build the standard API error response."""

    return {
        "error": {
            "code": code,
            "message": message,
            "details": details,
            "request_id": request_id,
        }
    }


# ==========================================
# FASTAPI HANDLER REGISTRATION
# ==========================================

def register_error_handlers(app: FastAPI) -> None:
    """Register application-wide exception handlers.

    'request_validation_failed' = malformed request (FastAPI/Pydantic).
    'validation_failed' = business-rule validation raised by services.
    """

    from fastapi import Request
    from fastapi.encoders import jsonable_encoder
    from fastapi.exceptions import RequestValidationError
    from starlette.exceptions import HTTPException as StarletteHTTPException
    from starlette.responses import JSONResponse

    def get_request_id(request: Request) -> str:
        return getattr(request.state, "request_id", request_id_var.get())

    def encode(content: dict[str, Any]) -> Any:
        return jsonable_encoder(content, custom_encoder={Decimal: str})

    def build_response(
        *,
        status_code: int,
        code: str,
        message: str,
        request_id: str,
        details: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> JSONResponse:
        content = error_response(
            code=code,
            message=message,
            details=details,
            request_id=request_id,
        )

        try:
            encoded = encode(content)
        except Exception:
            # Un-encodable details must never break the error response.
            logger.error(
                "Could not serialize error details; dropping them",
                exc_info=True,
                extra={"request_id": request_id},
            )
            content["error"]["details"] = None
            encoded = encode(content)

        response_headers = {
            key: value
            for key, value in (headers or {}).items()
            if key.lower() != "x-request-id"
        }

        # Without the middleware the ID is "-"; don't send a fake header.
        if request_id != "-":
            response_headers["X-Request-ID"] = request_id

        return JSONResponse(
            status_code=status_code,
            content=encoded,
            headers=response_headers,
        )

    def log_server_error(
        message: str,
        request_id: str,
        exc: BaseException,
        *args: Any,
    ) -> None:
        """Log a server-side error with its request ID and traceback."""

        logger.error(
            message,
            *args,
            exc_info=exc,
            extra={"request_id": request_id},
        )

    @app.exception_handler(AppError)
    async def handle_app_error(
        request: Request,
        exc: AppError,
    ) -> JSONResponse:
        request_id = get_request_id(request)

        if exc.status_code >= 500:
            log_server_error(
                "Application error: code=%s status_code=%s",
                request_id,
                exc,
                exc.code,
                exc.status_code,
            )
        else:
            # Never log details: they may contain prices or customer data.
            logger.info(
                "Application error: code=%s status_code=%s",
                exc.code,
                exc.status_code,
                extra={"request_id": request_id},
            )

        return build_response(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            details=exc.details,
            request_id=request_id,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        # Never return rejected input values.
        issues = [
            {
                "field": list(error.get("loc", [])),
                "message": error.get("msg", "Invalid value"),
                "type": error.get("type", "validation_error"),
            }
            for error in exc.errors()
        ]

        return build_response(
            status_code=422,
            code="request_validation_failed",
            message="Request validation failed",
            details={"issues": issues},
            request_id=get_request_id(request),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        request_id = get_request_id(request)

        safe_errors = {
            400: ("bad_request", "Bad request"),
            401: ("authentication_required", "Authentication required"),
            403: ("permission_denied", "Permission denied"),
            404: ("not_found", "Resource not found"),
            405: ("method_not_allowed", "Method not allowed"),
            413: ("payload_too_large", "Uploaded file is too large"),
            415: ("unsupported_media_type", "Unsupported media type"),
            422: ("request_validation_failed", "Request validation failed"),
            429: ("rate_limit_exceeded", "Too many requests"),
        }

        code, message = safe_errors.get(
            exc.status_code,
            (f"http_{exc.status_code}", "Request could not be completed"),
        )

        if exc.status_code >= 500:
            log_server_error(
                "HTTP server error: status_code=%s method=%s path=%r",
                request_id,
                exc,
                exc.status_code,
                request.method,
                request.url.path,
            )

        return build_response(
            status_code=exc.status_code,
            code=code,
            message=message,
            request_id=request_id,
            headers=exc.headers,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(
        request: Request,
        exc: Exception,
    ) -> JSONResponse:
        request_id = get_request_id(request)

        log_server_error(
            "Unhandled exception during %s %r",
            request_id,
            exc,
            request.method,
            request.url.path,
        )

        return build_response(
            status_code=500,
            code="internal_server_error",
            message="An unexpected error occurred",
            request_id=request_id,
        )