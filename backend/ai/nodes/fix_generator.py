"""Step 5: Fix Generator — actionable fixes with optional shell commands."""
from __future__ import annotations

import time

from ai.openrouter_client import chat_completion_json
from ai.state import AnalysisState
from utils.logging import get_logger

logger = get_logger(__name__)

FIX_GENERATOR_SYSTEM = """You are a DevOps fix advisor. Given root cause and patterns, output a JSON object with a single key:
- "fixes": array of objects, each with "title" (string), "description" (string), "command" (string or null). Include concrete shell commands where applicable (e.g. docker, systemd, disk checks). Use null for command when no single command applies.
Output only valid JSON."""


async def fix_generator_node(state: AnalysisState) -> dict:
    """Generate fixes; write fixes to state."""
    logger.info("analyze_phase", phase="fix_generator", step="start")
    root_cause = state.get("root_cause") or {}
    patterns = state.get("patterns") or {}
    user_content = f"Root cause: {root_cause}\nPatterns: {patterns}"
    t0 = time.monotonic()
    try:
        out = await chat_completion_json(
            [{"role": "system", "content": FIX_GENERATOR_SYSTEM}, {"role": "user", "content": user_content}],
            temperature=0,
            max_tokens=1024,
        )
        fixes = out.get("fixes") or []
        if not isinstance(fixes, list):
            fixes = []
        normalized = []
        for f in fixes:
            if not isinstance(f, dict):
                continue
            normalized.append({
                "title": str(f.get("title") or "Fix").strip() or "Fix",
                "description": str(f.get("description") or "").strip(),
                "command": str(f["command"]).strip() if f.get("command") else None,
            })
        if not normalized:
            normalized = [{"title": "Review logs", "description": "Inspect the log for errors and stack traces.", "command": "tail -n 100 your.log"}]
        elapsed = round(time.monotonic() - t0, 2)
        logger.info("analyze_phase", phase="fix_generator", step="end", elapsed_s=elapsed)
        return {"fixes": normalized}
    except Exception as e:
        elapsed = round(time.monotonic() - t0, 2)
        logger.warning("analyze_phase", phase="fix_generator", step="end", elapsed_s=elapsed, error=str(e))
        return {"fixes": [{"title": "Review logs", "description": "Inspect the log for errors.", "command": None}], "error": str(e)}
