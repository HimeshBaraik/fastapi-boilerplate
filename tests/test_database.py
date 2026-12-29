"""Check the cloud connection settings without contacting Supabase."""

import ssl
from io import StringIO
from unittest.mock import patch

import pytest
from alembic import command
from alembic.config import Config
from pydantic import ValidationError
from sqlalchemy import pool

from app.core.config import Settings
from app.db.connection import create_database_engine, database_schema, database_url


POOLER = "postgresql://postgres.example:p%40ss%2Fword@aws-0-example.pooler.supabase.com:5432/postgres"


def settings_for(url, schema=None):
    return Settings(
        _env_file=None,
        DATABASE_URL=url,
        DATABASE_SCHEMA=schema,
        JWT_SECRET_KEY="unit-tests-only",
        DEBUG=False,
    )


def test_supabase_session_pooler():
    settings = settings_for(POOLER)
    url = database_url(settings.DATABASE_URL)
    assert url.drivername == "postgresql+asyncpg"
    assert url.password == "p@ss/word"
    assert POOLER not in repr(settings)
    assert database_schema(settings) == "backend"
    with pytest.raises(ValueError, match="Session pooler"):
        database_url(POOLER.replace(":5432/", ":6543/"))


async def test_cloud_engines_verify_the_server_and_use_separate_pools():
    settings = settings_for(POOLER + "?sslmode=require")
    for migrations in (False, True):
        engine = create_database_engine(settings, migrations=migrations)
        try:
            assert isinstance(engine.pool, pool.NullPool) == migrations
            with patch("asyncpg.connect", side_effect=RuntimeError("intercepted")) as connect:
                with pytest.raises(RuntimeError, match="intercepted"):
                    async with engine.connect():
                        pytest.fail("Test must not connect to the network")
                context = connect.call_args.kwargs["ssl"]
                assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
                assert "sslmode" not in connect.call_args.kwargs
        finally:
            await engine.dispose()


def test_local_schema_and_driver_are_preserved():
    local = "postgresql+asyncpg://localhost:5432/example"
    assert database_schema(settings_for(local)) is None
    assert database_url(local).render_as_string() == local
    with pytest.raises(ValidationError):
        settings_for(local, schema="backend, public")


def test_migration_sql_uses_private_schema(monkeypatch):
    settings = settings_for(POOLER)
    monkeypatch.setattr("app.core.config.get_settings", lambda: settings)
    output = StringIO()
    command.upgrade(Config("alembic.ini", output_buffer=output), "head", sql=True)
    sql = output.getvalue()
    assert sql.index("CREATE SCHEMA IF NOT EXISTS backend") < sql.index("SET LOCAL search_path")
    assert sql.index("SET LOCAL search_path") < sql.index("CREATE TABLE users")
    assert POOLER not in sql
