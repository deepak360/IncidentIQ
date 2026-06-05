"""
Knowledge Agent — retrieves similar past incidents and runbook excerpts via RAG.
"""

from __future__ import annotations

from app.rag.retriever import retrieve
from app.schemas.models import IncidentState, KnowledgeResult


def run_knowledge(state: IncidentState) -> IncidentState:
    incident = state["incident"]
    triage = state.get("triage")

    # Build rich query from incident + triage context
    query_parts = [incident.title, incident.description]
    if triage:
        query_parts.append(f"severity:{triage.severity} category:{triage.category}")
        if triage.entities:
            query_parts.append(" ".join(triage.entities[:5]))

    query = " ".join(query_parts)
    result: KnowledgeResult = retrieve(query, top_k=5)

    return {**state, "knowledge": result}
