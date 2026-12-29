"""Check the published endpoint list and per-app route registration."""

from app import main
from app.core.config import get_settings
from scripts.generate_api_index import INDEX_PATH, render_api_index


def test_endpoint_index_is_current():
    assert INDEX_PATH.read_text(encoding="utf-8") == render_api_index(), (
        "Refresh docs/api.md with uv run python -m scripts.generate_api_index"
    )


def test_custom_prefix_and_environment_are_isolated_per_app(monkeypatch):
    def paths(environment, prefix):
        settings = get_settings().model_copy(
            update={"ENVIRONMENT": environment, "API_V1_PREFIX": prefix}
        )
        monkeypatch.setattr(main, "get_settings", lambda: settings)
        return main.create_app().openapi()["paths"]

    development = paths("development", "/local/v1")
    production = paths("production", "/public/v1")

    assert all(path.startswith("/local/v1/") for path in development)
    assert all(path.startswith("/public/v1/") for path in production)
    assert "/local/v1/test-celery/{task_id}" in development
    assert "/public/v1/test-celery/{task_id}" not in production
    assert "/public/v1/auth/sessions/{session_id}" in production
