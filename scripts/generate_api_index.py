"""Generate docs/api.md from FastAPI's OpenAPI operations without starting a server."""

from pathlib import Path

from fastapi import FastAPI

from app.api.router import create_api_router
from app.core.config import Settings, get_settings

INDEX_PATH = Path(__file__).resolve().parents[1] / "docs" / "api.md"


def operations(environment: str) -> dict[tuple[str, str], dict]:
    # The committed index should be the same even if a developer overrides the prefix.
    settings = get_settings().model_copy(
        update={
            "ENVIRONMENT": environment,
            "API_V1_PREFIX": Settings.model_fields["API_V1_PREFIX"].default,
        }
    )
    api = FastAPI()
    api.include_router(create_api_router(settings))
    return {
        (method.upper(), path): operation
        for path, methods in api.openapi()["paths"].items()
        for method, operation in methods.items()
        if method in {"get", "post", "put", "patch", "delete", "head", "options", "trace"}
    }


def render_api_index() -> str:
    production = operations("production")
    development = operations("development")
    dev_only = {key: op for key, op in development.items() if key not in production}
    lines = [
        "# API endpoints",
        "",
        "Paths use the default `API_V1_PREFIX`. In development, open "
        "[Swagger UI](http://127.0.0.1:8000/docs) to try requests.",
        "See [authentication and permissions](auth.md) and [background jobs](background-jobs.md) "
        "for examples.",
        "",
        "The bearer column indicates whether you need an access token. "
        "[Role operations](auth.md#roles-and-permissions) also require specific permissions.",
    ]
    for title, endpoints in [("All environments", production), ("Development only", dev_only)]:
        lines.extend(
            [
                "",
                f"## {title}",
                "",
                "| Feature | Method | Path | Bearer | Purpose |",
                "| --- | --- | --- | --- | --- |",
            ]
        )
        for (method, path), operation in endpoints.items():
            feature = operation.get("tags", ["Other"])[0]
            security = operation.get("security", [])
            bearer = "Yes" if any("HTTPBearer" in rule for rule in security) else "No"
            summary = operation["summary"].replace("|", r"\|")
            lines.append(f"| {feature} | `{method}` | `{path}` | {bearer} | {summary} |")
    lines.extend(
        [
            "",
            "[Adding an endpoint](../app/api/README.md) "
            "· Regenerate this page with `uv run python -m scripts.generate_api_index`.",
        ]
    )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    INDEX_PATH.write_text(render_api_index(), encoding="utf-8")
