"""Step 2: Unified Analyzer — classification, extraction, and root cause in one LLM call."""
from __future__ import annotations

import time

from ai.openrouter_client import chat_completion_json
from ai.state import AnalysisState
from utils.logging import get_logger

logger = get_logger(__name__)

ANALYZER_SYSTEM = """You are an expert DevOps log analyzer. Given a cleaned log, perform ALL of the following in a single analysis and return a JSON object with exactly these keys:

1. "severity": one of "critical", "high", "medium", "low"
2. "error_types": array of short labels (e.g. ["ConnectionRefused", "OutOfMemory"]). Empty array if none.
3. "stack_traces": array of strings — key stack trace snippets found in the log. Empty array if none.
4. "error_codes": array of strings (e.g. "EAGAIN", "404", "500"). Empty array if none.
5. "timestamps": array of strings — representative timestamps from the log. Empty array if none.
6. "services": array of strings — service/component names mentioned (e.g. "nginx", "postgres"). Empty array if none.
7. "repeated_lines": array of strings — lines that appear multiple times, summarized. Empty array if none.
8. "root_cause": string — concise root cause description based only on log evidence. Say "Unable to determine root cause from available evidence" if unclear.
9. "evidence": array of strings — short log snippets or facts supporting the root cause. Empty array if none.

Be precise. Do not hallucinate. Base analysis only on log evidence.
Output only valid JSON, no markdown, no explanation."""

EMPTY_ANALYSIS = {
    "severity": "medium",
    "error_types": [],
    "stack_traces": [],
    "error_codes": [],
    "timestamps": [],
    "services": [],
    "repeated_lines": [],
    "root_cause": "Unable to determine root cause.",
    "evidence": [],
}


async def analyzer_node(state: AnalysisState) -> dict:
    """Classify, extract patterns, and determine root cause in one LLM call."""
    logger.info("analyze_phase", phase="analyzer", step="start")
    cleaned = state.get("cleaned_log") or ""
    if not cleaned:
        logger.warning("analyze_phase", phase="analyzer", step="end", reason="no_cleaned_log")
        return {
            "classification": {"severity": "low", "error_types": []},
            "patterns": {k: [] for k in ("stack_traces", "error_codes", "timestamps", "services", "repeated_lines")},
            "root_cause": {"description": "No log content to analyze.", "evidence": []},
            "error": "No cleaned log",
        }

    # Send up to 10K chars for comprehensive analysis
    sample = cleaned[:10_000]
    user_content = f"Analyze this log:\n\n{sample}"
    t0 = time.monotonic()
    try:
        out = await chat_completion_json(
            [{"role": "system", "content": ANALYZER_SYSTEM}, {"role": "user", "content": user_content}],
            temperature=0,
            max_tokens=2048,
        )
        elapsed = round(time.monotonic() - t0, 2)

        # Parse severity
        severity = (out.get("severity") or "medium").lower()
        if severity not in ("critical", "high", "medium", "low"):
            severity = "medium"

        # Parse error_types
        error_types = out.get("error_types") or []
        if not isinstance(error_types, list):
            error_types = []

        # Parse patterns
        patterns = {}
        for key in ("stack_traces", "error_codes", "timestamps", "services", "repeated_lines"):
            val = out.get(key) or []
            patterns[key] = val if isinstance(val, list) else []

        # Parse root cause
        root_desc = out.get("root_cause") or "Could not determine root cause from log evidence."
        evidence = out.get("evidence") or []
        if not isinstance(evidence, list):
            evidence = []

        logger.info("analyze_phase", phase="analyzer", step="end", elapsed_s=elapsed, severity=severity)
        return {
            "classification": {"severity": severity, "error_types": error_types},
            "patterns": patterns,
            "root_cause": {"description": root_desc, "evidence": evidence},
        }
    except Exception as e:
        elapsed = round(time.monotonic() - t0, 2)
        logger.warning("analyze_phase", phase="analyzer", step="end", elapsed_s=elapsed, error=str(e))
        return {
            "classification": {"severity": "medium", "error_types": []},
            "patterns": {k: [] for k in ("stack_traces", "error_codes", "timestamps", "services", "repeated_lines")},
            "root_cause": {"description": "Analysis failed.", "evidence": []},
            "error": str(e),
        }
