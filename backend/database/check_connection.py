"""Database connectivity, pgvector extension, and schema validation script."""

import asyncio
import logging
import sys

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from backend.database.connection import close_db, engine

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

EXPECTED_TABLES: tuple[str, ...] = (
    "employees",
    "leave_balances",
    "leave_history",
    "policy_documents",
    "policy_chunks",
)


async def verify_database() -> bool:
    """Verify PostgreSQL connectivity, pgvector extension, and required tables."""
    try:
        async with engine.connect() as conn:
            # 1. Verify connection
            result = await conn.execute(text("SELECT 1;"))
            if result.scalar() != 1:
                logger.error("PostgreSQL connection check failed.")
                return False
            logger.info("PostgreSQL connection verified.")

            # 2. Verify pgvector extension
            ext_result = await conn.execute(
                text("SELECT extname FROM pg_extension WHERE extname = 'vector';")
            )
            if ext_result.scalar() != "vector":
                logger.error("pgvector extension is NOT enabled in this database.")
                return False
            logger.info("pgvector extension verified.")

            # 3. Verify all expected tables exist
            tables_result = await conn.execute(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'public';"
                )
            )
            existing_tables = {row[0] for row in tables_result.fetchall()}
            missing_tables = [t for t in EXPECTED_TABLES if t not in existing_tables]

            if missing_tables:
                logger.error("Missing expected tables: %s", ", ".join(missing_tables))
                return False

            logger.info(
                "All expected tables verified: %s", ", ".join(EXPECTED_TABLES)
            )
            return True
    except SQLAlchemyError as exc:
        logger.error("SQLAlchemy error during database verification: %s", exc)
        return False
    except OSError as exc:
        logger.error("Could not reach PostgreSQL server: %s", exc)
        return False
    finally:
        await close_db()


def main() -> None:
    """CLI entrypoint for database verification."""
    ok = asyncio.run(verify_database())
    if ok:
        print("SUCCESS: PostgreSQL, pgvector, and all expected tables are ready.")
        sys.exit(0)
    print("ERROR: Database verification failed. Check logs above for details.")
    sys.exit(1)


if __name__ == "__main__":
    main()
