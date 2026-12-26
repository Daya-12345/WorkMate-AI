"""ElevenLabs Text-to-Speech service with output guardrail enforcement."""

import logging
from typing import Any

import httpx

from backend.core.config import get_settings
from backend.guardrails.guardrail_service import run_output_guardrails
from backend.voice.exceptions import (
    VoiceConfigError,
    VoiceProviderError,
    VoiceValidationError,
)

logger = logging.getLogger(__name__)

ELEVENLABS_TTS_BASE_URL = "https://api.elevenlabs.io/v1/text-to-speech"


async def synthesize_speech(
    text: str,
    http_client: httpx.AsyncClient | None = None,
) -> bytes:
    """Validate/redact text and synthesize audio/mpeg via ElevenLabs."""
    settings = get_settings()
    cleaned = (text or "").strip()
    if not cleaned:
        raise VoiceValidationError("Text for speech synthesis cannot be empty.")

    if len(cleaned) > settings.VOICE_MAX_TEXT_LENGTH:
        raise VoiceValidationError(
            f"Text exceeds maximum allowed length of {settings.VOICE_MAX_TEXT_LENGTH} characters."
        )

    # Enforce output validation and PII redaction before sending text to external TTS.
    guard = run_output_guardrails(response_text=cleaned)
    safe_text = guard.sanitized_answer

    api_key = settings.ELEVENLABS_API_KEY.strip()
    voice_id = settings.ELEVENLABS_VOICE_ID.strip()
    if not api_key or not voice_id:
        raise VoiceConfigError(
            "ElevenLabs TTS is not fully configured (ELEVENLABS_API_KEY / ELEVENLABS_VOICE_ID)."
        )

    url = f"{ELEVENLABS_TTS_BASE_URL}/{voice_id}"
    headers = {
        "xi-api-key": api_key,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }
    payload: dict[str, Any] = {
        "text": safe_text,
        "model_id": settings.ELEVENLABS_MODEL_ID,
    }

    async def _do_request(client: httpx.AsyncClient) -> httpx.Response:
        return await client.post(
            url,
            headers=headers,
            json=payload,
            params={"output_format": "mp3_44100_128"},
        )

    try:
        if http_client is not None:
            response = await _do_request(http_client)
        else:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await _do_request(client)
    except httpx.HTTPError as exc:
        logger.error("ElevenLabs HTTP request failed: %s", type(exc).__name__)
        raise VoiceProviderError(
            "Text-to-speech provider is currently unreachable.",
            status_code=503,
        ) from exc

    if response.status_code in {401, 403}:
        logger.error("ElevenLabs authentication error (status %d).", response.status_code)
        raise VoiceProviderError(
            "Text-to-speech provider authentication failed.",
            status_code=503,
        )

    if response.status_code == 402:
        logger.warning("ElevenLabs returned 402 payment_required (likely a library voice on free tier).")
        raise VoiceProviderError(
            "Selected ElevenLabs voice requires a paid plan. Use a premade voice ID on the free tier.",
            status_code=402,
        )

    if response.status_code == 429:
        logger.warning("ElevenLabs quota or rate limit reached.")
        raise VoiceProviderError(
            "Text-to-speech quota or rate limit exceeded.",
            status_code=429,
        )

    if response.status_code >= 400:
        logger.error("ElevenLabs returned error status %d.", response.status_code)
        raise VoiceProviderError(
            "Text-to-speech synthesis failed.",
            status_code=503,
        )

    if not response.content:
        raise VoiceProviderError(
            "Text-to-speech provider returned empty audio.",
            status_code=503,
        )

    return response.content
