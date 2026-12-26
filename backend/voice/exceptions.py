"""Custom exceptions for voice STT and TTS providers."""


class VoiceValidationError(ValueError):
    """Raised when uploaded audio or synthesis text fails validation."""

    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


class VoiceConfigError(RuntimeError):
    """Raised when required voice provider configuration is missing."""


class VoiceProviderError(RuntimeError):
    """Raised when an external voice provider request fails."""

    def __init__(self, message: str, status_code: int = 503) -> None:
        super().__init__(message)
        self.status_code = status_code
