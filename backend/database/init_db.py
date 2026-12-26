"""Database initialization script: enables pgvector and creates tables."""

import asyncio
import logging
import sys

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from backend.database.connection import close_db, engine
from backend.database.models import Base

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)


async def init_database() -> None:
    """Enable pgvector extension and create all ORM tables."""
    try:
        async with engine.begin() as conn:
            logger.info("Enabling pgvector extension if not present...")
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector;"))
            logger.info("Creating database tables...")
            await conn.run_sync(Base.metadata.create_all)
        logger.info("Database initialized successfully.")
    except SQLAlchemyError as exc:
        logger.error("SQLAlchemy error during database initialization: %s", exc)
        raise
    except OSError as exc:
        logger.error("Network/OS error connecting to PostgreSQL: %s", exc)
        raise
    finally:
        await close_db()


def main() -> None:
    """CLI entrypoint for database initialization."""
    try:
        asyncio.run(init_database())
    except Exception as exc:
        logger.error("Database initialization failed: %s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
