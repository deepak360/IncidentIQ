---
marp: true
theme: default
paginate: true
style: |
  section {
    font-family: 'Segoe UI', sans-serif;
    background: #0f1117;
    color: #e2e8f0;
  }
  h1 { color: #60a5fa; font-size: 2rem; }
  h2 { color: #93c5fd; font-size: 1.5rem; border-bottom: 2px solid #1e3a5f; padding-bottom: 0.3rem; }
  h3 { color: #7dd3fc; }
  code { background: #1e2a3a; padding: 0.2em 0.4em; border-radius: 4px; color: #86efac; }
  pre { background: #1a2332 !important; border: 1px solid #2d4a6a; border-radius: 8px; }
  strong { color: #fbbf24; }
  ul li { margin: 0.4em 0; }
  .columns { display: grid; grid-template-columns: 1fr 1fr; gap: 2rem; }
---

# IncidentIQ
## AI-Powered DevOps Incident Triage

> *From alert noise to resolved incident — autonomously*

**HCL Hackathon 2025**
Deepak Pandey

---

## The Problem

**On-call engineers face this at 3AM:**

- Alert fires → slack ping → groggy engineer wakes up
- Manually checks dashboards, logs, runbooks
- Triages severity by gut feel
- Searches Confluence for "last time Postgres died..."
- Copy-pastes steps, runs commands, hopes it works

**Result:** Mean Time To Resolve (MTTR) = **45–90 minutes**
Most of that time is *information gathering*, not fixing.

> **What if an AI could do the first 30 minutes in 10 seconds?**

---

## Architecture

```
POST /process
     │
     ▼
┌─────────────────────────────────────────────┐
│          LangGraph Supervisor               │
│                                             │
│  Triage ──► Knowledge ──► Remediation       │
│  Agent      Agent (RAG)    Agent            │
│                    │                        │
│              ┌─────┘  P4: skip              │
│              ▼                              │
│          Notifier Agent ──► Response        │
└─────────────────────────────────────────────┘
     │                    │
  ChromaDB            Gemini
  (incidents)        (reasoning)
```

**Stack:** FastAPI · LangGraph · LangChain · ChromaDB · Gemini (Vertex AI)

---

## The 4 Agents

| Agent | Does | Always? |
|-------|------|---------|
| **Triage** | Classify P1–P4 + category + entities | Yes |
| **Knowledge** | RAG over past incidents + runbooks | Yes |
| **Remediation** | Step-by-step fix + tool calls | P1/P2/P3 only |
| **Notifier** | Slack message + email + summary | Yes (last) |

**Mocked DevOps tools:**
`restart_service` · `rollback_deployment` · `create_pagerduty_alert` · `scale_pods`

**P1/P2** → tools auto-invoked · **P3** → steps proposed, no auto-run · **P4** → straight to notify

---

## Live Demo

**Scenario 1 — P1 Database Outage**
```bash
curl -X POST http://localhost:8000/process \
  -d '{"title": "PostgreSQL down",
       "description": "FATAL: remaining connection slots reserved for replication",
       "source": "pagerduty"}'
```
→ Triage: **P1 / database** · Tools invoked: `restart_service`, `create_pagerduty_alert`

**Scenario 2 — P4 Noise**
```bash
curl -X POST http://localhost:8000/process \
  -d '{"title": "Scheduled maintenance reminder",
       "description": "Routine disk cleanup at 2AM UTC. No action required.",
       "source": "internal"}'
```
→ Triage: **P4** · Remediation skipped · Notification only

**LangSmith** → every agent node traced, latency per step visible

---

## Observability: LangSmith

Every request creates a named trace: `incident-{trace_id[:8]}`

```
incident-3f8a1b2c
├── triage_node        → 1.2s   P1 / database
├── knowledge_node     → 0.8s   3 similar incidents found
├── remediation_node   → 2.1s   4 steps, 2 tools invoked
└── notifier_node      → 0.9s   Slack + email generated
```

- Full prompt/response at each node
- Token usage per agent
- Metadata: `trace_id`, `source`, `title`
- `X-Trace-Id` header on every HTTP response

---

## Production Deployment — Kubernetes

```
          LoadBalancer :80
                │
    ┌───────────┴───────────┐
    │  Pod 1  FastAPI:8000  │──┐
    │  Pod 2  FastAPI:8000  │  ├──► OpenAI API
    └───────────┬───────────┘  │
                │              │
          PVC: chroma_db       │  ← persists across restarts
    └───────────────────────┘
```

**Readiness probe** — `GET /health` every 15s
Pod only receives traffic when ChromaDB is mounted and responding.
Zero-downtime rolling updates built in.

```bash
kubectl apply -f k8s/
kubectl rollout status deployment/incidentiq -n incidentiq
```

---

## Lessons Learned

**What worked well:**
- LangGraph conditional routing = clean P1/P4 branching with no spaghetti `if` chains
- Pydantic v2 at every agent boundary → caught schema bugs early
- `MOCK_LLM=true` made tests fast and deterministic

**What broke in production (honest):**
- `graph.invoke()` is synchronous → blocks FastAPI event loop under load
- ChromaDB embedded + multi-worker = file lock contention
- Empty vector store = silent degradation (no error surfaced)

**If I had one more week:**
- Async graph execution (`asyncio.run_in_executor`)
- Stream SSE responses to the client
- Real PagerDuty + Slack webhooks
- Human-in-the-loop `interrupt()` for P1 confirmation

