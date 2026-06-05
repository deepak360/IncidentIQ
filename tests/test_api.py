"""
FastAPI endpoint tests using TestClient.
Uses MOCK_LLM=true env var pattern to avoid real API calls in CI.
"""

from __future__ import annotations

from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.schemas.models import (
    IncidentState,
    KnowledgeResult,
    NotificationOutput,
    RemediationResult,
    TriageResult,
)

client = TestClient(app)


def _mock_state(severity: str = "P2") -> IncidentState:
    from app.schemas.models import IncidentInput
    return {
        "incident": IncidentInput(
            title="Test incident",
            description="Test description",
            source="test",
            timestamp=datetime.utcnow(),
        ),
        "triage": TriageResult(
            severity=severity,
            category="database",
            entities=["postgres"],
            confidence=0.95,
            reasoning="Mock triage",
        ),
        "knowledge": KnowledgeResult(
            similar_incidents=[],
            runbook_excerpts=[],
            query_used="test query",
        ),
        "remediation": RemediationResult(
            steps=["Restart the service", "Check logs"],
            tools_invoked=[],
            auto_remediated=False,
            requires_human=False,
        ) if severity != "P4" else None,
        "notification": NotificationOutput(
            incident_id="INC-TESTABCD",
            severity=severity,
            summary="Test summary",
            remediation_steps=["Step 1"],
            slack_message="*[P2]* Test incident",
            email_subject=f"[{severity}] Test incident",
            email_body="Test email body",
            trace_id="test-trace-id",
        ),
        "trace_id": "test-trace-id",
        "error": None,
    }


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "chroma" in data
    assert "timestamp" in data


def test_process_p2_incident():
    with patch("app.main.process_incident", return_value=_mock_state("P2")):
        response = client.post(
            "/process",
            json={
                "title": "DB connection pool exhausted",
                "description": "PostgreSQL max_connections reached. FATAL: remaining connection slots reserved.",
                "source": "pagerduty",
                "timestamp": "2025-06-06T10:00:00Z",
            },
        )
    assert response.status_code == 200
    data = response.json()
    assert data["severity"] == "P2"
    assert data["category"] == "database"
    assert "trace_id" in data
    assert isinstance(data["remediation_steps"], list)


def test_process_p4_incident():
    with patch("app.main.process_incident", return_value=_mock_state("P4")):
        response = client.post(
            "/process",
            json={
                "title": "Scheduled maintenance reminder",
                "description": "Routine disk cleanup at 2AM UTC. No action required.",
                "source": "internal",
                "timestamp": "2025-06-06T10:00:00Z",
            },
        )
    assert response.status_code == 200
    data = response.json()
    assert data["severity"] == "P4"
    assert data["auto_remediated"] is False


def test_get_incident_not_found():
    response = client.get("/incidents/INC-DOES-NOT-EXIST")
    assert response.status_code == 404


def test_trace_id_header():
    with patch("app.main.process_incident", return_value=_mock_state("P3")):
        response = client.post(
            "/process",
            json={
                "title": "Redis high CPU",
                "description": "Redis CPU at 95%. Cache miss rate elevated.",
                "source": "grafana",
                "timestamp": "2025-06-06T10:00:00Z",
            },
            headers={"X-Trace-Id": "my-custom-trace-123"},
        )
    assert response.headers.get("X-Trace-Id") == "my-custom-trace-123"
