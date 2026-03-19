"""Fernet-based encryption for sensitive connector credentials.

Secrets (API keys, passwords, tokens) are encrypted at rest in the JSONB config column.
The encryption key is derived from JWT_SECRET_KEY (or a dedicated ENCRYPTION_KEY env var).
"""
from __future__ import annotations

import base64
import hashlib
import json
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from app.config import get_settings
from utils.logging import get_logger

logger = get_logger(__name__)

# Keys that contain sensitive data and should be encrypted
SENSITIVE_KEYS = {
    "api_key", "api_secret", "secret_key", "password", "token",
    "access_key", "secret_access_key", "webhook_url", "smtp_password",
    "aws_access_key_id", "aws_secret_access_key", "dd_api_key", "dd_app_key",
}

_ENCRYPTED_PREFIX = "enc::"


def _get_fernet() -> Fernet:
    """Derive a Fernet key from the app's secret key."""
    settings = get_settings()
    secret = (settings.jwt_secret_key or "fallback-dev-key").encode()
    # Fernet requires a 32-byte URL-safe base64-encoded key
    key_bytes = hashlib.sha256(secret).digest()
    fernet_key = base64.urlsafe_b64encode(key_bytes)
    return Fernet(fernet_key)


def encrypt_value(value: str) -> str:
    """Encrypt a single string value. Returns 'enc::...' prefixed ciphertext."""
    if not value or value.startswith(_ENCRYPTED_PREFIX):
        return value  # Already encrypted or empty
    f = _get_fernet()
    encrypted = f.encrypt(value.encode()).decode()
    return f"{_ENCRYPTED_PREFIX}{encrypted}"


def decrypt_value(value: str) -> str:
    """Decrypt a single 'enc::...' prefixed value. Returns plaintext."""
    if not value or not value.startswith(_ENCRYPTED_PREFIX):
        return value  # Not encrypted
    f = _get_fernet()
    try:
        ciphertext = value[len(_ENCRYPTED_PREFIX):]
        return f.decrypt(ciphertext.encode()).decode()
    except InvalidToken:
        logger.warning("decrypt_failed", hint="Encryption key may have changed")
        return ""


def encrypt_config(config: dict[str, Any]) -> dict[str, Any]:
    """Encrypt sensitive keys in a config dict before storing in DB."""
    result = {}
    for key, value in config.items():
        if isinstance(value, str) and _is_sensitive_key(key):
            result[key] = encrypt_value(value)
        elif isinstance(value, dict):
            result[key] = encrypt_config(value)
        else:
            result[key] = value
    return result


def decrypt_config(config: dict[str, Any]) -> dict[str, Any]:
    """Decrypt sensitive keys in a config dict after reading from DB."""
    result = {}
    for key, value in config.items():
        if isinstance(value, str) and value.startswith(_ENCRYPTED_PREFIX):
            result[key] = decrypt_value(value)
        elif isinstance(value, dict):
            result[key] = decrypt_config(value)
        else:
            result[key] = value
    return result


def mask_config(config: dict[str, Any]) -> dict[str, Any]:
    """Mask sensitive values for API responses (e.g., 'sk-or-***')."""
    result = {}
    for key, value in config.items():
        if isinstance(value, str) and _is_sensitive_key(key):
            if value.startswith(_ENCRYPTED_PREFIX):
                result[key] = "***encrypted***"
            elif len(value) > 6:
                result[key] = value[:4] + "***" + value[-2:]
            else:
                result[key] = "***"
        elif isinstance(value, dict):
            result[key] = mask_config(value)
        else:
            result[key] = value
    return result


def _is_sensitive_key(key: str) -> bool:
    """Check if a config key is sensitive."""
    key_lower = key.lower()
    return any(s in key_lower for s in SENSITIVE_KEYS)
