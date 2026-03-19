"""Step 1: Log Cleaner — normalize encoding, strip noise, truncate. Pure string ops, no LLM."""
from __future__ import annotations

import re

from ai.state import AnalysisState
from utils.logging import get_logger

logger = get_logger(__name__)

MAX_CLEANED_CHARS = 30_000


async def cleaner_node(state: AnalysisState) -> dict:
    """Clean raw log with fast string ops — no LLM call needed for normalization."""
    logger.info("analyze_phase", phase="cleaner", step="start")
    raw = (state.get("raw_log") or "").strip()
    if not raw:
        logger.warning("analyze_phase", phase="cleaner", step="end", reason="no_raw_log")
        return {"cleaned_log": "", "error": "No raw log content"}

    cleaned = raw.replace("\x00", " ")
    cleaned = re.sub(r"\r\n", "\n", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    lines = cleaned.split("\n")
    lines = [line.rstrip() for line in lines]
    cleaned = "\n".join(lines)

    if len(cleaned) > MAX_CLEANED_CHARS:
        cleaned = cleaned[:MAX_CLEANED_CHARS] + "\n[... truncated to 30K chars ...]"

    logger.info("analyze_phase", phase="cleaner", step="end", chars=len(cleaned))
    return {"cleaned_log": cleaned}
