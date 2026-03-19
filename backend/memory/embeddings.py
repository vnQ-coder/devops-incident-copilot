"""Generate text embeddings via OpenRouter/OpenAI for incident memory."""
from __future__ import annotations

from typing import Any

import httpx

from app.config import get_settings
from utils.logging import get_logger

logger = get_logger(__name__)

EMBEDDING_DIMENSION = 1536  # text-embedding-3-small dimension


async def generate_embedding(text: str) -> list[float] | None:
    """Generate an embedding vector for the given text.

    Uses OpenAI embeddings API via OpenRouter.
    Returns None on failure (embedding is a nice-to-have, not critical).
    """
    settings = get_settings()
    if not settings.openrouter_api_key or settings.openrouter_api_key == "change_me":
        logger.warning("embeddings_disabled", reason="no_api_key")
        return None

    # Truncate to ~8K tokens (~32K chars)
    text = text[:32_000].strip()
    if not text:
        return None

    url = f"{settings.openrouter_base_url.rstrip('/')}/embeddings"
    headers = {
        "Authorization": f"Bearer {settings.openrouter_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": "openai/text-embedding-3-small",
        "input": text,
    }

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            embedding = data["data"][0]["embedding"]
            logger.info("embedding_generated", dimension=len(embedding))
            return embedding
    except Exception as e:
        logger.warning("embedding_failed", error=str(e))
        return None


def build_incident_text(
    summary: str,
    root_cause: str,
    severity: str = "",
    error_types: list[str] | None = None,
    service: str = "",
) -> str:
    """Build a text representation of an incident for embedding."""
    parts = []
    if severity:
        parts.append(f"Severity: {severity}")
    if service:
        parts.append(f"Service: {service}")
    if error_types:
        parts.append(f"Error types: {', '.join(error_types)}")
    if summary:
        parts.append(f"Summary: {summary}")
    if root_cause:
        parts.append(f"Root cause: {root_cause}")
    return "\n".join(parts)
