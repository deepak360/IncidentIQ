"""
Notifier Agent — formats final Slack/email-ready notification from all agent outputs.
Always runs last in the pipeline.
"""

from __future__ import annotations

import uuid

from langchain_core.prompts import ChatPromptTemplate
from langchain_google_vertexai import ChatVertexAI
from pydantic import BaseModel

from app.config import settings
from app.schemas.models import IncidentState, NotificationOutput

SYSTEM_PROMPT = """You are an on-call communication specialist.
Format incident summaries for Slack and email. Be concise and actionable.
Slack: max 3 sentences, use bullet points for actions.
Email: professional, include all relevant details."""

HUMAN_PROMPT = """Incident: {title}
Severity: {severity}
Category: {category}
Remediation steps: {steps}
Tools invoked: {tools}
Auto-remediated: {auto_remediated}
Similar incidents found: {similar_count}

Write the Slack message and email. Return JSON:
{{
  "summary": "one sentence summary",
  "slack_message": "...",
  "email_subject": "...",
  "email_body": "..."
}}"""


class _NotificationDraft(BaseModel):
    summary: str
    slack_message: str
    email_subject: str
    email_body: str


def run_notifier(state: IncidentState) -> IncidentState:
    incident = state["incident"]
    triage = state["triage"]
    remediation = state.get("remediation")
    knowledge = state.get("knowledge")
    trace_id = state.get("trace_id", str(uuid.uuid4()))

    steps_text = "No remediation steps."
    tools_text = "No tools invoked."

    if remediation:
        steps_text = "\n".join(f"{i+1}. {s}" for i, s in enumerate(remediation.steps))
        if remediation.tools_invoked:
            tools_text = ", ".join(t.tool_name for t in remediation.tools_invoked)

    similar_count = len(knowledge.similar_incidents) if knowledge else 0

    llm = ChatVertexAI(
        model=settings.gemini_model,
        project=settings.gcp_project,
        location=settings.gcp_location,
        temperature=0.3,
    ).with_structured_output(_NotificationDraft)

    prompt = ChatPromptTemplate.from_messages([
        ("system", SYSTEM_PROMPT),
        ("human", HUMAN_PROMPT),
    ])

    chain = prompt | llm
    draft: _NotificationDraft = chain.invoke({
        "title": incident.title,
        "severity": triage.severity,
        "category": triage.category,
        "steps": steps_text,
        "tools": tools_text,
        "auto_remediated": remediation.auto_remediated if remediation else False,
        "similar_count": similar_count,
    })

    incident_id = f"INC-{trace_id[:8].upper()}"

    notification = NotificationOutput(
        incident_id=incident_id,
        severity=triage.severity,
        summary=draft.summary,
        remediation_steps=remediation.steps if remediation else [],
        slack_message=draft.slack_message,
        email_subject=draft.email_subject,
        email_body=draft.email_body,
        trace_id=trace_id,
    )

    return {**state, "notification": notification}
