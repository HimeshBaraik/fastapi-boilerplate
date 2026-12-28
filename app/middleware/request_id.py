
# Generates a unique identifier for every incoming request.
from uuid import uuid4


class RequestIDMiddleware:
    """
    Middleware responsible for generating a unique ID
    for every incoming HTTP request.

    Incoming request: store the ID in request state.
    Outgoing response: add the same ID to the response headers.
    """

    def __init__(self, app):
        # Store the downstream ASGI application.
        self.app = app

    async def __call__(
        self,
        scope: dict,
        receive,
        send,
    ) -> None:

        # Process only HTTP requests.
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # --- Incoming request: prepare data before calling the application. ---
        request_id = str(uuid4())
        scope.setdefault("state", {})["request_id"] = request_id

        # --- Outgoing response: intercept response messages from the application. ---
        async def send_wrapper(message: dict) -> None:
            # Add the ID when the response starts; pass other messages through.
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append(
                    (b"x-request-id", request_id.encode("utf-8"))
                )
                message = {
                    **message,
                    "headers": headers,
                }

            # Forward the original or modified response message.
            await send(message)

        # Run the application: it receives the updated scope and sends responses
        # through send_wrapper on their way back to the server.
        await self.app(scope, receive, send_wrapper)
