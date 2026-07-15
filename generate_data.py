"""
Generate 25 synthetic production incidents and save to data/incidents.json.
Uses Gemini via Vertex AI. Requires GCP_PROJECT + application-default credentials
(or GOOGLE_APPLICATION_CREDENTIALS) set in .env or environment.
"""

import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
import vertexai
from vertexai.generative_models import GenerativeModel

load_dotenv()

PROMPT = """Generate 25 realistic production incidents as a JSON array.
Each object must have exactly these fields:
- id (string, format INC-001 through INC-025)
- title (short alert title, like a real PagerDuty alert)
- description (2-3 sentences, includes actual error messages and metrics)
- severity (one of: P1, P2, P3, P4)
- category (one of: database, network, application, infra)
- resolution (the actual fix that worked, 1-3 sentences)
- resolved_at (ISO 8601 timestamp in 2025)

Severity distribution: 4 P1, 7 P2, 8 P3, 6 P4.
Category distribution: 7 database, 6 network, 6 application, 6 infra.

Cover these scenarios (at least one each):
- PostgreSQL connection pool exhausted
- OOMKilled pods in Kubernetes
- Disk full on app server
- Redis high CPU causing cache misses
- DNS resolution failures
- TLS/SSL certificate expiry
- Slow database queries degrading API latency
- API rate limit exceeded
- Failed deployment rollback needed
- Network partition between services
- Memory leak in application
- Load balancer health check failures
- S3 bucket access denied
- Kafka consumer lag spike
- Elasticsearch cluster yellow state

Output valid JSON only. No markdown, no explanation, just the JSON array."""


def generate(output_path: Path) -> None:
    project = os.getenv("GCP_PROJECT", "")
    if not project:
        print("ERROR: GCP_PROJECT not set", file=sys.stderr)
        sys.exit(1)

    vertexai.init(project=project, location=os.getenv("GCP_LOCATION", "us-central1"))
    model = GenerativeModel(os.getenv("GEMINI_MODEL", "gemini-1.5-pro"))

    print("Calling Gemini (Vertex AI) to generate 25 synthetic incidents...")
    response = model.generate_content(
        PROMPT,
        generation_config={
            "temperature": 0.8,
            "response_mime_type": "application/json",
        },
    )

    raw = response.text
    parsed = json.loads(raw)

    # Handle both {"incidents": [...]} and direct array
    if isinstance(parsed, dict):
        incidents = next(iter(parsed.values()))
    else:
        incidents = parsed

    if not isinstance(incidents, list):
        print(f"ERROR: Expected list, got {type(incidents)}", file=sys.stderr)
        sys.exit(1)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(incidents, indent=2))
    print(f"Saved {len(incidents)} incidents to {output_path}")


if __name__ == "__main__":
    generate(Path("data/incidents.json"))
