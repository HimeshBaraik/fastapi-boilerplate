
from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.db.connection import create_database_engine


# Load application settings
settings = get_settings()


# Create the asynchronous SQLAlchemy engine
engine = create_database_engine(settings)

# Create a factory for database sessions
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    expire_on_commit=False,
)



async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Provide a database session for each request.

    The session is automatically closed after the request finishes.
    """

    async with AsyncSessionLocal() as session:
        yield session
