"""Groq Whisper Speech-to-Text service (in-memory, no permanent audio storage)."""

import logging
from pathlib import Path
from typing import Any

from groq import Groq

from backend.core.config import get_settings
from backend.voice.exceptions import (
    VoiceConfigError,
    VoiceProviderError,
    VoiceValidationError,
)

logger = logging.getLogger(__name__)

ALLOWED_AUDIO_EXTENSIONS: frozenset[str] = frozenset(
    {".webm", ".wav", ".mp3", ".m4a", ".ogg"}
)

ALLOWED_AUDIO_MIME_TYPES: frozenset[str] = frozenset(
    {
        "audio/webm",
        "video/webm",
        "audio/wav",
        "audio/x-wav",
        "audio/wave",
        "audio/mpeg",
        "audio/mp3",
        "audio/mp4",
        "audio/m4a",
        "audio/x-m4a",
        "audio/ogg",
        "application/ogg",
    }
)


def _normalize_mime(content_type: str | None) -> str:
    if not content_type:
        return ""
    return content_type.split(";", 1)[0].strip().lower()


def validate_audio_upload(
    audio_bytes: bytes,
    filename: str | None,
    content_type: str | None,
    max_upload_mb: int | None = None,
) -> str:
    """Validate audio payload size, non-emptiness, and format; return safe filename."""
    if not audio_bytes:
        raise VoiceValidationError("Uploaded audio file is empty.", status_code=422)

    settings = get_settings()
    limit_mb = max_upload_mb if max_upload_mb is not None else settings.VOICE_MAX_UPLOAD_MB
    max_bytes = limit_mb * 1024 * 1024
    if len(audio_bytes) > max_bytes:
        raise VoiceValidationError(
            f"Audio file exceeds maximum allowed size of {limit_mb} MB.",
            status_code=413,
        )

    ext = Path(filename or "").suffix.lower()
    mime = _normalize_mime(content_type)

    ext_ok = ext in ALLOWED_AUDIO_EXTENSIONS
    mime_ok = mime in ALLOWED_AUDIO_MIME_TYPES if mime else False

    if not ext_ok and not mime_ok:
        raise VoiceValidationError(
            "Unsupported audio format. Supported formats: webm, wav, mp3, m4a, ogg.",
            status_code=422,
        )

    safe_ext = ext if ext_ok else ".webm"
    return f"audio{safe_ext}"


def transcribe_audio(
    audio_bytes: bytes,
    filename: str | None = None,
    content_type: str | None = None,
    language: str | None = None,
    groq_client: Any | None = None,
) -> tuple[str, str]:
    """Transcribe in-memory audio bytes via Groq Whisper without storing audio."""
    settings = get_settings()
    safe_filename = validate_audio_upload(
        audio_bytes=audio_bytes,
        filename=filename,
        content_type=content_type,
        max_upload_mb=settings.VOICE_MAX_UPLOAD_MB,
    )

    if groq_client is None and not settings.GROQ_API_KEY.strip():
        raise VoiceConfigError("GROQ_API_KEY is not configured for speech-to-text.")

    client = groq_client or Groq(api_key=settings.GROQ_API_KEY)
    model_name = settings.GROQ_STT_MODEL

    kwargs: dict[str, Any] = {
        "file": (safe_filename, audio_bytes),
        "model": model_name,
        "response_format": "json",
    }
    if language and language.strip():
        # Groq Whisper accepts ISO-639-1 (e.g. "en" from "en-IN").
        kwargs["language"] = language.strip().split("-")[0].lower()

    try:
        result = client.audio.transcriptions.create(**kwargs)
        text = getattr(result, "text", None)
        if text is None and isinstance(result, dict):
            text = result.get("text")
        transcript = (text or "").strip()
        if not transcript:
            raise VoiceValidationError(
                "No speech could be transcribed from the audio.", status_code=422
            )
        return transcript, model_name
    except VoiceValidationError:
        raise
    except Exception as exc:
        logger.error("Groq STT transcription failed: %s", type(exc).__name__)
        raise VoiceProviderError(
            "Speech-to-text service is temporarily unavailable.",
            status_code=503,
        ) from exc
