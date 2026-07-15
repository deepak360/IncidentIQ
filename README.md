# IncidentIQ

AI-powered DevOps incident triage and resolution. Multi-agent RAG system built with LangGraph + FastAPI.

## Architecture

```mermaid
%%{init: {'theme': 'default', 'themeVariables': {'primaryColor': '#dbeafe', 'primaryTextColor': '#1e293b', 'primaryBorderColor': '#3b82f6', 'edgeLabelBackground': '#ffffff'}}}%%
graph TD
    A["📥 POST /process"] --> B["🧠 Orchestrator\nLangGraph Supervisor"]
    B --> C["🔍 Triage Agent\nClassify P1–P4 + category"]
    C --> D["📚 Knowledge Agent\nRAG · ChromaDB similarity"]
    D --> E{"Severity?"}
    E -->|"P1 / P2 / P3"| F["🔧 Remediation Agent\nFix steps + tool calls"]
    E -->|"P4 — noise"| G["📣 Notifier Agent\nSlack + email + summary"]
    F --> G
    G --> H["✅ ProcessResponse JSON"]

    style A fill:#1e3a5f,color:#e2e8f0,stroke:#3b82f6
    style B fill:#1e3a5f,color:#e2e8f0,stroke:#3b82f6
    style C fill:#14532d,color:#e2e8f0,stroke:#22c55e
    style D fill:#14532d,color:#e2e8f0,stroke:#22c55e
    style E fill:#713f12,color:#fef3c7,stroke:#f59e0b
    style F fill:#4c1d95,color:#ede9fe,stroke:#8b5cf6
    style G fill:#14532d,color:#e2e8f0,stroke:#22c55e
    style H fill:#1e3a5f,color:#e2e8f0,stroke:#3b82f6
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
| LLM | Google Gemini (Vertex AI) |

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
# Edit .env and add your GCP_PROJECT + GOOGLE_APPLICATION_CREDENTIALS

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
# Add GCP_PROJECT + GOOGLE_APPLICATION_CREDENTIALS to .env

# Generate data first (needs Gemini/Vertex AI access)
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

## LangSmith Traces

Every `/process` call creates a named trace in LangSmith (`incident-{trace_id[:8]}`), showing each agent node, latency, token count, prompts, and tool calls.

**P4 — noise filtered (triage + notifier only)**
![LangSmith P4 trace](assets/langsmith-p4-trace.png)

**P1 — full pipeline with tool invocations (`run_db_query`, `restart_service`)**
![LangSmith P1 trace](assets/langsmith-p1-trace.png)

## Kubernetes Deployment

K8s manifests live in [k8s/](k8s/). Deploys 2 replicas with readiness/liveness probes and persistent ChromaDB storage.

```
k8s/
├── namespace.yaml    # incidentiq namespace
├── configmap.yaml    # non-secret env vars
├── secret.yaml       # template — create manually with kubectl
├── pvc.yaml          # 2Gi PVC for ChromaDB persistence
├── deployment.yaml   # 2 replicas, probes, resource limits
└── service.yaml      # LoadBalancer on port 80 → 8000
```

### Deploy

```bash
# 1. Create namespace + config
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/configmap.yaml

# 2. Create secrets (never commit real keys)
kubectl create secret generic incidentiq-secrets \
  --from-file=GOOGLE_APPLICATION_CREDENTIALS=service-account.json \
  --from-literal=LANGCHAIN_API_KEY=ls__... \
  -n incidentiq

# 3. Apply storage + app
kubectl apply -f k8s/pvc.yaml
kubectl apply -f k8s/deployment.yaml
kubectl apply -f k8s/service.yaml

# 4. Check rollout
kubectl rollout status deployment/incidentiq -n incidentiq
kubectl get pods -n incidentiq
```

### How readiness probes work

`GET /health` returns `{"status":"ok","chroma":"ok"}`. K8s calls this every 15s.
- Pod only receives traffic when `/health` returns 200 — ChromaDB must be mounted and ready
- If pod crashes or hangs, liveness probe fails after 5 attempts → pod is restarted automatically
- During a rolling update, new pods must pass readiness before old pods are terminated → zero downtime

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
