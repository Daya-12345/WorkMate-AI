"""Health and readiness endpoints."""

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.schemas.chat import HealthResponse, ReadinessResponse
from backend.core.config import get_settings
from backend.database.connection import get_db

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Return basic application liveness status."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        app_name=settings.APP_NAME,
        environment=settings.APP_ENV,
    )


@router.get("/ready", response_model=ReadinessResponse)
async def readiness_check(db: AsyncSession = Depends(get_db)) -> ReadinessResponse:
    """Verify PostgreSQL connectivity and pgvector availability without exposing secrets."""
    try:
        ping = await db.execute(text("SELECT 1;"))
        if ping.scalar() != 1:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database connectivity check failed.",
            )

        ext = await db.scalar(
            text("SELECT extname FROM pg_extension WHERE extname = 'vector';")
        )
        if ext != "vector":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Required vector extension is unavailable.",
            )

        return ReadinessResponse(
            status="ready",
            database="connected",
            pgvector="enabled",
        )
    except HTTPException:
        raise
    except (SQLAlchemyError, OSError) as exc:
        logger.error("Readiness check failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Essential database dependency is unavailable.",
        ) from exc
