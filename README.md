# IncidentIQ

AI-powered DevOps incident triage and resolution. Multi-agent RAG system built with LangGraph + FastAPI.

## Architecture

```mermaid
graph TD
    A[POST /process] --> B[Orchestrator<br/>LangGraph Supervisor]
    B --> C[Triage Agent<br/>P1-P4 severity classification]
    C --> D[Knowledge Agent<br/>RAG: ChromaDB retrieval]
    D --> E{Severity?}
    E -->|P1/P2/P3| F[Remediation Agent<br/>Fix steps + tool invocation]
    E -->|P4| G[Notifier Agent<br/>Slack + email format]
    F --> G
    G --> H[ProcessResponse JSON]

    style E fill:#f9f,stroke:#333
    style F fill:#bbf,stroke:#333
```

**P4 skips Remediation entirely** — conditional routing is the key design.

## Stack

| Component | Choice |
|-----------|--------|
| Language | Python 3.11+ |
| API | FastAPI + Uvicorn |
| Agent Framework | LangChain + LangGraph |
| Vector Store | ChromaDB (embedded, persistent) |
| Embeddings | `sentence-transformers/all-MiniLM-L6-v2` |
| Validation | Pydantic v2 |
| Container | Docker + docker-compose |
| LLM | OpenAI GPT-4o |

## Quick Start

### Local

```bash
# 1. Clone and setup
git clone <repo>
cd incidentiq
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Set env vars
cp .env.example .env
# Edit .env and add your OPENAI_API_KEY

# 3. Generate synthetic incident data
python generate_data.py

# 4. Ingest into ChromaDB
python -m app.rag.ingest

# 5. Run
uvicorn app.main:app --reload
```

### Docker

```bash
cp .env.example .env
# Add OPENAI_API_KEY to .env

# Generate data first (needs OpenAI key)
python generate_data.py

docker compose up --build
```

## API Endpoints

### `POST /process`

Submit an incident for triage and remediation.

```bash
# P1 — DB outage, full pipeline with tool invocation
curl -X POST http://localhost:8000/process \
  -H "Content-Type: application/json" \
  -d '{
    "title": "PostgreSQL connection pool exhausted",
    "description": "FATAL: remaining connection slots reserved. max_connections=100 reached. All API queries timing out with 5xx errors.",
    "source": "pagerduty",
    "timestamp": "2025-06-06T10:00:00Z"
  }'
```

```bash
# P4 — informational, skips remediation
curl -X POST http://localhost:8000/process \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Scheduled maintenance reminder",
    "description": "Routine disk cleanup scheduled for tonight 2AM UTC. No action required from on-call.",
    "source": "internal",
    "timestamp": "2025-06-06T10:00:00Z"
  }'
```

### `GET /health`

```bash
curl http://localhost:8000/health
# {"status":"ok","chroma":"ok","incidents_indexed":25,"timestamp":"..."}
```

### `GET /incidents/{id}`

```bash
curl http://localhost:8000/incidents/INC-001
```

## Response Schema

```json
{
  "trace_id": "550e8400-e29b-41d4-a716-446655440000",
  "incident_id": "INC-550E8400",
  "severity": "P1",
  "category": "database",
  "summary": "Critical DB outage due to connection pool exhaustion",
  "remediation_steps": [
    "1. Restart the connection pooler (PgBouncer)",
    "2. Check pg_stat_activity for long-running queries",
    "3. Kill idle connections exceeding 10 minutes"
  ],
  "tools_invoked": ["restart_service", "create_pagerduty_alert"],
  "slack_message": "*[P1] PostgreSQL connection pool exhausted*\n...",
  "similar_incidents_found": 3,
  "auto_remediated": true
}
```

## Agents

| Agent | Role | Key Feature |
|-------|------|-------------|
| Orchestrator | LangGraph supervisor | Conditional routing by severity |
| Triage | P1-P4 classification | `with_structured_output(TriageResult)` |
| Knowledge | RAG retrieval | ChromaDB cosine similarity search |
| Remediation | Fix steps + tools | Auto-invokes tools for P1/P2 only |
| Notifier | Slack/email format | Always runs last |

## Mocked Tools

- `restart_service(service_name)` — restart pod/service
- `rollback_deployment(service, version)` — revert to prior version
- `create_pagerduty_alert(title, severity)` — trigger PagerDuty alert
- `scale_pods(deployment, replicas)` — scale K8s deployment
- `run_db_query(query, database)` — diagnostic SELECT queries

## Running Tests

```bash
pytest tests/ -v
```

## Project Structure

```
app/
├── main.py              # FastAPI app
├── config.py            # Settings from env
├── agents/
│   ├── orchestrator.py  # LangGraph state machine
│   ├── triage.py        # Severity classification
│   ├── knowledge.py     # RAG retrieval
│   ├── remediation.py   # Fix steps + tools
│   └── notifier.py      # Notification formatting
├── rag/
│   ├── ingest.py        # ChromaDB ingestion
│   └── retriever.py     # Similarity search
├── tools/
│   └── devops_tools.py  # Mocked DevOps tools
└── schemas/
    └── models.py        # Pydantic v2 contracts
```
