"""Step 6: Response Formatter — build final JSON and compute confidence."""
from __future__ import annotations

from ai.state import AnalysisState
from utils.logging import get_logger

logger = get_logger(__name__)


def _compute_confidence(state: AnalysisState) -> float:
    """Compute confidence from evidence strength (rules in code)."""
    classification = state.get("classification") or {}
    patterns = state.get("patterns") or {}
    root_cause = state.get("root_cause") or {}
    fixes = state.get("fixes") or []

    score = 0.5  # base
    if classification.get("severity") in ("critical", "high"):
        score += 0.1
    if (patterns.get("stack_traces") or []) or (patterns.get("error_codes") or []):
        score += 0.15
    if (root_cause.get("evidence") or []) and len(root_cause.get("evidence") or []) > 0:
        score += 0.15
    if fixes and len(fixes) >= 1:
        score += 0.1
    if state.get("error"):
        score -= 0.2
    return max(0.0, min(1.0, round(score, 2)))


async def formatter_node(state: AnalysisState) -> dict:
    """Build final formatted output and confidence; write formatted to state."""
    logger.info("analyze_phase", phase="formatter", step="start")
    classification = state.get("classification") or {}
    root_cause = state.get("root_cause") or {}
    fixes = state.get("fixes") or []
    analysis_id = state.get("formatted", {}).get("id") or state.get("raw_log", "")[:0]  # id set by caller
    # We need id, filename, size from caller — they're not in state; formatter receives state only.
    # So we'll set id/filename/size in the service layer when building AnalysisResponse from state.
    severity = (classification.get("severity") or "medium").lower()
    if severity not in ("critical", "high", "medium", "low"):
        severity = "medium"
    confidence = _compute_confidence(state)
    summary = (root_cause.get("description") or "No root cause identified.")[:500]
    explanation_advanced = (root_cause.get("description") or "") + "\n\nEvidence: " + ", ".join((root_cause.get("evidence") or [])[:5])
    if len(explanation_advanced) > 3000:
        explanation_advanced = explanation_advanced[:3000] + "..."
    formatted = {
        "severity": severity,
        "confidence": confidence,
        "summary": summary,
        "explanation_advanced": explanation_advanced or summary,
        "root_cause": root_cause.get("description") or summary,
        "fixes": fixes,
    }
    logger.info("analyze_phase", phase="formatter", step="end")
    return {"formatted": formatted}
