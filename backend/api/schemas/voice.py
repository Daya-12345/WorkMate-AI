"""Pydantic schemas for voice transcription and synthesis endpoints."""

from pydantic import BaseModel, Field


class TranscribeResponse(BaseModel):
    """Response returned by POST /api/v1/voice/transcribe."""

    transcript: str
    provider: str = "groq"
    model: str


class SynthesizeRequest(BaseModel):
    """Request body for POST /api/v1/voice/synthesize."""

    text: str = Field(..., min_length=1, description="Assistant text to synthesize")
