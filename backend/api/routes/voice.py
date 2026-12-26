"""Voice API endpoints for Groq Whisper STT and ElevenLabs TTS."""

import logging

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile, status

from backend.api.schemas.voice import SynthesizeRequest, TranscribeResponse
from backend.voice.exceptions import (
    VoiceConfigError,
    VoiceProviderError,
    VoiceValidationError,
)
from backend.voice.stt import transcribe_audio
from backend.voice.tts import synthesize_speech

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/voice", tags=["Voice"])


@router.post("/transcribe", response_model=TranscribeResponse)
async def transcribe_endpoint(
    file: UploadFile = File(...),
    language: str | None = Form(default=None),
) -> TranscribeResponse:
    """Transcribe uploaded audio in memory using Groq Whisper."""
    try:
        audio_bytes = await file.read()
        transcript, model_name = transcribe_audio(
            audio_bytes=audio_bytes,
            filename=file.filename,
            content_type=file.content_type,
            language=language,
        )
        return TranscribeResponse(
            transcript=transcript,
            provider="groq",
            model=model_name,
        )
    except VoiceValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except VoiceConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except VoiceProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Unexpected transcribe error: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred during audio transcription.",
        ) from exc


@router.post("/synthesize")
async def synthesize_endpoint(payload: SynthesizeRequest) -> Response:
    """Synthesize assistant text to audio/mpeg using ElevenLabs."""
    try:
        audio_bytes = await synthesize_speech(text=payload.text)
        return Response(
            content=audio_bytes,
            media_type="audio/mpeg",
            headers={"X-Voice-Provider": "elevenlabs"},
        )
    except VoiceValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except VoiceConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except VoiceProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("Unexpected synthesize error: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred during speech synthesis.",
        ) from exc
