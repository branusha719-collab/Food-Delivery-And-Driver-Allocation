"""PII sanitization safeguard applied prior to GenAI prompts and responses."""
import re
from typing import Any

SENSITIVE_NORMALIZED_KEYS = frozenset({
    "email",
    "password",
    "passwordhash",
    "customerid",
    "driverid",
    "userid",
    "deliveryaddress",
    "address",
    "streetaddress",
    "phone",
    "phonenumber",
    "mobile",
    "mobilenumber",
    "token",
    "accesstoken",
    "refreshtoken",
    "jwt",
    "authorization",
    "secret",
    "apikey",
    "assignedby",
    "cancelledby",
    "cancellationreason",
    "customername",
    "drivername",
})

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# Database IDs (24 hex characters) can hold ten digits in a row; they are matched first and kept.
_PHONE_RE = re.compile(r"\b(?P<id>[0-9a-f]{24})\b|(?<!\d)(?:\+?\d[\d\s-]{8,13}\d)(?!\d)")
_GOOGLE_KEY_RE = re.compile(r"AIza[0-9A-Za-z_-]{20,}")
_JWT_RE = re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")
_BEARER_RE = re.compile(r"\bBearer\s+[A-Za-z0-9._-]{10,}", re.IGNORECASE)
_GENERIC_KEY_RE = re.compile(r"\bsk-[A-Za-z0-9_-]{16,}")


def _normalize_key(key: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(key).lower())


def sanitize_text(text: str) -> str:
    """Redact accidental emails, phone numbers, JWTs, bearer tokens, or API keys."""
    if not text:
        return ""
    cleaned = _GOOGLE_KEY_RE.sub("[REDACTED_KEY]", text)
    cleaned = _GENERIC_KEY_RE.sub("[REDACTED_KEY]", cleaned)
    cleaned = _JWT_RE.sub("[REDACTED_TOKEN]", cleaned)
    cleaned = _BEARER_RE.sub("Bearer [REDACTED_TOKEN]", cleaned)
    cleaned = _EMAIL_RE.sub("[REDACTED_EMAIL]", cleaned)
    cleaned = _PHONE_RE.sub(lambda m: m["id"] or "[REDACTED_PHONE]", cleaned)
    return cleaned


def sanitize_facts(value: Any) -> Any:
    """
    Recursively strip sensitive database keys (case- and separator-insensitive)
    and redact PII patterns from structured payloads before prompting or returning.
    """
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if _normalize_key(k) in SENSITIVE_NORMALIZED_KEYS:
                continue
            out[k] = sanitize_facts(v)
        return out
    if isinstance(value, list):
        return [sanitize_facts(item) for item in value]
    if isinstance(value, str):
        return sanitize_text(value)
    return value
