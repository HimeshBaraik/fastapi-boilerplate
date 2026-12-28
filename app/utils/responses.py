
from datetime import datetime, timezone
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse


def response_meta(request: Request) -> dict:
    """
    Generate common response metadata.
    """

    return {
        "request_id": getattr(
            request.state,
            "request_id",
            None,
        ),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def success_response(
    request: Request,
    message: str = "Operation successful",
    data: Any = None,
    status_code: int = 200,
) -> JSONResponse:
    """
    Construct a standardized success response.
    """

    return JSONResponse(
        status_code=status_code,
        content={
            "success": True,
            "message": message,
            "data": data,
            "error": None,
            "meta": response_meta(request),
        },
    )


def error_response(
    request: Request,
    message: str,
    error_code: str,
    details: Any = None,
    status_code: int = 500,
) -> JSONResponse:
    """
    Construct a standardized error response.
    """

    return JSONResponse(
        status_code=status_code,
        content={
            "success": False,
            "message": message,
            "data": None,
            "error": {
                "code": error_code,
                "details": details,
            },
            "meta": response_meta(request),
        },
    )
