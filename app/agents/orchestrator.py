"""
LangGraph Orchestrator — supervisor state machine with conditional routing.

Flow:
  START → triage → knowledge → route_by_severity
      P1/P2 → remediation → notifier → END
      P3    → remediation (no tool invoke, handled inside agent) → notifier → END
      P4    → notifier → END  (skips remediation entirely)
"""

from __future__ import annotations

import uuid

from langgraph.graph import END, START, StateGraph

from app.agents.knowledge import run_knowledge
from app.agents.notifier import run_notifier
from app.agents.remediation import run_remediation
from app.agents.triage import run_triage
from app.schemas.models import IncidentInput, IncidentState


def _route_by_severity(state: IncidentState) -> str:
    """Conditional edge: P4 skips remediation, P1/P2/P3 go through it."""
    triage = state.get("triage")
    if triage and triage.severity == "P4":
        return "notifier"
    return "remediation"


def _handle_error(state: IncidentState) -> IncidentState:
    """Fallback node — wraps unhandled exceptions so graph can terminate cleanly."""
    return state


def build_graph() -> StateGraph:
    graph = StateGraph(IncidentState)

    graph.add_node("triage", run_triage)
    graph.add_node("knowledge", run_knowledge)
    graph.add_node("remediation", run_remediation)
    graph.add_node("notifier", run_notifier)

    graph.add_edge(START, "triage")
    graph.add_edge("triage", "knowledge")

    # Conditional routing after knowledge
    graph.add_conditional_edges(
        "knowledge",
        _route_by_severity,
        {
            "remediation": "remediation",
            "notifier": "notifier",
        },
    )

    graph.add_edge("remediation", "notifier")
    graph.add_edge("notifier", END)

    return graph


# Compiled graph (singleton — reused across requests)
_compiled_graph = None


def get_graph():
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_graph().compile()
    return _compiled_graph


def process_incident(incident: IncidentInput) -> IncidentState:
    """Entry point — takes an IncidentInput, returns final IncidentState."""
    trace_id = str(uuid.uuid4())

    initial_state: IncidentState = {
        "incident": incident,
        "triage": None,
        "knowledge": None,
        "remediation": None,
        "notification": None,
        "trace_id": trace_id,
        "error": None,
    }

    graph = get_graph()
    final_state: IncidentState = graph.invoke(initial_state)
    return final_state
