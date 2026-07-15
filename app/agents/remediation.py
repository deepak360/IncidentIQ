"""
Remediation Agent — proposes fix steps and invokes mocked tools for safe actions.
P1/P2: auto-invokes tools. P3: proposes steps only (no auto-invoke).
"""

from __future__ import annotations

import json

from langchain_core.prompts import ChatPromptTemplate
from langchain_google_vertexai import ChatVertexAI
from pydantic import BaseModel, Field

from app.config import settings
from app.schemas.models import (
    IncidentState,
    RemediationResult,
    ToolInvocation,
)
from app.tools.devops_tools import TOOL_MAP

SYSTEM_PROMPT = """You are an expert SRE providing remediation steps for production incidents.

Given incident details, similar past incidents, and available tools, you must:
1. Propose clear, ordered remediation steps.
2. Decide which tools to invoke (for P1/P2 only — auto_remediate=true).
3. For P3, propose steps but set auto_remediate=false.

Available tools: restart_service, rollback_deployment, create_pagerduty_alert, scale_pods, run_db_query

Base your remediation on the similar incidents and their resolutions."""

HUMAN_PROMPT = """Incident: {title}
Description: {description}
Severity: {severity}
Category: {category}
Entities: {entities}

Similar past incidents and resolutions:
{similar_incidents}

Propose remediation steps. For P1/P2, specify which tools to invoke and with what parameters.
Return JSON matching this schema:
{{
  "steps": ["step1", "step2", ...],
  "tools_to_invoke": [
    {{"tool_name": "restart_service", "parameters": {{"service_name": "api-server"}}}}
  ],
  "auto_remediate": true,
  "requires_human": false
}}"""


class _RemediationPlan(BaseModel):
    steps: list[str]
    tools_to_invoke: list[dict] = Field(default_factory=list)
    auto_remediate: bool = False
    requires_human: bool = False


def run_remediation(state: IncidentState) -> IncidentState:
    incident = state["incident"]
    triage = state["triage"]
    knowledge = state.get("knowledge")

    similar_text = "None found."
    if knowledge and knowledge.similar_incidents:
        lines = []
        for si in knowledge.similar_incidents[:3]:
            lines.append(f"- [{si.id}] {si.title}\n  Resolution: {si.resolution}")
        similar_text = "\n".join(lines)

    llm = ChatVertexAI(
        model=settings.gemini_model,
        project=settings.gcp_project,
        location=settings.gcp_location,
        temperature=0,
    ).with_structured_output(_RemediationPlan)

    prompt = ChatPromptTemplate.from_messages([
        ("system", SYSTEM_PROMPT),
        ("human", HUMAN_PROMPT),
    ])

    chain = prompt | llm
    plan: _RemediationPlan = chain.invoke({
        "title": incident.title,
        "description": incident.description,
        "severity": triage.severity,
        "category": triage.category,
        "entities": ", ".join(triage.entities) or "none extracted",
        "similar_incidents": similar_text,
    })

    invocations: list[ToolInvocation] = []

    # Only auto-invoke tools for P1/P2
    if triage.severity in ("P1", "P2") and plan.auto_remediate:
        for tool_call in plan.tools_to_invoke[:3]:  # cap at 3 tool calls
            tool_name = tool_call.get("tool_name", "")
            params = tool_call.get("parameters", {})
            if tool_name in TOOL_MAP:
                try:
                    result = TOOL_MAP[tool_name].invoke(params)
                    invocations.append(ToolInvocation(
                        tool_name=tool_name,
                        parameters=params,
                        result=json.dumps(result) if isinstance(result, dict) else str(result),
                        success=True,
                    ))
                except Exception as e:
                    invocations.append(ToolInvocation(
                        tool_name=tool_name,
                        parameters=params,
                        result=str(e),
                        success=False,
                    ))

    remediation = RemediationResult(
        steps=plan.steps,
        tools_invoked=invocations,
        auto_remediated=len(invocations) > 0,
        requires_human=plan.requires_human,
    )

    return {**state, "remediation": remediation}
