"""Step 2: Error Classifier — severity and error type labels."""
from __future__ import annotations

import time

from ai.openrouter_client import chat_completion_json
from ai.state import AnalysisState
from utils.logging import get_logger

logger = get_logger(__name__)

CLASSIFIER_SYSTEM = """You are a log severity classifier. Given cleaned log text, output a JSON object with exactly these keys:
- "severity": one of "critical", "high", "medium", "low"
- "error_types": array of short labels (e.g. ["ConnectionRefused", "OutOfMemory"]). Use empty array if none.
Output only valid JSON, no markdown, no explanation."""


async def classifier_node(state: AnalysisState) -> dict:
    """Classify log severity; write classification to state."""
    logger.info("analyze_phase", phase="classifier", step="start")
    cleaned = state.get("cleaned_log") or ""
    if not cleaned:
        logger.warning("analyze_phase", phase="classifier", step="end", reason="no_cleaned_log")
        return {"classification": {"severity": "low", "error_types": []}, "error": "No cleaned log"}

    sample = cleaned[:6000]
    user_content = f"Classify this log:\n\n{sample}"
    t0 = time.monotonic()
    try:
        out = await chat_completion_json(
            [{"role": "system", "content": CLASSIFIER_SYSTEM}, {"role": "user", "content": user_content}],
            temperature=0,
            max_tokens=256,
        )
        elapsed = round(time.monotonic() - t0, 2)
        severity = (out.get("severity") or "medium").lower()
        if severity not in ("critical", "high", "medium", "low"):
            severity = "medium"
        error_types = out.get("error_types")
        if not isinstance(error_types, list):
            error_types = []
        logger.info("analyze_phase", phase="classifier", step="end", elapsed_s=elapsed, severity=severity)
        return {"classification": {"severity": severity, "error_types": error_types}}
    except Exception as e:
        elapsed = round(time.monotonic() - t0, 2)
        logger.warning("analyze_phase", phase="classifier", step="end", elapsed_s=elapsed, error=str(e))
        return {"classification": {"severity": "medium", "error_types": []}, "error": str(e)}
