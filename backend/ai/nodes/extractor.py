"""Step 3: Pattern Extractor — stack traces, timestamps, services, error codes."""
from __future__ import annotations

import time

from ai.openrouter_client import chat_completion_json
from ai.state import AnalysisState
from utils.logging import get_logger

logger = get_logger(__name__)

EXTRACTOR_SYSTEM = """You are a log pattern extractor. Given cleaned log text and severity/error_types, output a JSON object with:
- "stack_traces": array of strings (each a snippet of a stack trace found in the log, or empty array)
- "error_codes": array of strings (e.g. "EAGAIN", "404", "500")
- "timestamps": array of strings (representative timestamps from the log)
- "services": array of strings (service/component names mentioned: e.g. "nginx", "postgres", "app")
- "repeated_lines": array of strings (lines that appear multiple times, summarized)
Output only valid JSON, no markdown."""

EMPTY_PATTERNS = {
    "stack_traces": [],
    "error_codes": [],
    "timestamps": [],
    "services": [],
    "repeated_lines": [],
}


async def extractor_node(state: AnalysisState) -> dict:
    """Extract patterns; write patterns to state."""
    logger.info("analyze_phase", phase="extractor", step="start")
    cleaned = state.get("cleaned_log") or ""
    classification = state.get("classification") or {}
    if not cleaned:
        logger.warning("analyze_phase", phase="extractor", step="end", reason="no_cleaned_log")
        return {"patterns": {**EMPTY_PATTERNS}}

    sample = cleaned[:8000]
    user_content = (
        f"Severity: {classification.get('severity', 'unknown')}. "
        f"Error types: {classification.get('error_types', [])}.\n\nLog:\n{sample}"
    )
    t0 = time.monotonic()
    try:
        out = await chat_completion_json(
            [{"role": "system", "content": EXTRACTOR_SYSTEM}, {"role": "user", "content": user_content}],
            temperature=0,
            max_tokens=1024,
        )
        patterns = {}
        for key in EMPTY_PATTERNS:
            val = out.get(key) or []
            patterns[key] = val if isinstance(val, list) else []
        elapsed = round(time.monotonic() - t0, 2)
        logger.info("analyze_phase", phase="extractor", step="end", elapsed_s=elapsed)
        return {"patterns": patterns}
    except Exception as e:
        elapsed = round(time.monotonic() - t0, 2)
        logger.warning("analyze_phase", phase="extractor", step="end", elapsed_s=elapsed, error=str(e))
        return {"patterns": {**EMPTY_PATTERNS}, "error": str(e)}
