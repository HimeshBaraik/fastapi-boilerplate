
from functools import lru_cache
from typing import Literal, Self
from urllib.parse import parse_qsl, urlencode, urlsplit

from pydantic import EmailStr, Field, RedisDsn, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _redis_database(url: RedisDsn, number: int) -> RedisDsn:
    """Keep the Redis host, credentials and connection options for Celery."""
    parts = urlsplit(str(url))
    # A db query parameter would override the database selected by the path.
    options = parse_qsl(parts.query, keep_blank_values=True)
    query = urlencode([(key, value) for key, value in options if key != "db"])
    return RedisDsn(parts._replace(path=f"/{number}", query=query).geturl())


class Settings(BaseSettings):
    """
    Centralized application configuration.

    Values are loaded from environment variables or the .env file.
    """

    # General application settings
    APP_NAME: str = "FastAPI Boilerplate"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False

    # API configuration
    API_V1_PREFIX: str = "/api/v1"

    # CORS configuration
    # 1. Which frontend origins are allowed
    BACKEND_CORS_ORIGINS: list[str] = Field(
        default_factory=lambda data: [
            "http://localhost:3000",
            "http://localhost:5173",
        ] if data["ENVIRONMENT"] == "development" else []
    )
    # 2. Which HTTP methods are allowed for CORS requests
    CORS_ALLOW_METHODS: list[str] = Field(
        default_factory=lambda: [
            "GET",
            "POST",
            "PUT",
            "PATCH",
            "DELETE",
        ]
    )
    # 3. Which request headers the browser may send
    CORS_ALLOW_HEADERS: list[str] = Field(
        default_factory=lambda: [
            "Authorization",
            "Content-Type",
        ]
    )
    # 4. Which response headers frontend JavaScript can read
    CORS_EXPOSE_HEADERS: list[str] = Field(
        default_factory=lambda: [
            "X-Request-ID",
        ]
    )
    # 5. Whether browser credentials such as cookies are allowed
    CORS_ALLOW_CREDENTIALS: bool = False
    # 6. How long the browser can cache preflight permission, in seconds
    CORS_MAX_AGE: int = 600

    # Database configuration.
    DATABASE_URL: str = Field(repr=False)
    DATABASE_SCHEMA: str | None = Field(default=None, pattern=r"^[a-z_][a-z0-9_]{0,62}$")

    # Redis
    REDIS_URL: RedisDsn = Field(default="redis://127.0.0.1:6379/0", repr=False)

    # Share REDIS_URL by default. Each Celery URL can still be set explicitly.
    CELERY_BROKER_URL: RedisDsn = Field(
        default_factory=lambda data: _redis_database(data["REDIS_URL"], 1), repr=False
    )
    CELERY_RESULT_BACKEND: RedisDsn = Field(
        default_factory=lambda data: _redis_database(data["REDIS_URL"], 2), repr=False
    )

    # Email delivery is local by default. Only the worker contacts SMTP.
    EMAIL_BACKEND: Literal["preview", "smtp"] = "preview"
    EMAIL_FROM: EmailStr = "no-reply@example.com"
    TEST_EMAIL_TO: EmailStr = "developer@example.com"
    SMTP_HOST: str = ""
    SMTP_PORT: int = Field(default=587, ge=1, le=65535)
    SMTP_SECURITY: Literal["starttls", "ssl", "plain"] = "starttls"
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: SecretStr = SecretStr("")

    # JWT configuration
    # Secret used to sign and verify JWTs
    JWT_SECRET_KEY: str = Field(pattern=r"\S", repr=False)
    # Algorithm used for signing and verifying JWTs
    JWT_ALGORITHM: str = "HS256"

    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, gt=0)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, gt=0)
    SESSION_ABSOLUTE_EXPIRE_DAYS: int = Field(default=90, gt=0)

    @model_validator(mode="after")
    def validate_production(self) -> Self:
        if self.ENVIRONMENT == "production":
            if self.DEBUG:
                raise ValueError("Disable DEBUG in production")
            if len(self.JWT_SECRET_KEY.strip().encode()) < 32:
                raise ValueError("Use a generated JWT_SECRET_KEY of at least 32 bytes")
            if "REDIS_URL" not in self.model_fields_set:
                raise ValueError("Set REDIS_URL explicitly in production")
            if "*" in self.BACKEND_CORS_ORIGINS:
                raise ValueError("List allowed frontend origins individually in production")
        return self

    @model_validator(mode="after")
    def validate_smtp(self) -> Self:
        if self.EMAIL_BACKEND == "smtp":
            if not self.SMTP_HOST.strip():
                raise ValueError("SMTP_HOST is required for SMTP delivery")
            if bool(self.SMTP_USERNAME) != bool(self.SMTP_PASSWORD.get_secret_value()):
                raise ValueError("Set SMTP_USERNAME and SMTP_PASSWORD together")
            if self.SMTP_SECURITY == "plain" and (
                self.SMTP_HOST not in {"127.0.0.1", "::1", "localhost"} or self.SMTP_USERNAME
            ):
                raise ValueError("Plain SMTP is only for local testing without credentials")
        return self

    # Pydantic Settings configuration
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        hide_input_in_errors=True,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """
    Return a cached Settings instance.

    We don't want to repeatedly read and parse environment
    variables whenever another module needs configuration.
    """
    return Settings()
