
from functools import lru_cache

from pydantic import Field, RedisDsn
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Centralized application configuration.

    Values are loaded from environment variables or the .env file.
    """

    # General application settings
    APP_NAME: str = "FastAPI Boilerplate"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    # API configuration
    API_V1_PREFIX: str = "/api/v1"

    # CORS configuration
    # 1. Which frontend origins are allowed
    BACKEND_CORS_ORIGINS: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://localhost:5173",
        ]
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
    DATABASE_URL: str

    # Redis
    REDIS_URL: RedisDsn = Field(default="redis://127.0.0.1:6379/0", repr=False)

    # JWT configuration
    # Secret used to sign and verify JWTs
    JWT_SECRET_KEY: str = Field(pattern=r"\S", repr=False)
    # Algorithm used for signing and verifying JWTs
    JWT_ALGORITHM: str = "HS256"

    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, gt=0)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, gt=0)
    SESSION_ABSOLUTE_EXPIRE_DAYS: int = Field(default=90, gt=0)

    # Pydantic Settings configuration
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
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
