# 5-Minute Demo Script — IncidentIQ

## Before you start (setup, ~2 min before)

```bash
# Terminal 1 — server
source .venv/bin/activate
uvicorn app.main:app --reload

# Terminal 2 — curl commands

# Verify healthy + data ingested
curl http://localhost:8000/health
# Expect: {"status":"ok","incidents_indexed":50,...}
```

---

## [0:00–0:30] Hook — The Problem

> "It's 3AM. PagerDuty fires. You wake up, groggy.
> You spend 30 minutes reading logs, searching Confluence, running commands.
> Most of that time is information gathering — not fixing.
> IncidentIQ does those 30 minutes in under 10 seconds."

---

## [0:30–1:30] Architecture Walk (slide 3)

Point at diagram, say:

> "Four agents in a LangGraph pipeline. Triage always runs first — classifies P1 through P4.
> Knowledge agent does RAG over historical incidents so it knows what worked before.
> Remediation only fires for P1, P2, P3 — and for P1/P2 it actually calls the tools.
> Notifier wraps everything into a Slack message and summary.
> P4 noise? Skips remediation entirely, straight to notify."

---

## [1:30–3:00] Demo — P1 Incident

Paste in Terminal 2, talk through the response:

```bash
curl -s -X POST http://localhost:8000/process \
  -H "Content-Type: application/json" \
  -d '{
    "title": "PostgreSQL down",
    "description": "FATAL: remaining connection slots reserved for replication",
    "source": "pagerduty",
    "timestamp": "2026-06-06T10:00:00Z"
  }' | python3 -m json.tool
```

**While waiting (~5s), say:**
> "Gemini is running triage, hitting the vector store, generating remediation steps."

**Point at response fields:**
- `"severity": "P1"` → "Correctly classified critical"
- `"tools_invoked": ["restart_service", "create_pagerduty_alert"]` → "Tools auto-fired because P1"
- `"remediation_steps"` → "Ordered steps with context from past incidents"
- `"slack_message"` → "Ready to post to #incidents"
- `"trace_id"` → "Every request tagged end-to-end"

---

## [3:00–3:45] Demo — P4 Noise Filtering

```bash
curl -s -X POST http://localhost:8000/process \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Scheduled maintenance reminder",
    "description": "Routine disk cleanup at 2AM UTC. No action required.",
    "source": "internal",
    "timestamp": "2026-06-06T10:00:00Z"
  }' | python3 -m json.tool
```

**Point at:**
- `"severity": "P4"` → "Noise correctly identified"
- `"tools_invoked": []` → "Nothing fired"
- `"auto_remediated": false` → "On-call not paged"

> "This is the noise reduction story. P4s never wake anyone up."

---

## [3:45–4:30] LangSmith (optional — only if LANGCHAIN_TRACING_V2=true)

Open browser → smith.langchain.com → project "IncidentIQ"

> "Every agent node traced. I can see triage took 1.2 seconds, what prompt went in,
> what came out, token cost per step. This is how you debug a multi-agent system."

Point at the run named `incident-XXXXXXXX` → expand nodes.

---

## [4:30–5:00] Close

> "MTTR from 45 minutes to under 10 seconds for information gathering.
> The on-call engineer gets a Slack message with severity, root cause hypothesis,
> ordered remediation steps, and auto-executed tool calls for P1.
> They wake up to a half-solved incident."

---

## Likely Q&A

**Q: What if the LLM is wrong about severity?**
→ Confidence score is returned. Could add human approval gate for P1 — LangGraph `interrupt()` is designed for exactly this. Not wired yet, 30-min add.

**Q: What about hallucinated remediation steps?**
→ RAG grounds the remediation agent in real past incidents. Steps come from what actually worked before, not invented.

**Q: Production-ready?**
→ No — `graph.invoke()` blocks event loop, ChromaDB embedded doesn't scale multi-worker, no auth on endpoints. Prototype that proves the architecture.

**Q: Cost?**
→ ~$0.01–0.03 per incident with Gemini (4 LLM calls, ~2k tokens each). Cheap relative to 1 hour of on-call time.
