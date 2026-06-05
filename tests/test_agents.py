"""
Unit tests for individual agents.
Mocks LLM calls to avoid API costs in CI.
"""

from __future__ import annotations

from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest

from app.schemas.models import (
    IncidentInput,
    IncidentState,
    KnowledgeResult,
    TriageResult,
)


def _base_state(title: str = "Test", description: str = "Test desc") -> IncidentState:
    return {
        "incident": IncidentInput(
            title=title,
            description=description,
            source="test",
            timestamp=datetime.utcnow(),
        ),
        "triage": None,
        "knowledge": None,
        "remediation": None,
        "notification": None,
        "trace_id": "test-trace",
        "error": None,
    }


def test_triage_agent_returns_triage_result():
    mock_result = TriageResult(
        severity="P1",
        category="database",
        entities=["postgres", "api-server"],
        confidence=0.97,
        reasoning="Complete outage with connection errors",
    )

    with patch("app.agents.triage.ChatOpenAI") as mock_llm_cls:
        mock_chain = MagicMock()
        mock_chain.invoke.return_value = mock_result
        mock_llm = MagicMock()
        mock_llm.with_structured_output.return_value = mock_llm
        mock_llm_cls.return_value = mock_llm

        # Patch the full chain composition
        with patch("app.agents.triage.ChatPromptTemplate") as mock_prompt:
            mock_prompt.from_messages.return_value.__or__ = MagicMock(return_value=mock_chain)

            from app.agents.triage import run_triage
            state = _base_state(
                title="PostgreSQL down",
                description="FATAL: remaining connection slots reserved.",
            )
            result = run_triage(state)

    # Triage result stored in state
    assert result["triage"] is not None


def test_knowledge_agent_handles_empty_db():
    """Knowledge agent should not crash when ChromaDB has no documents."""
    with patch("app.agents.knowledge.retrieve") as mock_retrieve:
        mock_retrieve.return_value = KnowledgeResult(
            similar_incidents=[],
            runbook_excerpts=[],
            query_used="test query",
        )

        from app.agents.knowledge import run_knowledge
        state = _base_state()
        state["triage"] = TriageResult(
            severity="P2",
            category="network",
            entities=[],
            confidence=0.8,
            reasoning="Network issue",
        )

        result = run_knowledge(state)

    assert result["knowledge"] is not None
    assert result["knowledge"].similar_incidents == []


def test_conditional_routing_p4_skips_remediation():
    """P4 severity should route to notifier, skipping remediation."""
    from app.agents.orchestrator import _route_by_severity

    state = _base_state()
    state["triage"] = TriageResult(
        severity="P4",
        category="infra",
        entities=[],
        confidence=0.9,
        reasoning="Informational",
    )

    route = _route_by_severity(state)
    assert route == "notifier"


def test_conditional_routing_p1_goes_to_remediation():
    """P1 severity should route to remediation."""
    from app.agents.orchestrator import _route_by_severity

    state = _base_state()
    state["triage"] = TriageResult(
        severity="P1",
        category="database",
        entities=["postgres"],
        confidence=0.99,
        reasoning="Complete outage",
    )

    route = _route_by_severity(state)
    assert route == "remediation"


def test_devops_tools_return_success():
    """All mocked tools should return success status."""
    from app.tools.devops_tools import restart_service, rollback_deployment, create_pagerduty_alert, scale_pods

    r1 = restart_service.invoke({"service_name": "api-server"})
    assert r1["status"] == "success"

    r2 = rollback_deployment.invoke({"service": "api-server", "version": "v1.2.3"})
    assert r2["status"] == "success"

    r3 = create_pagerduty_alert.invoke({"title": "Test alert", "severity": "P1"})
    assert r3["status"] == "triggered"

    r4 = scale_pods.invoke({"deployment": "api-server", "replicas": 3})
    assert r4["status"] == "success"
