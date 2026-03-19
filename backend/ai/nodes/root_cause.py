"""Step 4: Root Cause Analyzer — infer cause from patterns, tie to evidence."""
from __future__ import annotations

import time

from ai.openrouter_client import chat_completion_json
from ai.state import AnalysisState
from utils.logging import get_logger

logger = get_logger(__name__)

ROOT_CAUSE_SYSTEM = """You are a root cause analyst. Based on cleaned log, classification, and extracted patterns, output a JSON object with:
- "description": string — concise root cause description (do not hallucinate; base only on log evidence)
- "evidence": array of strings — short log snippets or facts that support the description
Output only valid JSON. If you cannot determine root cause from evidence, say so in description and leave evidence as []."""


async def root_cause_node(state: AnalysisState) -> dict:
    """Infer root cause; write root_cause to state."""
    logger.info("analyze_phase", phase="root_cause", step="start")
    cleaned = (state.get("cleaned_log") or "")[:6000]
    classification = state.get("classification") or {}
    patterns = state.get("patterns") or {}
    user_content = (
        f"Classification: {classification}\n"
        f"Patterns: {patterns}\n\n"
        f"Relevant log excerpt:\n{cleaned}"
    )
    t0 = time.monotonic()
    try:
        out = await chat_completion_json(
            [{"role": "system", "content": ROOT_CAUSE_SYSTEM}, {"role": "user", "content": user_content}],
            temperature=0,
            max_tokens=512,
        )
        desc = out.get("description") or "Could not determine root cause from log evidence."
        evidence = out.get("evidence") or []
        if not isinstance(evidence, list):
            evidence = []
        elapsed = round(time.monotonic() - t0, 2)
        logger.info("analyze_phase", phase="root_cause", step="end", elapsed_s=elapsed)
        return {"root_cause": {"description": desc, "evidence": evidence}}
    except Exception as e:
        elapsed = round(time.monotonic() - t0, 2)
        logger.warning("analyze_phase", phase="root_cause", step="end", elapsed_s=elapsed, error=str(e))
        return {"root_cause": {"description": "Analysis failed.", "evidence": []}, "error": str(e)}
