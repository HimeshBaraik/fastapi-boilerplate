from fastapi import Depends

from app.core.config import Settings, get_settings

from collections.abc import Generator


def get_app_info(
    settings: Settings = Depends(get_settings),
) -> dict:
    """
    Provides basic application information.
    """

    return {
        "app_name": settings.APP_NAME,
        "api_version": settings.APP_VERSION,
    }



def get_resource() -> Generator[str, None, None]:
    """
    Demonstrates resource setup and cleanup using yield.
    """

    print("Resource acquired")

    try:
        yield "My Resource"

    finally:
        print("Resource released")