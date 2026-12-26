"""Safe security audit logging without sensitive values."""

from datetime import datetime, timezone
import logging

security_logger = logging.getLogger("workmate.security.audit")


def log_security_event(
    event_type: str,
    detection_category: str,
    severity: str,
    blocked: bool,
    conversation_id: str | None = None,
) -> None:
    """Log a structured security audit event without ever recording sensitive values."""
    payload = {
        "event_type": event_type,
        "detection_category": detection_category,
        "severity": severity,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "blocked": blocked,
        "conversation_id": conversation_id or "unknown",
    }
    security_logger.warning("SECURITY_EVENT %s", payload)
