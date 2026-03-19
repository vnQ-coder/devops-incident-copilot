"""Async OpenRouter HTTP client for chat completions with retry logic."""
from __future__ import annotations

import asyncio
import json
import time
from typing import Any

import httpx

from app.config import get_settings
from utils.logging import get_logger

logger = get_logger(__name__)

_client: httpx.AsyncClient | None = None

MAX_RETRIES = 2
RETRY_BACKOFF_BASE = 1.0  # seconds


def _get_client() -> httpx.AsyncClient:
    """Return a module-level reusable AsyncClient (connection pooling + keep-alive)."""
    global _client
    if _client is None or _client.is_closed:
        settings = get_settings()
        _client = httpx.AsyncClient(
            timeout=httpx.Timeout(
                # Your logs show connection timeouts around ~10s.
                # Widening the connect timeout reduces retry thrash and total latency.
                connect=20.0,
                read=float(settings.openrouter_timeout_s),
                write=10.0,
                pool=10.0,
            ),
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
        )
    return _client


async def chat_completion(
    messages: list[dict[str, str]],
    *,
    temperature: float = 0,
    max_tokens: int = 4096,
) -> str:
    """
    Call OpenRouter chat completions with retry logic; return assistant content as string.
    Retries on timeout and 5xx errors up to MAX_RETRIES times with exponential backoff.
    """
    settings = get_settings()
    if not settings.openrouter_api_key or settings.openrouter_api_key == "change_me":
        raise ValueError("OPENROUTER_API_KEY is not set or invalid")

    url = f"{settings.openrouter_base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.openrouter_api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://devops-incident-copilot.local",
    }
    payload: dict[str, Any] = {
        "model": settings.openrouter_model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    last_error: Exception | None = None
    for attempt in range(MAX_RETRIES):
        t0 = time.monotonic()
        client = _get_client()
        try:
            response = await client.post(url, json=payload, headers=headers)
            elapsed = round(time.monotonic() - t0, 2)
            logger.info(
                "openrouter_call",
                status=response.status_code,
                elapsed_s=elapsed,
                model=settings.openrouter_model,
                attempt=attempt + 1,
            )
            response.raise_for_status()

            data = response.json()
            choices = data.get("choices") or []
            if not choices:
                raise ValueError("OpenRouter returned no choices")
            content = (choices[0].get("message") or {}).get("content") or ""
            return content.strip()

        except httpx.TimeoutException as e:
            elapsed = round(time.monotonic() - t0, 2)
            last_error = e
            logger.warning(
                "openrouter_timeout",
                elapsed_s=elapsed,
                attempt=attempt + 1,
                max_retries=MAX_RETRIES,
                error=str(e),
            )
        except httpx.HTTPStatusError as e:
            elapsed = round(time.monotonic() - t0, 2)
            last_error = e
            # Only retry on 5xx (server errors) and 429 (rate limit)
            if e.response.status_code < 500 and e.response.status_code != 429:
                logger.error(
                    "openrouter_http_error",
                    status=e.response.status_code,
                    elapsed_s=elapsed,
                    body=e.response.text[:500],
                )
                raise
            logger.warning(
                "openrouter_retryable_error",
                status=e.response.status_code,
                elapsed_s=elapsed,
                attempt=attempt + 1,
                max_retries=MAX_RETRIES,
            )

        # Exponential backoff before retry
        if attempt < MAX_RETRIES - 1:
            wait = RETRY_BACKOFF_BASE * (2 ** attempt)
            logger.info("openrouter_retry_wait", wait_s=wait, next_attempt=attempt + 2)
            await asyncio.sleep(wait)

    # All retries exhausted
    logger.error("openrouter_all_retries_failed", max_retries=MAX_RETRIES)
    raise last_error or RuntimeError("OpenRouter call failed after all retries")


async def chat_completion_json(
    messages: list[dict[str, str]],
    *,
    temperature: float = 0,
    max_tokens: int = 4096,
) -> dict[str, Any]:
    """Call chat_completion and parse the response as JSON."""
    text = await chat_completion(messages, temperature=temperature, max_tokens=max_tokens)
    # Strip markdown code fences if present
    if "```json" in text:
        start = text.index("```json") + 7
        end = text.find("```", start)
        text = text[start:end].strip() if end != -1 else text[start:].strip()
    elif "```" in text:
        start = text.index("```") + 3
        end = text.find("```", start)
        text = text[start:end].strip() if end != -1 else text[start:].strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        logger.warning("openrouter_json_parse_failed", text_preview=text[:300])
        raise
