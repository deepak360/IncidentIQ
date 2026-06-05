"""
Mocked DevOps tools invokable by the Remediation agent.
All return realistic-looking responses without touching real infrastructure.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from langchain_core.tools import tool


@tool
def restart_service(service_name: str) -> dict:
    """Restart a named service or pod. Safe for P1/P2 auto-remediation."""
    return {
        "tool": "restart_service",
        "service": service_name,
        "status": "success",
        "message": f"Service '{service_name}' restarted successfully.",
        "pod_new": f"{service_name}-{uuid.uuid4().hex[:8]}",
        "timestamp": datetime.utcnow().isoformat(),
    }


@tool
def rollback_deployment(service: str, version: str) -> dict:
    """Roll back a deployment to a previous version."""
    return {
        "tool": "rollback_deployment",
        "service": service,
        "rolled_back_to": version,
        "status": "success",
        "message": f"Deployment '{service}' rolled back to version {version}.",
        "timestamp": datetime.utcnow().isoformat(),
    }


@tool
def create_pagerduty_alert(title: str, severity: str) -> dict:
    """Create a PagerDuty alert and return the incident key."""
    incident_key = f"PD-{uuid.uuid4().hex[:10].upper()}"
    return {
        "tool": "create_pagerduty_alert",
        "incident_key": incident_key,
        "title": title,
        "severity": severity,
        "status": "triggered",
        "message": f"PagerDuty alert created: {incident_key}",
        "timestamp": datetime.utcnow().isoformat(),
    }


@tool
def scale_pods(deployment: str, replicas: int) -> dict:
    """Scale a Kubernetes deployment to the specified number of replicas."""
    if replicas < 0 or replicas > 50:
        return {
            "tool": "scale_pods",
            "deployment": deployment,
            "status": "error",
            "message": f"Invalid replica count: {replicas}. Must be 0-50.",
        }
    return {
        "tool": "scale_pods",
        "deployment": deployment,
        "replicas": replicas,
        "status": "success",
        "message": f"Deployment '{deployment}' scaled to {replicas} replicas.",
        "timestamp": datetime.utcnow().isoformat(),
    }


@tool
def run_db_query(query: str, database: str = "postgres") -> dict:
    """Run a diagnostic SQL query (SELECT only) against a database."""
    if not query.strip().upper().startswith("SELECT"):
        return {
            "tool": "run_db_query",
            "status": "error",
            "message": "Only SELECT queries allowed for safety.",
        }
    return {
        "tool": "run_db_query",
        "database": database,
        "query": query,
        "status": "success",
        "rows_returned": 42,
        "message": "Query executed successfully (mocked result).",
        "timestamp": datetime.utcnow().isoformat(),
    }


ALL_TOOLS = [
    restart_service,
    rollback_deployment,
    create_pagerduty_alert,
    scale_pods,
    run_db_query,
]

TOOL_MAP = {t.name: t for t in ALL_TOOLS}
