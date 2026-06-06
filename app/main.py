"""
FastAPI application — IncidentIQ REST API.

Endpoints:
  POST /process          — run full agent pipeline on an incident
  GET  /health           — liveness + ChromaDB status
  GET  /incidents/{id}   — retrieve incident from ChromaDB by ID
"""

from __future__ import annotations

import json
import logging
import sys
import uuid
from contextlib import asynccontextmanager
from datetime import datetime

import chromadb
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from app.agents.orchestrator import process_incident
from app.config import settings
from app.rag.ingest import get_client, get_collection
from app.schemas.models import IncidentInput, ProcessResponse


# ---------------------------------------------------------------------------
# Structured JSON logging
# ---------------------------------------------------------------------------

class _JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        log = {
            "timestamp": datetime.utcnow().isoformat(),
            "level": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
        }
        if hasattr(record, "trace_id"):
            log["trace_id"] = record.trace_id
        if record.exc_info:
            log["exception"] = self.formatException(record.exc_info)
        return json.dumps(log)


def _setup_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(_JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(getattr(logging, settings.log_level.upper(), logging.INFO))


def _setup_langsmith() -> None:
    import os
    if settings.langchain_tracing_v2 and settings.langchain_api_key:
        os.environ.setdefault("LANGCHAIN_TRACING_V2", "true")
        os.environ.setdefault("LANGCHAIN_API_KEY", settings.langchain_api_key)
        os.environ.setdefault("LANGCHAIN_PROJECT", settings.langchain_project)
        os.environ.setdefault("LANGCHAIN_ENDPOINT", settings.langchain_endpoint)
        logger.info(f"LangSmith tracing enabled — project={settings.langchain_project}")


logger = logging.getLogger("incidentiq")


# ---------------------------------------------------------------------------
# App lifecycle
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    _setup_logging()
    _setup_langsmith()
    logger.info("IncidentIQ starting up")
    yield
    logger.info("IncidentIQ shutting down")


app = FastAPI(
    title="IncidentIQ",
    description="AI-powered DevOps incident triage and resolution",
    version="1.0.0",
    lifespan=lifespan,
)


# ---------------------------------------------------------------------------
# Middleware — inject trace_id into every request log
# ---------------------------------------------------------------------------

@app.middleware("http")
async def trace_middleware(request: Request, call_next):
    trace_id = request.headers.get("X-Trace-Id", str(uuid.uuid4()))
    request.state.trace_id = trace_id
    response = await call_next(request)
    response.headers["X-Trace-Id"] = trace_id
    return response


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/health", tags=["ops"])
async def health():
    """Liveness + ChromaDB readiness check."""
    chroma_status = "ok"
    doc_count = 0
    try:
        client = get_client()
        col = get_collection(client)
        doc_count = col.count()
    except Exception as e:
        chroma_status = f"error: {e}"

    return {
        "status": "ok",
        "chroma": chroma_status,
        "incidents_indexed": doc_count,
        "timestamp": datetime.utcnow().isoformat(),
    }


@app.post("/process", response_model=ProcessResponse, tags=["incidents"])
async def process(incident: IncidentInput, request: Request):
    """
    Run the full multi-agent pipeline on an incident.
    Returns triage, remediation steps, tools invoked, and notification.
    """
    trace_id = getattr(request.state, "trace_id", str(uuid.uuid4()))
    logger.info(
        "Processing incident",
        extra={"trace_id": trace_id},
    )

    try:
        final_state = process_incident(incident)
    except Exception as e:
        logger.error(f"Pipeline error: {e}", extra={"trace_id": trace_id})
        raise HTTPException(status_code=500, detail=f"Pipeline error: {str(e)}")

    triage = final_state.get("triage")
    remediation = final_state.get("remediation")
    notification = final_state.get("notification")
    knowledge = final_state.get("knowledge")

    if not triage or not notification:
        raise HTTPException(status_code=500, detail="Pipeline incomplete — missing triage or notification")

    tools_invoked = []
    if remediation and remediation.tools_invoked:
        tools_invoked = [t.tool_name for t in remediation.tools_invoked]

    logger.info(
        f"Incident processed: severity={triage.severity} auto_remediated={remediation.auto_remediated if remediation else False}",
        extra={"trace_id": trace_id},
    )

    return ProcessResponse(
        trace_id=trace_id,
        incident_id=notification.incident_id,
        severity=triage.severity,
        category=triage.category,
        summary=notification.summary,
        remediation_steps=notification.remediation_steps,
        tools_invoked=tools_invoked,
        slack_message=notification.slack_message,
        similar_incidents_found=len(knowledge.similar_incidents) if knowledge else 0,
        auto_remediated=remediation.auto_remediated if remediation else False,
    )


@app.get("/incidents/{incident_id}", tags=["incidents"])
async def get_incident(incident_id: str):
    """Retrieve a historical incident from ChromaDB by ID."""
    try:
        client = get_client()
        col = get_collection(client)
        result = col.get(ids=[incident_id], include=["documents", "metadatas"])
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    if not result["ids"]:
        raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found")

    return {
        "id": result["ids"][0],
        "document": result["documents"][0] if result["documents"] else "",
        "metadata": result["metadatas"][0] if result["metadatas"] else {},
    }
