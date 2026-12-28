
import logging
import time


logger = logging.getLogger("app.access")


class LoggingMiddleware:
    """
    Middleware responsible for logging HTTP requests
    and their corresponding responses.
    
    Also exposes request processing time through
    the X-Process-Time response header.
    """

    def __init__(self, app):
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

        # Extract request information.
        method = scope["method"]
        path = scope["path"]

        client = scope.get("client")
        client_ip = client[0] if client else "unknown"

        request_id = scope.get("state", {}).get(
            "request_id", "unknown"
        )

        # Start measuring request processing time.
        start_time = time.perf_counter()

        logger.info(
            "request_started",
            extra={
                "request_id": request_id,
                "method": method,
                "path": path,
                "client_ip": client_ip,
            },
        )

        status_code = None
        response_completed = False
        exception_raised = False

        async def send_wrapper(message: dict) -> None:
            nonlocal status_code, response_completed

            # Intercept HTTP response start.
            if message["type"] == "http.response.start":

                status_code = message["status"]

                # Calculate processing time until response headers.
                process_time_ms = (
                    time.perf_counter() - start_time
                ) * 1000

                # Preserve existing response headers.
                headers = list(message.get("headers", []))

                # Add X-Process-Time response header.
                headers.append(
                    (
                        b"x-process-time",
                        str(round(process_time_ms, 2)).encode("latin-1"),
                    )
                )

                message["headers"] = headers

            # Forward response to the actual ASGI server.
            await send(message)

            # Detect final response body.
            if (
                message["type"] == "http.response.body"
                and not message.get("more_body", False)
            ):
                response_completed = True

                # Measure complete response duration.
                duration_ms = (
                    time.perf_counter() - start_time
                ) * 1000

                logger.info(
                    "request_completed",
                    extra={
                        "request_id": request_id,
                        "method": method,
                        "path": path,
                        "status_code": status_code,
                        "duration_ms": round(duration_ms, 2),
                    },
                )

        try:
            await self.app(scope, receive, send_wrapper)

        except Exception:
            exception_raised = True

            duration_ms = (
                time.perf_counter() - start_time
            ) * 1000

            logger.exception(
                "request_failed",
                extra={
                    "request_id": request_id,
                    "method": method,
                    "path": path,
                    "status_code": status_code,
                    "duration_ms": round(duration_ms, 2),
                },
            )

            raise

        finally:
            if not response_completed and not exception_raised:

                duration_ms = (
                    time.perf_counter() - start_time
                ) * 1000

                logger.warning(
                    "request_incomplete",
                    extra={
                        "request_id": request_id,
                        "method": method,
                        "path": path,
                        "status_code": status_code,
                        "duration_ms": round(duration_ms, 2),
                    },
                )
