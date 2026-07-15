# IncidentIQ — Full Process: Input to Output

---

## Bird's Eye View

```
Your curl/API call
      │
      ▼
FastAPI (main.py)          ← HTTP layer, trace_id injection
      │
      ▼
Orchestrator (LangGraph)   ← state machine, routes between agents
      │
      ├──► Triage Agent     ← Gemini classifies severity P1–P4
      │
      ├──► Knowledge Agent  ← searches ChromaDB for similar past incidents
      │
      ├──► Remediation Agent ← Gemini proposes fix steps + calls tools (P1/P2 only)
      │
      └──► Notifier Agent   ← Gemini writes Slack + email summary
                │
                ▼
         JSON Response back to you
```

---

## Step-by-Step Walkthrough

### Step 0 — Before Any Request: Data Setup (one-time)

Before the server starts, synthetic incident data must be loaded into ChromaDB.

```bash
python generate_data.py      # creates data/incidents.json (LLM-generated fake incidents)
python -m app.rag.ingest     # reads incidents.json → embeds → stores in ./chroma_db/
```

**What happens during ingest:**
1. Reads `data/incidents.json` — list of ~50 synthetic past incidents
2. For each incident, builds a text document: `Title + Description + Resolution`
3. `SentenceTransformer (all-MiniLM-L6-v2)` converts text → 384-dimensional vector
4. ChromaDB stores: vector + metadata (id, title, severity, resolution) on disk
5. Skips re-ingest if collection already has docs

**Result:** ChromaDB has a searchable vector index of past incidents on disk at `./chroma_db/`

---

### Step 1 — HTTP Request arrives at FastAPI

**File:** `app/main.py`

```
POST /process
{
  "title": "PostgreSQL down",
  "description": "FATAL: remaining connection slots reserved",
  "source": "pagerduty",
  "timestamp": "2026-06-06T10:00:00Z"
}
```

**What happens:**
1. Middleware intercepts request, reads `X-Trace-Id` header (or generates new UUID)
2. Attaches `trace_id` to request state — every log line tagged with this ID
3. Validates JSON body against `IncidentInput` Pydantic model
4. Calls `process_incident(incident)` → hands off to LangGraph

---

### Step 2 — Orchestrator initializes LangGraph state

**File:** `app/agents/orchestrator.py`

Creates initial shared state dict passed through all agents:

```python
{
  "incident": IncidentInput(title, description, source, timestamp),
  "triage": None,       # filled by Triage Agent
  "knowledge": None,    # filled by Knowledge Agent
  "remediation": None,  # filled by Remediation Agent (or stays None for P4)
  "notification": None, # filled by Notifier Agent
  "trace_id": "b8f560...",
  "error": None,
}
```

LangGraph graph is compiled once (singleton) and reused for every request.

**Graph edges:**
```
START → triage_node → knowledge_node → [conditional] → remediation_node → notifier_node → END
                                           └── P4 ──────────────────────► notifier_node
```

---

### Step 3 — Triage Agent runs

**File:** `app/agents/triage.py`

**Input:** `state["incident"]`

**What it does:**
1. Builds a prompt with incident title, description, source
2. Calls `Gemini` with `with_structured_output(TriageResult)` — forces JSON output matching schema
3. LLM returns severity + category + entities + confidence + reasoning

**LLM Prompt role:** "You are a senior SRE. Classify incident severity P1–P4 and extract entities."

**Output written to state:**
```python
state["triage"] = TriageResult(
  severity="P1",
  category="database",
  entities=["postgres", "api-server"],
  confidence=0.97,
  reasoning="Complete outage with connection errors"
)
```

---

### Step 4 — Knowledge Agent runs (RAG retrieval)

**File:** `app/agents/knowledge.py` + `app/rag/retriever.py`

**Input:** `state["incident"]` + `state["triage"]`

**What it does:**
1. Builds a rich query string: `title + description + "severity:P1 category:database" + entities`
2. Sends query to ChromaDB via `retrieve(query, top_k=5)`
3. ChromaDB embeds the query with same `all-MiniLM-L6-v2` model
4. Finds top-5 most similar past incidents using cosine similarity
5. Returns similar incidents + runbook excerpts (if similarity > 0.5)

**No LLM call here** — pure vector search.

**Output written to state:**
```python
state["knowledge"] = KnowledgeResult(
  similar_incidents=[SimilarIncident(id, title, resolution, similarity_score), ...],
  runbook_excerpts=[RunbookExcerpt(source, content, relevance_score), ...],
  query_used="PostgreSQL down FATAL: remaining..."
)
```

---

### Step 5 — Conditional Routing

**File:** `app/agents/orchestrator.py` → `_route_by_severity()`

LangGraph calls this function to decide next node:

| Severity | Next Agent |
|---|---|
| P1 | `remediation_node` |
| P2 | `remediation_node` |
| P3 | `remediation_node` (proposes steps, no tool calls) |
| P4 | `notifier_node` (skip remediation entirely) |

---

### Step 6 — Remediation Agent runs (P1/P2/P3 only)

**File:** `app/agents/remediation.py`

**Input:** `state["incident"]` + `state["triage"]` + `state["knowledge"]`

**What it does:**
1. Formats similar past incidents + resolutions into prompt context
2. Calls `Gemini` with structured output `_RemediationPlan`
3. LLM returns: ordered fix steps + which tools to call + whether to auto-remediate
4. If severity is P1/P2 AND `auto_remediate=true`: calls up to 3 tools
5. For P3: steps proposed but tools NOT called

**Tool invocation (mocked):**
```python
TOOL_MAP["restart_service"].invoke({"service_name": "postgres"})
# returns fake: {"status": "success", "pod_new": "postgres-a3f9b2c1", ...}
```

**Tools available:**
| Tool | Does (mocked) |
|---|---|
| `restart_service` | Returns fake pod restart success |
| `rollback_deployment` | Returns fake rollback success |
| `create_pagerduty_alert` | Returns fake PagerDuty incident key |
| `scale_pods` | Returns fake scaling success |
| `run_db_query` | Returns fake SELECT query result (42 rows) |

**Output written to state:**
```python
state["remediation"] = RemediationResult(
  steps=["Terminate idle connections", "Increase max_connections", "Restart service"],
  tools_invoked=[ToolInvocation(tool_name, parameters, result, success), ...],
  auto_remediated=True,   # True only if tools were actually called
  requires_human=False
)
```

---

### Step 7 — Notifier Agent runs (always last)

**File:** `app/agents/notifier.py`

**Input:** entire state (incident + triage + knowledge + remediation)

**What it does:**
1. Formats all context into a human-readable prompt
2. Calls `Gemini` with structured output `_NotificationDraft`
3. LLM writes: one-line summary, Slack message (≤3 sentences), email subject + body
4. Generates `incident_id` = `INC-` + first 8 chars of trace_id uppercased

**Output written to state:**
```python
state["notification"] = NotificationOutput(
  incident_id="INC-B8F5609D",
  severity="P1",
  summary="PostgreSQL service experienced a P1 outage but was auto-remediated.",
  remediation_steps=[...],
  slack_message="- PostgreSQL down (P1), auto-remediated.\n- Actions: restarted service...",
  email_subject="[P1] PostgreSQL down",
  email_body="Dear on-call team...",
  trace_id="b8f5609d-..."
)
```

---

### Step 8 — FastAPI assembles final response

**File:** `app/main.py` → `process()` endpoint

Pulls fields from final state and returns `ProcessResponse`:

```json
{
  "trace_id": "b8f5609d-2bdd-4efe-aabd-21358495f4cc",
  "incident_id": "INC-4BC4512D",
  "severity": "P1",
  "category": "database",
  "summary": "PostgreSQL service experienced a P1 outage but was auto-remediated.",
  "remediation_steps": ["step1", "step2", "step3"],
  "tools_invoked": ["run_db_query", "restart_service"],
  "slack_message": "...",
  "similar_incidents_found": 0,
  "auto_remediated": true
}
```

`X-Trace-Id` header echoed back in HTTP response.

---

## LLM Call Summary

| Agent | LLM Called | Temperature | Purpose |
|---|---|---|---|
| Triage | Gemini | 0 | Deterministic classification |
| Knowledge | None | — | Pure vector search |
| Remediation | Gemini | 0 | Deterministic fix steps |
| Notifier | Gemini | 0.3 | Slightly creative writing |

Total LLM calls per request: **3**

---

## Data Flow Diagram

```
incidents.json
      │
      ▼ (one-time ingest)
ChromaDB (./chroma_db/)
      │
      │◄── queried by Knowledge Agent on every request
      │
      ▼

POST /process
      │
      ▼
[IncidentInput] ──────────────────────────────────────────┐
      │                                                    │
      ▼                                                    │
Triage Agent                                               │
  Gemini call #1                                           │
  → TriageResult (severity, category, entities)            │
      │                                                    │
      ▼                                                    │
Knowledge Agent                                            │
  ChromaDB vector search                                   │
  → KnowledgeResult (similar_incidents, runbook_excerpts)  │
      │                                                    │
      ▼                                                    │
[P4?] ──Yes──────────────────────────────────┐            │
      │                                       │            │
      ▼ No                                    │            │
Remediation Agent                             │            │
  Gemini call #2                              │            │
  → fix steps + tool calls (P1/P2 only)       │            │
      │                                       │            │
      ▼                                       ▼            │
Notifier Agent  ◄──────────────────────────────           │
  Gemini call #3                                          │
  → Slack msg + email + summary                           │
      │                                                   │
      ▼                                                   │
ProcessResponse ◄──────────────────────────────────────┘
```

---

## Running in Kubernetes

### How it deploys

```
kubectl apply -f k8s/   ← applies all 6 manifests in order
```

1. **Namespace** — isolates all resources under `incidentiq`
2. **ConfigMap** — injects non-secret env vars (`GEMINI_MODEL`, `CHROMA_DB_PATH=/data/chroma_db`, etc.)
3. **Secret** — injects `GOOGLE_APPLICATION_CREDENTIALS` and `LANGCHAIN_API_KEY` from `kubectl create secret`
4. **PVC** — provisions 2Gi persistent disk mounted at `/data/chroma_db` in every pod
5. **Deployment** — runs 2 replicas of the FastAPI container, each with readiness + liveness probes
6. **Service** — LoadBalancer exposes port 80 externally, routes to container port 8000

### Probe flow on startup

```
Pod starts
    │
    ├── initialDelaySeconds: 10
    │
    ▼
K8s calls GET /health every 15s
    │
    ├── /health checks ChromaDB ──► "chroma": "ok"
    │
    ▼
readinessProbe passes → pod added to LoadBalancer pool
    │
    ▼
Traffic starts flowing to pod
```

If `/health` returns error (e.g., ChromaDB volume not mounted yet):
→ pod stays out of rotation until it recovers — **no traffic loss**

### Why PVC matters

ChromaDB is file-based SQLite on disk. Without a PVC:
- Pod restart = `/data/chroma_db` gone = empty vector store = P4 noise never detected
- With PVC: volume persists across pod restarts and redeployments — no re-ingest needed

---

## What Is Real vs Mocked

| Component | Real | Mocked |
|---|---|---|
| FastAPI server | ✅ | |
| LangGraph routing | ✅ | |
| Gemini LLM calls | ✅ | |
| ChromaDB vector search | ✅ | |
| Sentence-transformer embeddings | ✅ | |
| Pydantic validation | ✅ | |
| Structured JSON logging | ✅ | |
| `restart_service` | | ✅ fake response |
| `rollback_deployment` | | ✅ fake response |
| `create_pagerduty_alert` | | ✅ fake PD key |
| `scale_pods` | | ✅ fake k8s response |
| `run_db_query` | | ✅ hardcoded 42 rows |
| Slack/email delivery | | ✅ text only, not sent |
