
class AppException(Exception):
    """
    Base class for all application-specific exceptions.
    """

    error_code = "APPLICATION_ERROR"

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


class AccessDeniedError(AppException):
    error_code = "ACCESS_DENIED"


class RoleNotFoundError(AppException):
    error_code = "ROLE_NOT_FOUND"


class UserNotFoundError(AppException):
    error_code = "USER_NOT_FOUND"


class UserAlreadyExistsError(AppException):
    error_code = "USER_ALREADY_EXISTS"


class BusinessRuleError(AppException):
    error_code = "BUSINESS_RULE_ERROR"


class ExternalServiceError(AppException):
    error_code = "EXTERNAL_SERVICE_ERROR"


class DatabaseError(AppException):
    error_code = "DATABASE_ERROR"

class InvalidCredentialsError(AppException):
    error_code = "INVALID_CREDENTIALS"

class AccountInactiveError(AppException):
    error_code = "ACCOUNT_INACTIVE"

class InvalidRefreshTokenError(AppException):
    error_code = "INVALID_REFRESH_TOKEN"
