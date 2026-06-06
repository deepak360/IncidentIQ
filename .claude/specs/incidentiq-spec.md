# IncidentIQ — Full Technical Spec

## Problem
DevOps/SRE teams waste hours triaging production incidents — digging through logs, runbooks, past tickets. Slow MTTR, tired engineers.

## Solution
Multi-agent system:
1. Accepts incident payload
2. Classifies severity (P1-P4) + category
3. Retrieves similar past incidents + runbooks via RAG
4. Proposes remediation steps
5. Invokes mocked DevOps tools (safe actions only)
6. Returns Slack/email-ready notification

---

## Step-by-Step Build Plan

### STEP 1 — Scaffold + Git Init
**Goal**: Working directory structure, venv, requirements.txt, .gitignore, git repo
**Files**:
- `requirements.txt`
- `.gitignore`
- `.env.example`
- `app/__init__.py` (empty)
- `app/config.py` (env settings)
- All `__init__.py` files for packages
**Commit**: `feat: initial project scaffold`

---

### STEP 2 — Pydantic Schemas (A2A Contracts)
**Goal**: All data contracts defined before any agent code
**File**: `app/schemas/models.py`
**Schemas needed**:
```python
# Input
class IncidentInput(BaseModel):
    title: str
    description: str
    source: str  # e.g. "pagerduty", "grafana"
    timestamp: datetime

# Triage output
class TriageResult(BaseModel):
    severity: Literal["P1", "P2", "P3", "P4"]
    category: Literal["database", "network", "application", "infra"]
    entities: list[str]  # extracted service names, error codes
    confidence: float

# Knowledge agent output
class KnowledgeResult(BaseModel):
    similar_incidents: list[SimilarIncident]
    runbook_excerpts: list[RunbookExcerpt]

class SimilarIncident(BaseModel):
    id: str
    title: str
    resolution: str
    similarity_score: float

class RunbookExcerpt(BaseModel):
    source: str
    content: str
    relevance_score: float

# Remediation output
class RemediationResult(BaseModel):
    steps: list[str]
    tools_invoked: list[ToolInvocation]
    auto_remediated: bool

class ToolInvocation(BaseModel):
    tool_name: str
    parameters: dict
    result: str
    success: bool

# Final notification
class NotificationOutput(BaseModel):
    incident_id: str
    severity: str
    summary: str
    remediation_steps: list[str]
    slack_message: str
    email_subject: str
    trace_id: str

# LangGraph state
class IncidentState(TypedDict):
    incident: IncidentInput
    triage: TriageResult | None
    knowledge: KnowledgeResult | None
    remediation: RemediationResult | None
    notification: NotificationOutput | None
    trace_id: str
    error: str | None
```
**Commit**: `feat: pydantic v2 schemas for all agent contracts`

---

### STEP 3 — Synthetic Data Generation
**Goal**: 25 realistic incidents in `data/incidents.json`
**File**: `generate_data.py`
**How**: Call OpenAI to generate JSON array of 25 incidents
**Schema per incident**:
```json
{
  "id": "INC-001",
  "title": "...",
  "description": "...",
  "severity": "P1",
  "category": "database",
  "resolution": "...",
  "resolved_at": "2025-03-15T14:23:00Z"
}
```
Cover: DB connection pools, OOMKilled pods, disk full, Redis CPU, DNS failures, cert expiry, slow queries, rate limits, rollbacks, network partitions.
**Commit**: `feat: synthetic incident data generator + data/incidents.json`

---

### STEP 4 — RAG Ingestion (ChromaDB)
**Goal**: Incidents + runbook text chunked, embedded, stored in ChromaDB
**Files**:
- `app/rag/ingest.py` — read incidents.json, chunk, embed, upsert to ChromaDB
- `app/rag/retriever.py` — query function returning top-k results
**Details**:
- Collection: `incidents`
- Embedding model: `sentence-transformers/all-MiniLM-L6-v2` (local, no API cost)
- Persist path: `./chroma_db`
- Guard: skip re-ingest if collection already has docs
**Commit**: `feat: rag ingestion pipeline with chromadb`

---

### STEP 5 — Mocked DevOps Tools
**Goal**: ≥3 callable tools for agents
**File**: `app/tools/devops_tools.py`
**Tools**:
```python
def restart_service(service_name: str) -> dict
def rollback_deployment(service: str, version: str) -> dict
def create_pagerduty_alert(title: str, severity: str) -> dict
def scale_pods(deployment: str, replicas: int) -> dict
```
Each returns mock success/failure dict with realistic output.
**Commit**: `feat: mocked devops tools`

---

### STEP 6 — Individual Agents
**Goal**: Each agent as standalone function, testable independently
**Files**:
- `app/agents/triage.py` — classify severity+category using `with_structured_output(TriageResult)`
- `app/agents/knowledge.py` — RAG retrieval, returns `KnowledgeResult`
- `app/agents/remediation.py` — propose steps + invoke tools, returns `RemediationResult`
- `app/agents/notifier.py` — format response, returns `NotificationOutput`
**Key**: Every agent uses `with_structured_output()` for typed returns
**Commit**: `feat: all 5 agents with structured outputs`

---

### STEP 7 — LangGraph Orchestration
**Goal**: Wire agents into conditional state machine
**File**: `app/agents/orchestrator.py`
**Graph**:
```
START → triage → knowledge → route_by_severity
    route_by_severity:
        P1/P2 → remediation → notifier → END
        P3    → remediation (no tool invoke) → notifier → END
        P4    → notifier → END
```
**Key**: Conditional edge function checks `state["triage"].severity`
**Bonus**: `interrupt()` on P1 before tool invocation (human-in-the-loop)
**Commit**: `feat: langgraph orchestration with conditional routing`

---

### STEP 8 — FastAPI Endpoints
**Goal**: Working REST API
**File**: `app/main.py`
**Endpoints**:
```
POST /process          → run full agent pipeline
GET  /health           → {"status": "ok", "chroma": "ok"}
GET  /incidents/{id}   → retrieve from ChromaDB by id
```
**Middleware**: inject `trace_id` (UUID) per request into state
**Structured logs**: JSON with trace_id, level, timestamp
**Commit**: `feat: fastapi endpoints with structured logging`

---

### STEP 9 — Docker + docker-compose
**Goal**: `docker compose up` works end-to-end
**Files**:
- `Dockerfile` — multi-stage, Python 3.11-slim
- `docker-compose.yml` — single service, mounts chroma_db volume, env_file
**Verify**: fresh clone → `docker compose up` → `curl localhost:8000/health` → 200
**Commit**: `feat: docker and docker-compose`

---

### STEP 10 — Tests
**Goal**: Basic coverage for CI
**Files**:
- `tests/test_api.py` — health endpoint, process endpoint with mock LLM
- `tests/test_agents.py` — triage agent unit test
**Commit**: `feat: pytest test suite`

---

### STEP 11 — README + .github/workflows
**Goal**: Docs + CI pipeline
**Files**:
- `README.md` — architecture diagram (Mermaid), curl samples, setup guide
- `.github/workflows/ci.yml` — lint (ruff) + tests + docker build
**Commit**: `docs: readme with architecture diagram and ci workflow`

---

## Conditional Routing Logic (Critical)
```python
def route_by_severity(state: IncidentState) -> str:
    severity = state["triage"].severity
    if severity in ("P1", "P2", "P3"):
        return "remediation"
    return "notifier"  # P4 skips remediation
```

## Demo Script (for interview)
```bash
# P1 — full pipeline
curl -X POST localhost:8000/process \
  -H "Content-Type: application/json" \
  -d '{"title":"DB connection pool exhausted","description":"PostgreSQL max_connections reached, all queries timing out. Error: FATAL: remaining connection slots reserved","source":"pagerduty","timestamp":"2025-06-06T10:00:00Z"}'

# P4 — skip remediation
curl -X POST localhost:8000/process \
  -H "Content-Type: application/json" \
  -d '{"title":"Scheduled maintenance reminder","description":"Routine disk cleanup scheduled for tonight 2AM UTC. No action required.","source":"internal","timestamp":"2025-06-06T10:00:00Z"}'
```

## Scoring Checklist
- [ ] Working end-to-end demo (20pts)
- [ ] ≥3 agents + conditional routing (15pts)
- [ ] RAG with ChromaDB (15pts)
- [ ] Pydantic A2A contracts + structured outputs (10pts)
- [ ] Clean FastAPI endpoints (10pts)
- [ ] docker compose up works (10pts)
- [ ] GitHub Actions CI (10pts)
- [ ] Structured JSON logs + trace_id (5pts)
- [ ] README + Mermaid diagram (5pts)
