"""Register v1 features. See docs/api.md for the endpoint list."""

from fastapi import APIRouter

from app.api.routes.v1 import auth, health, habits, roles, sessions


def create_v1_router(*, development: bool) -> APIRouter:
    router = APIRouter()
    router.include_router(health.router)
    router.include_router(habits.router)

    auth_routes = APIRouter(prefix="/auth")
    auth_routes.include_router(auth.router)
    auth_routes.include_router(sessions.router)
    auth_routes.include_router(roles.router)
    router.include_router(auth_routes)

    if development:
        from app.api.routes.v1 import demo, jobs

        router.include_router(demo.router)
        router.include_router(jobs.router)

    return router
