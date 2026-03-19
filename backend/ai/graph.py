"""LangGraph pipeline: 4 steps from raw log to formatted analysis.

Consolidated pipeline (was 6 steps with 4 LLM calls, now 4 steps with 2 LLM calls):
  1. Cleaner (sync) — normalize encoding, strip noise, truncate
  2. Analyzer (LLM) — classify + extract patterns + root cause in ONE call
  3. Fix Generator (LLM) — actionable fixes based on root cause
  4. Formatter (sync) — build final response + confidence score
"""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from ai.state import AnalysisState
from ai.nodes.cleaner import cleaner_node
from ai.nodes.analyzer import analyzer_node
from ai.nodes.fix_generator import fix_generator_node
from ai.nodes.formatter import formatter_node


def build_analysis_graph():
    """Build and compile the consolidated analysis graph."""
    builder = StateGraph(AnalysisState)
    builder.add_node("cleaner", cleaner_node)
    builder.add_node("analyzer", analyzer_node)
    builder.add_node("fix_generator", fix_generator_node)
    builder.add_node("formatter", formatter_node)

    builder.add_edge(START, "cleaner")
    builder.add_edge("cleaner", "analyzer")
    builder.add_edge("analyzer", "fix_generator")
    builder.add_edge("fix_generator", "formatter")
    builder.add_edge("formatter", END)

    return builder.compile()


# Singleton compiled graph
_compiled_graph = None


def get_analysis_graph():
    """Return the compiled analysis graph (lazy init)."""
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_analysis_graph()
    return _compiled_graph
