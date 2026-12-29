# API routing

See the [endpoint list](../../docs/api.md) for methods, paths and access requirements.
In development, Swagger UI at `/docs` groups the same operations by feature.

## Add an endpoint

1. Open the feature module under [routes/v1](routes/v1). For a new feature,
   create a module with `router = APIRouter(tags=["Projects"])`, using your
   feature's name. Give each operation a short `summary` for Swagger and the list.
2. Register a new router once in [routes/v1/router.py](routes/v1/router.py),
   for example `router.include_router(projects.router, prefix="/projects")`.
   Keep development examples inside the `if development` block.
   [router.py](router.py) applies the version prefix once for the whole API.
3. Use dependencies for access checks, schemas for request validation, services
   for business rules and repositories for database queries. See
   [roles.py](routes/v1/roles.py) for an example.
4. Run `uv run python -m scripts.generate_api_index` from the project root
   after [local setup](../../docs/auth.md#local-setup). Commit the updated list
   with the route. Run `uv run pytest -q` to check that they match.
