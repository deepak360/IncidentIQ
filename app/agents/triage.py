"""
Triage Agent — classifies incident severity (P1-P4) and category.
Uses with_structured_output() for typed TriageResult.
"""

from __future__ import annotations

from langchain_core.prompts import ChatPromptTemplate
from langchain_google_vertexai import ChatVertexAI

from app.config import settings
from app.schemas.models import IncidentState, TriageResult

SYSTEM_PROMPT = """You are a senior SRE triaging production incidents.
Classify the incident and extract key entities.

Severity guide:
- P1: Complete outage, data loss risk, revenue impact. Needs immediate action.
- P2: Major degradation, significant user impact. Needs fix within 1 hour.
- P3: Minor degradation, partial impact. Needs fix within 4 hours.
- P4: Informational, no user impact. Schedule for next sprint.

Category: database | network | application | infra

Extract entities: service names, pod names, error codes, hostnames, metrics."""

HUMAN_PROMPT = """Incident title: {title}
Description: {description}
Source: {source}

Classify this incident."""


def run_triage(state: IncidentState) -> IncidentState:
    llm = ChatVertexAI(
        model=settings.gemini_model,
        project=settings.gcp_project,
        location=settings.gcp_location,
        temperature=0,
    ).with_structured_output(TriageResult)

    prompt = ChatPromptTemplate.from_messages([
        ("system", SYSTEM_PROMPT),
        ("human", HUMAN_PROMPT),
    ])

    chain = prompt | llm
    incident = state["incident"]

    result: TriageResult = chain.invoke({
        "title": incident.title,
        "description": incident.description,
        "source": incident.source,
    })

    return {**state, "triage": result}
