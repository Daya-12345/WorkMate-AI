"""Safe, idempotent migration to align policy_chunks.embedding with EMBEDDING_DIMENSION."""

import asyncio
import logging
import sys

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from backend.core.config import get_settings
from backend.database.connection import close_db, engine

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)


async def migrate_vector_dimension() -> None:
    """Safely alter policy_chunks.embedding column to match configured EMBEDDING_DIMENSION."""
    settings = get_settings()
    target_dim = settings.EMBEDDING_DIMENSION
    target_type = f"vector({target_dim})"

    try:
        async with engine.begin() as conn:
            current_type = await conn.scalar(
                text(
                    "SELECT format_type(a.atttypid, a.atttypmod) "
                    "FROM pg_attribute a "
                    "JOIN pg_class c ON a.attrelid = c.oid "
                    "JOIN pg_namespace n ON c.relnamespace = n.oid "
                    "WHERE n.nspname = 'public' "
                    "  AND c.relname = 'policy_chunks' "
                    "  AND a.attname = 'embedding' "
                    "  AND NOT a.attisdropped;"
                )
            )
            if current_type is None:
                logger.warning("Column policy_chunks.embedding does not exist yet.")
                return

            if current_type == target_type:
                logger.info(
                    "policy_chunks.embedding is already %s; no migration needed.",
                    target_type,
                )
                return

            logger.info(
                "Migrating policy_chunks.embedding from %s to %s...",
                current_type,
                target_type,
            )
            await conn.execute(
                text(
                    f"ALTER TABLE policy_chunks "
                    f"ALTER COLUMN embedding TYPE vector({int(target_dim)});"
                )
            )
            logger.info(
                "Successfully migrated policy_chunks.embedding to %s.", target_type
            )
    except SQLAlchemyError as exc:
        logger.error("Database migration error: %s", exc)
        raise
    finally:
        await close_db()


def main() -> None:
    """CLI entrypoint for vector dimension migration."""
    try:
        asyncio.run(migrate_vector_dimension())
    except Exception as exc:
        logger.error("Migration failed: %s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
