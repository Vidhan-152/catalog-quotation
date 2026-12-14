
import uuid

from app.core.logging import request_id_var


class RequestIDMiddleware:
    """Assign and propagate a correlation ID for every HTTP request."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):

        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Read an existing request ID if provided.
        headers = dict(scope.get("headers", []))
        incoming_id = headers.get(b"x-request-id")

        request_id = None

        if incoming_id:
            try:
                candidate = incoming_id.decode("ascii")
                if (
                    1 <= len(candidate) <= 128
                    and all(33 <= ord(char) <= 126 for char in candidate)
                ):
                    request_id = candidate
            except UnicodeDecodeError:
                pass

        # Generate a new ID if the incoming ID is invalid or missing.
        if request_id is None:
            request_id = str(uuid.uuid4())

        # Set the ID for the current execution context.
        token = request_id_var.set(request_id)

        # Make the ID accessible through FastAPI's Request.state.
        scope.setdefault("state", {})["request_id"] = request_id

        async def send_with_request_id(message):

            if message["type"] == "http.response.start":

                response_headers = [
                    (name, value)
                    for name, value in message.get("headers", [])
                    if name.lower() != b"x-request-id"
                ]

                response_headers.append(
                    (b"x-request-id", request_id.encode("ascii"))
                )

                message = {
                    **message,
                    "headers": response_headers,
                }

            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)

        finally:
            # Restore the previous context.
            # Prevents request IDs leaking between requests.
            request_id_var.reset(token)
