
import asyncio
import uuid

import pytest
from fastapi import FastAPI, Request, Response
from fastapi.testclient import TestClient

from app.api.middleware import RequestIDMiddleware
from app.core.logging import request_id_var


@pytest.fixture
def app():
    application = FastAPI()
    application.add_middleware(RequestIDMiddleware)

    @application.get("/request-info")
    async def request_info(request: Request):
        return {
            "request_state_id": request.state.request_id,
            "context_id": request_id_var.get(),
        }

    @application.get("/response-header")
    async def response_header(response: Response):
        response.headers["X-Request-ID"] = "app-provided-id"
        return {"status": "ok"}

    return application


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


def test_middleware_generates_request_id_when_missing(client):
    response = client.get("/request-info")

    assert response.status_code == 200

    request_id = response.headers["x-request-id"]

    # The generated ID must be a valid UUID.
    uuid.UUID(request_id)

    body = response.json()

    assert body["request_state_id"] == request_id
    assert body["context_id"] == request_id


def test_middleware_preserves_valid_incoming_request_id(client):
    request_id = "client-request-123"

    response = client.get(
        "/request-info",
        headers={"X-Request-ID": request_id},
    )

    assert response.status_code == 200
    assert response.headers["x-request-id"] == request_id

    body = response.json()

    assert body["request_state_id"] == request_id
    assert body["context_id"] == request_id


@pytest.mark.parametrize(
    "invalid_request_id",
    [
        "invalid request id",
        "line\nbreak",
        "tab\tcharacter",
        "x" * 129,
        b"caf\xc3\xa9",
        "\x01control-character",
    ],
)
def test_middleware_replaces_invalid_incoming_request_id(
    client,
    invalid_request_id,
):
    response = client.get(
        "/request-info",
        headers={"X-Request-ID": invalid_request_id},
    )

    assert response.status_code == 200

    generated_id = response.headers["x-request-id"]

    uuid.UUID(generated_id)

    assert generated_id != invalid_request_id
    assert response.json()["request_state_id"] == generated_id


def test_middleware_replaces_empty_request_id(client):
    response = client.get(
        "/request-info",
        headers={"X-Request-ID": ""},
    )

    assert response.status_code == 200

    generated_id = response.headers["x-request-id"]

    uuid.UUID(generated_id)


def test_middleware_replaces_existing_response_request_id(client):
    response = client.get("/response-header")

    request_ids = response.headers.get_list("x-request-id")

    assert len(request_ids) == 1
    assert request_ids[0] != "app-provided-id"
    assert request_ids[0] == response.headers["x-request-id"]


def test_request_ids_do_not_leak_between_requests(client):
    first_response = client.get(
        "/request-info",
        headers={"X-Request-ID": "first-request"},
    )

    second_response = client.get("/request-info")

    first_id = first_response.headers["x-request-id"]
    second_id = second_response.headers["x-request-id"]

    assert first_id == "first-request"
    assert second_id != first_id

    assert first_response.json()["context_id"] == first_id
    assert second_response.json()["context_id"] == second_id


def test_context_variable_is_reset_after_request():
    """Verify reset in the same execution context as the middleware."""

    captured = {}

    async def fake_app(scope, receive, send):
        captured["during_request"] = request_id_var.get()
        captured["state_id"] = scope["state"]["request_id"]

        await send({
            "type": "http.response.start",
            "status": 200,
            "headers": [],
        })

        await send({
            "type": "http.response.body",
            "body": b"ok",
        })

    middleware = RequestIDMiddleware(fake_app)

    async def run():
        scope = {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": [],
            "state": {},
        }

        async def receive():
            return {
                "type": "http.request",
                "body": b"",
                "more_body": False,
            }

        messages = []

        async def send(message):
            messages.append(message)

        assert request_id_var.get() == "-"

        await middleware(scope, receive, send)

        captured["after_request"] = request_id_var.get()
        captured["response_messages"] = messages

    asyncio.run(run())

    assert captured["during_request"] == captured["state_id"]
    assert captured["after_request"] == "-"

    response_start = captured["response_messages"][0]

    response_headers = dict(response_start["headers"])

    assert response_headers[b"x-request-id"] == (
        captured["state_id"].encode("ascii")
    )


def test_non_http_scope_passes_through_unchanged():
    captured = {}

    async def fake_app(scope, receive, send):
        captured["scope"] = scope
        captured["request_id"] = request_id_var.get()

    middleware = RequestIDMiddleware(fake_app)

    async def run():
        scope = {
            "type": "lifespan",
            "state": {},
        }

        await middleware(scope, None, None)

    asyncio.run(run())

    assert captured["scope"]["type"] == "lifespan"
    assert captured["request_id"] == "-"
    assert "request_id" not in captured["scope"]["state"]
