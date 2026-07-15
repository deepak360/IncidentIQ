# IncidentIQ — Project Guide

## What This Is
AI-powered DevOps incident triage and resolution system.
Built for HCL hackathon. Multi-agent RAG pipeline using LangGraph + FastAPI.

## Stack
- Python 3.11+
- FastAPI + Uvicorn
- LangChain + LangGraph
- ChromaDB (embedded, persistent at `./chroma_db`)
- Embeddings: `sentence-transformers/all-MiniLM-L6-v2`
- Pydantic v2
- Docker + docker-compose
- LLM: Google Gemini via Vertex AI (`GCP_PROJECT`, `GOOGLE_APPLICATION_CREDENTIALS`)

## Project Structure
```
incidentiq/
├── app/
│   ├── main.py              # FastAPI app, routes
│   ├── agents/
│   │   ├── orchestrator.py  # LangGraph supervisor
│   │   ├── triage.py        # Classify severity P1-P4
│   │   ├── knowledge.py     # RAG retrieval
│   │   ├── remediation.py   # Fix steps + tool calls
│   │   └── notifier.py      # Format final response
│   ├── rag/
│   │   ├── ingest.py        # Chunk + embed + store in ChromaDB
│   │   └── retriever.py     # Query ChromaDB
│   ├── tools/
│   │   └── devops_tools.py  # Mocked tools (restart, rollback, alert)
│   ├── schemas/
│   │   └── models.py        # Pydantic contracts (all A2A messages)
│   └── config.py            # Settings from env
├── data/
│   └── incidents.json       # Synthetic incidents (generated)
├── tests/
│   ├── test_api.py
│   └── test_agents.py
├── generate_data.py         # LLM-generated synthetic incidents
├── Dockerfile
├── docker-compose.yml
├── .env.example
├── requirements.txt
└── README.md
```

## Agents & Flow
```
POST /process
    → Orchestrator (LangGraph supervisor)
        → Triage Agent     (always runs first)
        → Knowledge Agent  (RAG, always runs)
        → Remediation Agent (only P1/P2/P3)
        → Notifier Agent   (always runs last)
```

P1/P2 → full pipeline including remediation + tool calls
P3 → remediation proposed but tools not auto-invoked
P4 → skip remediation, straight to notifier

## Mocked Tools (≥3 required)
- `restart_service(service_name)` → mocked
- `rollback_deployment(service, version)` → mocked
- `create_pagerduty_alert(title, severity)` → mocked
- `scale_pods(deployment, replicas)` → mocked

## API Endpoints
- `POST /process` — submit incident, returns triage + remediation
- `GET /health` — liveness check
- `GET /incidents/{incident_id}` — retrieve past incident

## Commit Strategy
- Step 1: Scaffold + git init → commit
- Step 2: Pydantic schemas → commit
- Step 3: Synthetic data generation → commit
- Step 4: RAG ingestion (ChromaDB) → commit
- Step 5: All 5 agents → commit
- Step 6: FastAPI endpoints + mocked tools → commit
- Step 7: LangGraph wiring (conditional routing) → commit
- Step 8: Docker + docker-compose → commit
- Step 9: Tests → commit
- Step 10: README + .env.example → commit

## Dev Commands
```bash
# Setup
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Generate synthetic data
python generate_data.py

# Ingest into ChromaDB
python -m app.rag.ingest

# Run server
uvicorn app.main:app --reload

# Docker
docker compose up --build

# Test
pytest tests/
```

## Environment Variables
```
GCP_PROJECT=my-gcp-project
GCP_LOCATION=us-central1
GEMINI_MODEL=gemini-1.5-pro
GOOGLE_APPLICATION_CREDENTIALS=./service-account.json
CHROMA_DB_PATH=./chroma_db
MOCK_LLM=false
LOG_LEVEL=INFO
```

## Key Constraints
- Pydantic v2 enforced at every agent boundary
- ChromaDB persists to disk — do NOT re-ingest on every restart
- All tools are mocked (no real infra calls)
- LangGraph `interrupt()` for P1 actions (human-in-the-loop bonus)
- Structured logging with trace_id per request
