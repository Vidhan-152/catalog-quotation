
import logging
from decimal import Decimal
from uuid import UUID

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.api.middleware import RequestIDMiddleware
from app.core.errors import (
    AppError,
    AuthenticationError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ProductNotFound,
    ValidationFailedError,
    register_error_handlers,
)


class TemporaryServerError(AppError):
    code = "temporary_server_error"
    status_code = 503
    default_message = "Temporary server error"


class RequestPayload(BaseModel):
    quantity: int


@pytest.fixture
def app():
    application = FastAPI()

    application.add_middleware(RequestIDMiddleware)
    register_error_handlers(application)

    @application.get("/health")
    def health():
        return {"status": "ok"}

    @application.post("/items")
    def create_item(payload: RequestPayload):
        return {"quantity": payload.quantity}

    @application.get("/raise-runtime-error")
    def raise_runtime_error():
        raise RuntimeError("secret internal detail")

    @application.get("/raise-server-error")
    def raise_server_error():
        raise TemporaryServerError()

    error_types = {
        "not-found": (NotFoundError, 404, "not_found"),
        "product-not-found": (
            ProductNotFound,
            404,
            "product_not_found",
        ),
        "validation": (
            ValidationFailedError,
            422,
            "validation_failed",
        ),
        "conflict": (ConflictError, 409, "conflict"),
        "authentication": (
            AuthenticationError,
            401,
            "authentication_required",
        ),
        "permission": (
            PermissionDeniedError,
            403,
            "permission_denied",
        ),
    }

    def make_error_endpoint(error_class):
        def endpoint():
            raise error_class()

        return endpoint

    for path, (error_type, _, _) in error_types.items():
        application.add_api_route(
            f"/app-errors/{path}",
            make_error_endpoint(error_type),
            methods=["GET"],
        )

    @application.get("/decimal-details")
    def decimal_details():
        raise ConflictError(
            details={
                "amount": Decimal("10.50"),
                "item_id": UUID("12345678-1234-5678-1234-567812345678"),
            }
        )

    @application.get("/override-code")
    def override_code():
        raise ConflictError(
            message="Duplicate catalog",
            code="duplicate_catalog_upload",
        )

    @application.get("/method-only")
    def method_only():
        return {"status": "ok"}

    return application, error_types


@pytest.fixture
def client(app):
    application, _ = app

    with TestClient(
        application,
        raise_server_exceptions=False,
    ) as test_client:
        yield test_client


@pytest.mark.parametrize(
    ("path", "status_code", "expected_code"),
    [
        ("/app-errors/not-found", 404, "not_found"),
        ("/app-errors/product-not-found", 404, "product_not_found"),
        ("/app-errors/validation", 422, "validation_failed"),
        ("/app-errors/conflict", 409, "conflict"),
        ("/app-errors/authentication", 401, "authentication_required"),
        ("/app-errors/permission", 403, "permission_denied"),
    ],
)
def test_app_error_subclasses_return_standard_response(
    client,
    path,
    status_code,
    expected_code,
):
    response = client.get(path)

    assert response.status_code == status_code

    body = response.json()

    assert set(body) == {"error"}
    assert set(body["error"]) == {
        "code",
        "message",
        "details",
        "request_id",
    }

    assert body["error"]["code"] == expected_code
    assert isinstance(body["error"]["message"], str)
    assert body["error"]["request_id"] != "-"


def test_decimal_and_uuid_in_details_are_json_safe(client):
    response = client.get("/decimal-details")

    assert response.status_code == 409

    details = response.json()["error"]["details"]

    assert details["amount"] == "10.50"
    assert details["item_id"] == "12345678-1234-5678-1234-567812345678"


def test_invalid_request_body_does_not_leak_submitted_value(client):
    secret_value = "TOP_SECRET_SUBMITTED_VALUE"

    response = client.post(
        "/items",
        json={"quantity": secret_value},
    )

    assert response.status_code == 422

    body = response.json()

    assert body["error"]["code"] == "request_validation_failed"
    assert body["error"]["message"] == "Request validation failed"
    assert secret_value not in response.text


def test_unknown_route_returns_safe_404(client):
    response = client.get("/this-route-does-not-exist")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert response.json()["error"]["message"] == "Resource not found"


def test_wrong_method_returns_405_and_allow_header(client):
    response = client.post("/method-only")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"
    assert response.headers["allow"] == "GET"


def test_unexpected_error_returns_generic_500_with_request_id(client):
    response = client.get(
        "/raise-runtime-error",
        headers={"X-Request-ID": "runtime-error-test-123"},
    )

    assert response.status_code == 500

    body = response.json()
    error = body["error"]

    assert error["code"] == "internal_server_error"
    assert error["message"] == "An unexpected error occurred"

    assert "secret internal detail" not in response.text

    assert error["request_id"] == "runtime-error-test-123"
    assert response.headers["x-request-id"] == "runtime-error-test-123"


def test_4xx_and_500_have_exactly_one_matching_request_id(client):
    responses = [
        client.get("/this-route-does-not-exist"),
        client.get("/raise-runtime-error"),
    ]

    for response in responses:
        request_ids = response.headers.get_list("x-request-id")

        assert len(request_ids) == 1
        assert request_ids[0] == response.json()["error"]["request_id"]


def test_500_log_contains_traceback_and_request_id(client, caplog):
    request_id = "traceback-test-123"

    with caplog.at_level(logging.ERROR, logger="app.core.errors"):
        response = client.get(
            "/raise-runtime-error",
            headers={"X-Request-ID": request_id},
        )

    assert response.status_code == 500
    assert response.json()["error"]["request_id"] == request_id

    records = [
        record
        for record in caplog.records
        if record.name == "app.core.errors"
    ]

    assert records

    error_record = records[-1]

    assert error_record.levelno == logging.ERROR
    assert error_record.exc_info is not None
    assert error_record.exc_info[0] is RuntimeError
    assert error_record.request_id == request_id


def test_5xx_app_error_logs_traceback(client, caplog):
    request_id = "app-error-503-test"

    with caplog.at_level(logging.ERROR, logger="app.core.errors"):
        response = client.get(
            "/raise-server-error",
            headers={"X-Request-ID": request_id},
        )

    assert response.status_code == 503

    records = [
        record
        for record in caplog.records
        if record.name == "app.core.errors"
    ]

    assert records
    assert records[-1].exc_info is not None
    assert records[-1].request_id == request_id


def test_4xx_app_error_does_not_log_traceback(client, caplog):
    with caplog.at_level(logging.INFO, logger="app.core.errors"):
        response = client.get("/app-errors/conflict")

    assert response.status_code == 409

    records = [
        record
        for record in caplog.records
        if record.name == "app.core.errors"
    ]

    assert records
    assert records[-1].levelno == logging.INFO
    assert records[-1].exc_info is None


def test_app_error_code_can_be_overridden(client):
    response = client.get("/override-code")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "duplicate_catalog_upload"

def build_app(*, with_middleware: bool = True) -> FastAPI:
    application = FastAPI()

    if with_middleware:
        application.add_middleware(RequestIDMiddleware)

    register_error_handlers(application)

    @application.get("/http-503")
    def http_503():
        raise HTTPException(status_code=503, detail="password is hunter2")

    @application.get("/http-418")
    def http_418():
        raise HTTPException(status_code=418)

    @application.get("/http-401")
    def http_401():
        raise HTTPException(
            status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )

    @application.get("/bad-details")
    def bad_details():
        raise ConflictError(details={"unserializable": object()})

    @application.get("/ok")
    def ok():
        return {"status": "ok"}

    return application


def test_http_503_is_logged_with_traceback_and_hides_detail(caplog):
    client = TestClient(build_app(), raise_server_exceptions=False)

    with caplog.at_level(logging.ERROR, logger="app.core.errors"):
        response = client.get("/http-503")

    assert response.status_code == 503
    assert "hunter2" not in response.text

    records = [r for r in caplog.records if r.name == "app.core.errors"]

    assert records
    assert records[-1].exc_info is not None


def test_unmapped_http_status_uses_generic_code():
    client = TestClient(build_app(), raise_server_exceptions=False)

    response = client.get("/http-418")

    assert response.status_code == 418
    assert response.json()["error"]["code"] == "http_418"


def test_www_authenticate_header_is_preserved():
    client = TestClient(build_app(), raise_server_exceptions=False)

    response = client.get("/http-401")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_without_middleware_no_request_id_header():
    client = TestClient(
        build_app(with_middleware=False),
        raise_server_exceptions=False,
    )

    response = client.get("/missing")

    assert response.status_code == 404
    assert response.json()["error"]["request_id"] == "-"
    assert "x-request-id" not in response.headers


def test_unserializable_details_are_dropped_not_fatal():
    client = TestClient(build_app(), raise_server_exceptions=False)

    response = client.get("/bad-details")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"
    assert response.json()["error"]["details"] is None


def test_product_not_found_is_a_not_found_error():
    assert issubclass(ProductNotFound, NotFoundError)
    assert isinstance(ProductNotFound(), NotFoundError)