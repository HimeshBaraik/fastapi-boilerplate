"""Shared PostgreSQL connection settings for FastAPI and Alembic."""

import ssl
from pathlib import Path

from sqlalchemy import URL, event, make_url, pool
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.core.config import Settings


def database_url(raw: str) -> URL:
    """Accept the PostgreSQL URI copied from the Supabase Connect panel."""
    url = make_url(raw)
    if url.drivername not in {"postgres", "postgresql", "postgresql+asyncpg"}:
        raise ValueError("DATABASE_URL must be a PostgreSQL URI")
    if (url.host or "").endswith(".pooler.supabase.com") and url.port != 5432:
        raise ValueError("Use the Supabase Session pooler on port 5432")
    url = url.set(drivername="postgresql+asyncpg")
    if "sslmode" in url.query:
        mode = url.query["sslmode"]
        url = url.difference_update_query(["sslmode"]).update_query_dict({"ssl": mode})
    return url


def is_supabase(url: URL) -> bool:
    host = url.host or ""
    return host.endswith(".pooler.supabase.com") or (
        host.startswith("db.") and host.endswith(".supabase.co")
    )


def database_schema(settings: Settings) -> str | None:
    if settings.DATABASE_SCHEMA:
        return settings.DATABASE_SCHEMA
    # Keep the application's credentials and sessions outside the public Data API.
    return "backend" if is_supabase(database_url(settings.DATABASE_URL)) else None


def create_database_engine(settings: Settings, *, migrations: bool = False) -> AsyncEngine:
    url = database_url(settings.DATABASE_URL)
    hosted = is_supabase(url)
    connect_args = {}
    if hosted:
        context = ssl.create_default_context()
        context.load_verify_locations(cafile=Path(__file__).with_name("supabase-ca.crt"))
        connect_args = {"ssl": context, "timeout": 10}
        url = url.difference_update_query(["ssl", "sslrootcert"])

    if migrations:
        options = {"poolclass": pool.NullPool}
    else:
        # Session-mode connections reserve a database connection until closed.
        options = {
            "pool_size": 3 if hosted else 5,
            "max_overflow": 2 if hosted else 10,
            "pool_timeout": 30,
            "pool_pre_ping": True,
            "echo": settings.DEBUG,
        }
    engine = create_async_engine(url, connect_args=connect_args, hide_parameters=True, **options)
    schema = database_schema(settings)
    if schema:
        # Session pooling preserves SET across transactions. Use the raw driver
        # outside a transaction so rollback cannot revert the search path.
        @event.listens_for(engine.sync_engine, "connect")
        def select_schema(connection, _):
            connection.run_async(
                lambda driver: driver.execute(f'SET SESSION search_path TO "{schema}"')
            )

    return engine
