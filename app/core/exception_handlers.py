
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.exceptions import (
    AccessDeniedError,
    RoleNotFoundError,
    AppException,
    UserNotFoundError,
    UserAlreadyExistsError,
    BusinessRuleError,
    ExternalServiceError,
    DatabaseError,
    InvalidCredentialsError,
    InvalidRefreshTokenError,
    AccountInactiveError,
)

from app.utils.responses import error_response


# Maps application exceptions to HTTP status codes.
EXCEPTION_STATUS_CODES = {
    AccessDeniedError: 403,
    RoleNotFoundError: 404,
    UserNotFoundError: 404,
    UserAlreadyExistsError: 409,
    BusinessRuleError: 400,
    ExternalServiceError: 502,
    DatabaseError: 500,
    InvalidCredentialsError: 401,
    InvalidRefreshTokenError: 401,
    AccountInactiveError: 403,
}


async def app_exception_handler(
    request: Request,
    exc: AppException,
) -> JSONResponse:
    """
    Handle application-specific exceptions.
    """

    status_code = EXCEPTION_STATUS_CODES.get(
        type(exc),
        500,
    )

    return error_response(
        request=request,
        message=exc.message,
        error_code=exc.error_code,
        status_code=status_code,
    )


async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """
    Handle request validation errors raised by FastAPI.
    """

    return error_response(
        request=request,
        message="Request validation failed",
        error_code="VALIDATION_ERROR",
        # Validation inputs may include a password, a token, or the full body.
        details=[
            {key: error[key] for key in ("loc", "msg", "type")}
            for error in exc.errors()
        ],
        status_code=422,
    )
