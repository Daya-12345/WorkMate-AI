"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Known embedding model output dimensions to keep DB vector columns aligned.
EMBEDDING_MODEL_DIMENSIONS: dict[str, int] = {
    "sentence-transformers/all-MiniLM-L6-v2": 384,
    "all-MiniLM-L6-v2": 384,
    "BAAI/bge-small-en-v1.5": 384,
    "BAAI/bge-base-en-v1.5": 768,
}


class Settings(BaseSettings):
    """Centralized application settings backed by environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    APP_NAME: str = "WorkMate AI"
    APP_ENV: str = "development"
    APP_PORT: int = 8000
    LOG_LEVEL: str = "INFO"

    # LLM (Groq) & Local Embeddings (Sentence Transformers)
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "openai/gpt-oss-120b"
    GROQ_STT_MODEL: str = "whisper-large-v3-turbo"
    EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    EMBEDDING_DIMENSION: int = Field(default=384, gt=0)

    # Voice Processing (ElevenLabs TTS & Limits)
    ELEVENLABS_API_KEY: str = ""
    ELEVENLABS_VOICE_ID: str = ""
    ELEVENLABS_MODEL_ID: str = "eleven_multilingual_v2"
    VOICE_MAX_UPLOAD_MB: int = Field(default=10, gt=0)
    VOICE_MAX_TEXT_LENGTH: int = Field(default=2000, gt=0)

    # Monday.com IT Support Tickets Integration
    MONDAY_API_TOKEN: str = ""
    MONDAY_BOARD_ID: str = ""
    MONDAY_API_URL: str = "https://api.monday.com/v2"
    MONDAY_API_VERSION: str = "2024-10"
    MONDAY_TIMEOUT_SECONDS: float = Field(default=15.0, gt=0.0)

    # RAG Pipeline
    POLICIES_DIR: str = "data/policies"
    RAG_CHUNK_SIZE: int = Field(default=600, gt=0)
    RAG_CHUNK_OVERLAP: int = Field(default=100, ge=0)
    RAG_TOP_K: int = Field(default=4, gt=0)
    RAG_RELEVANCE_THRESHOLD: float = Field(default=0.25, ge=0.0, le=1.0)

    # MCP Server (FastMCP)
    MCP_SERVER_HOST: str = "localhost"
    MCP_SERVER_PORT: int = 8001
    MCP_TRANSPORT: str = "sse"

    # Security Guardrails
    ENABLE_PROMPT_INJECTION_GUARD: bool = True
    ENABLE_PII_REDACTION: bool = True
    ALLOWED_TOPICS: str = "hr,it"
    MAX_INPUT_LENGTH: int = Field(default=2000, gt=0)

    # CORS (explicit origins for local frontend development)
    CORS_ALLOWED_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # PostgreSQL + pgvector
    POSTGRES_USER: str = "workmate_user"
    POSTGRES_PASSWORD: str = ""
    POSTGRES_DB: str = "workmate_db"
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    DATABASE_URL: str | None = None

    @model_validator(mode="after")
    def validate_embedding_dimension(self) -> "Settings":
        """Ensure configured embedding dimension matches known model output size."""
        expected_dim = EMBEDDING_MODEL_DIMENSIONS.get(self.EMBEDDING_MODEL)
        if expected_dim is not None and self.EMBEDDING_DIMENSION != expected_dim:
            raise ValueError(
                f"EMBEDDING_DIMENSION ({self.EMBEDDING_DIMENSION}) does not match "
                f"model '{self.EMBEDDING_MODEL}' output dimension ({expected_dim})."
            )
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins, rejecting wildcard '*'."""
        origins = [
            o.strip()
            for o in self.CORS_ALLOWED_ORIGINS.split(",")
            if o.strip() and o.strip() != "*"
        ]
        return origins

    @property
    def mcp_server_url(self) -> str:
        """Return the HTTP/SSE endpoint URL for the FastMCP server."""
        path = "/sse" if self.MCP_TRANSPORT.lower() == "sse" else "/mcp"
        return f"http://{self.MCP_SERVER_HOST}:{self.MCP_SERVER_PORT}{path}"

    @property
    def async_database_url(self) -> str:
        """Return an asyncpg-compatible PostgreSQL connection URL."""
        if self.DATABASE_URL:
            if self.DATABASE_URL.startswith("postgresql+psycopg://"):
                return self.DATABASE_URL.replace(
                    "postgresql+psycopg://", "postgresql+asyncpg://", 1
                )
            if self.DATABASE_URL.startswith("postgresql://"):
                return self.DATABASE_URL.replace(
                    "postgresql://", "postgresql+asyncpg://", 1
                )
            return self.DATABASE_URL

        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
