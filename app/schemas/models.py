from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional
from typing_extensions import TypedDict

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Input
# ---------------------------------------------------------------------------

class IncidentInput(BaseModel):
    title: str = Field(..., description="Short alert title")
    description: str = Field(..., description="Full incident description with error messages")
    source: str = Field(default="unknown", description="e.g. pagerduty, grafana, manual")
    timestamp: datetime = Field(default_factory=datetime.utcnow)


# ---------------------------------------------------------------------------
# Triage Agent output
# ---------------------------------------------------------------------------

class TriageResult(BaseModel):
    severity: Literal["P1", "P2", "P3", "P4"] = Field(
        ..., description="P1=critical/outage, P2=major, P3=minor, P4=informational"
    )
    category: Literal["database", "network", "application", "infra"] = Field(
        ..., description="Incident category"
    )
    entities: list[str] = Field(
        default_factory=list,
        description="Extracted service names, pod names, error codes",
    )
    confidence: float = Field(..., ge=0.0, le=1.0, description="Classification confidence")
    reasoning: str = Field(..., description="Why this severity/category was chosen")


# ---------------------------------------------------------------------------
# Knowledge Agent output
# ---------------------------------------------------------------------------

class SimilarIncident(BaseModel):
    id: str
    title: str
    resolution: str
    similarity_score: float = Field(..., ge=0.0, le=1.0)


class RunbookExcerpt(BaseModel):
    source: str
    content: str
    relevance_score: float = Field(..., ge=0.0, le=1.0)


class KnowledgeResult(BaseModel):
    similar_incidents: list[SimilarIncident] = Field(default_factory=list)
    runbook_excerpts: list[RunbookExcerpt] = Field(default_factory=list)
    query_used: str = Field(..., description="Search query sent to vector store")


# ---------------------------------------------------------------------------
# Remediation Agent output
# ---------------------------------------------------------------------------

class ToolInvocation(BaseModel):
    tool_name: str
    parameters: dict
    result: str
    success: bool


class RemediationResult(BaseModel):
    steps: list[str] = Field(..., description="Ordered remediation steps")
    tools_invoked: list[ToolInvocation] = Field(default_factory=list)
    auto_remediated: bool = Field(
        default=False, description="True if tools were actually invoked"
    )
    requires_human: bool = Field(
        default=False, description="True if human approval needed before action"
    )


# ---------------------------------------------------------------------------
# Notifier Agent output
# ---------------------------------------------------------------------------

class NotificationOutput(BaseModel):
    incident_id: str
    severity: str
    summary: str
    remediation_steps: list[str] = Field(default_factory=list)
    slack_message: str
    email_subject: str
    email_body: str
    trace_id: str


# ---------------------------------------------------------------------------
# LangGraph state (shared across all agents)
# ---------------------------------------------------------------------------

class IncidentState(TypedDict):
    incident: IncidentInput
    triage: Optional[TriageResult]
    knowledge: Optional[KnowledgeResult]
    remediation: Optional[RemediationResult]
    notification: Optional[NotificationOutput]
    trace_id: str
    error: Optional[str]


# ---------------------------------------------------------------------------
# API response wrapper
# ---------------------------------------------------------------------------

class ProcessResponse(BaseModel):
    trace_id: str
    incident_id: str
    severity: str
    category: str
    summary: str
    remediation_steps: list[str]
    tools_invoked: list[str]
    slack_message: str
    similar_incidents_found: int
    auto_remediated: bool
