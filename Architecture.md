# AI System Architecture — Interview Answer

## One-Sentence Summary *(say this first)*

> "I decompose AI systems into: interface, orchestration, agents, data, and observability — then explain how data flows through each layer and what tradeoffs drove each design choice."

This anchors the answer before details. Interviewer then asks what they care about.

---

## Framework: 5 Layers

### 1. Input / Interface Layer
- How data enters (REST API, queue, webhook)
- Validation, auth, rate limiting
- **This project:** `POST /process` via FastAPI

### 2. Orchestration Layer
- Who routes work to whom
- State machine vs supervisor vs DAG
- **This project:** LangGraph supervisor with conditional routing

### 3. Agent / Model Layer
- What each agent does, why separated
- Tool use, RAG, memory
- **This project:** Triage → Knowledge → Remediation → Notifier

### 4. Data / Memory Layer
- Vector store, relational DB, cache
- Retrieval strategy (semantic search, chunking)
- **This project:** ChromaDB with `sentence-transformers` embeddings

### 5. Output / Observability Layer
- Structured responses, logging, tracing
- Human-in-the-loop hooks
- **This project:** `trace_id` per request, structured JSON logs, LangGraph `interrupt()` for P1

---

## Deployment Architecture (K8s)

```
                        Internet
                            │
                    LoadBalancer :80
                            │
                ┌───────────┴───────────┐
                │   incidentiq namespace │
                │                       │
                │  Pod 1 (replica)      │
                │  ┌─────────────────┐  │
                │  │  FastAPI :8000  │  │
                │  │  LangGraph      │──┼──► OpenAI API
                │  │  ChromaDB       │  │
                │  └────────┬────────┘  │
                │           │           │
                │  Pod 2 (replica)      │
                │  ┌─────────────────┐  │
                │  │  FastAPI :8000  │  │
                │  └────────┬────────┘  │
                │           │           │
                │   PVC: chroma-pvc     │  ← shared 2Gi volume
                └───────────────────────┘
```

**Readiness probe:** `GET /health` every 15s — pod only gets traffic when ChromaDB is mounted and responding
**Liveness probe:** `GET /health` every 30s — pod restarted after 5 failures
**PVC:** ChromaDB persists to disk across pod restarts — no re-ingest needed

---

## Key Tradeoffs to Mention

| Decision | Why It Matters |
|---|---|
| Multi-agent vs monolith | Separation of concerns, testability |
| RAG vs fine-tuning | Cost, freshness, flexibility |
| Supervisor vs pipeline | Dynamic routing vs determinism |
| Mocked tools vs real | Safety, testability, demo-ability |

---

## Flow Diagram

```
User Request
    │
    ▼
POST /process (FastAPI)
    │
    ▼
Orchestrator (LangGraph Supervisor)
    │
    ├──► Triage Agent        → classify severity P1–P4
    │
    ├──► Knowledge Agent     → RAG retrieval from ChromaDB
    │
    ├──► Remediation Agent   → fix steps + tool calls (P1/P2/P3 only)
    │         │
    │         ├── restart_service()
    │         ├── rollback_deployment()
    │         ├── create_pagerduty_alert()
    │         └── scale_pods()
    │
    └──► Notifier Agent      → format final response
```

---

## Severity Routing

| Severity | Pipeline |
|---|---|
| **P1 / P2** | Full pipeline + tool calls auto-invoked |
| **P3** | Remediation proposed, tools NOT auto-invoked |
| **P4** | Skip remediation → straight to notifier |

---

## Terminology Q&A

### Q: What does "Triage" mean?

**Triage** = classify incident by severity before doing anything else.

Medical analogy: ER doctor sees patients, decides who needs surgery NOW vs who can wait.

| Severity | Meaning | Action |
|---|---|---|
| **P1** | Production down, all users affected | Fix immediately, wake someone up |
| **P2** | Major feature broken, partial outage | Fix within hours |
| **P3** | Degraded performance, workaround exists | Fix within day |
| **P4** | Minor bug, cosmetic issue | Fix in next sprint |

In IncidentIQ: Triage Agent reads incident text → asks LLM → returns `P1`/`P2`/`P3`/`P4` → orchestrator routes accordingly.

---

### Q: What does "Remediation" mean?

**Remediation** = fixing the problem.

After triage says "this is P1" → remediation agent figures out *how* to fix it.

Steps:
1. Get context from RAG (what fixed similar incidents before)
2. Generate fix steps
3. Call tools to execute fix

| Tool | What it does |
|---|---|
| `restart_service()` | Restart crashed pod/container |
| `rollback_deployment()` | Revert to last known good version |
| `create_pagerduty_alert()` | Wake up on-call engineer |
| `scale_pods()` | Add more replicas to handle load |

> **Triage = diagnose. Remediation = treat.**
