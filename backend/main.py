"""FastAPI application entrypoint for WorkMate AI."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.api.routes.chat import router as chat_router
from backend.api.routes.health import router as health_router
from backend.api.routes.tickets import router as tickets_router
from backend.api.routes.voice import router as voice_router
from backend.core.config import get_settings
from backend.database.connection import close_db

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage application startup and clean database pool shutdown."""
    yield
    await close_db()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    application = FastAPI(
        title="WorkMate AI – Agentic HR & IT Helpdesk Assistant",
        version="0.1.0",
        description=(
            "FastAPI backend exposing WorkMate AI's guarded LangGraph agent, "
            "PostgreSQL pgvector RAG pipeline, and scoped FastMCP employee tools."
        ),
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "X-Demo-Session-Token"],
    )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(
        _request: Request, exc: Exception
    ) -> JSONResponse:
        logger.error("Unhandled application error: %s", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An unexpected internal error occurred."},
        )

    application.include_router(health_router)
    application.include_router(chat_router)
    application.include_router(tickets_router)
    application.include_router(voice_router)
    return application


app = create_app()
