import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection
from sqlalchemy.schema import CreateSchema

from app.core.config import get_settings
from app.db.base import Base
from app.db.connection import create_database_engine, database_schema, database_url
import app.models  # Import all models so they register with Base.metadata


# Alembic configuration
config = context.config

# Configure Python logging
if config.config_file_name is not None and "connection" not in config.attributes:
    fileConfig(config.config_file_name)


# Load application settings
settings = get_settings()

# SQLAlchemy metadata containing all our models
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations without creating a database connection."""

    context.configure(
        url=database_url(settings.DATABASE_URL),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        schema = database_schema(settings)
        if schema:
            context.execute(CreateSchema(schema, if_not_exists=True))
            context.execute(f'SET LOCAL search_path TO "{schema}"')
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Configure and execute migrations using a database connection."""

    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Create an async database connection and run migrations."""

    connectable = create_database_engine(settings, migrations=True)
    try:
        async with connectable.begin() as connection:
            schema = database_schema(settings)
            if schema:
                await connection.execute(CreateSchema(schema, if_not_exists=True))
            await connection.run_sync(do_run_migrations)
    finally:
        await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations with a database connection."""

    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
elif "connection" in config.attributes:
    do_run_migrations(config.attributes["connection"])
else:
    run_migrations_online()
