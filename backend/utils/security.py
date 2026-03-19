"""File upload validation and input sanitization."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fastapi import UploadFile

ALLOWED_CONTENT_TYPES = frozenset(
    {"text/plain", "application/octet-stream", "text/x-log"}
)
MAX_FILENAME_LENGTH = 255
# Sanitization: max chars of log content we ever pass to AI (Phase 3+)
MAX_LOG_CONTENT_CHARS = 500_000


def validate_file_extension(filename: str, allowed_extensions: list[str]) -> None:
    """Raise ValueError if filename extension is not allowed."""
    if not filename or not filename.strip():
        raise ValueError("Filename is required")
    if len(filename) > MAX_FILENAME_LENGTH:
        raise ValueError("Filename too long")
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in allowed_extensions:
        raise ValueError(f"File type not allowed. Allowed: {', '.join(allowed_extensions)}")


def validate_file_size(size: int, max_bytes: int) -> None:
    """Raise ValueError if size exceeds max_bytes."""
    if size < 0:
        raise ValueError("Invalid file size")
    if size > max_bytes:
        raise ValueError(f"File too large. Maximum size: {max_bytes} bytes")


def sanitize_log_content(content: str, max_chars: int = MAX_LOG_CONTENT_CHARS) -> str:
    """Strip null bytes and limit length. Safe for sending to LLM."""
    if not content:
        return ""
    # Strip null bytes and other control characters that can break parsing
    cleaned = "".join(c for c in content if c != "\x00")
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars] + "\n[... truncated ...]"
    return cleaned


async def read_upload_safe(file: UploadFile, max_bytes: int) -> bytes:
    """Read upload file up to max_bytes; raise ValueError if too large."""
    chunk_size = 64 * 1024
    total = 0
    chunks: list[bytes] = []
    while True:
        chunk = await file.read(chunk_size)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise ValueError(f"File too large. Maximum size: {max_bytes} bytes")
        chunks.append(chunk)
    return b"".join(chunks)
