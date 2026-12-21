# IncidentOps AI

Evidence-grounded incident investigation with CrewAI, durable jobs, human review, and a React operations dashboard.

![IncidentOps investigation dashboard](docs/dashboard.png)

[Watch the recorded browser demo](docs/demo.mp4) · [Verified CI run](https://github.com/builtbytanay/incidentops-ai/actions/runs/50688451787) · [Validation record](docs/verification.md)

## Build milestones

1. Foundation and replayable incident fixtures.
2. Bounded evidence tools and typed CrewAI investigation Flow.
3. Durable jobs, checkpoints, leases, and duplicate-alert handling.
4. Authenticated API, human review, and audit history.
5. React incident dashboard.
6. Evaluation benchmarks and recovery tests.
7. Docker Compose, sample checkout failure, CI, and operational documentation.

All milestones have been individually committed and pushed through [PR #1](https://github.com/builtbytanay/incidentops-ai/pull/1). Operational documentation, human-annotation scoring, and validation media were added in follow-up commits on the same PR.

Each milestone is committed and pushed independently. Demo mode uses scripted responses through real CrewAI orchestration; live mode is opt-in and billable. This is a reference implementation, not a deployed service.

## Quick start: full stack

Requires Docker Engine with Compose. No LLM API key is needed for the scripted demo.

```sh
cp .env.example .env
docker compose up --build -d
```

Open **http://localhost:8000**, enter the `APP_API_KEY` from your `.env`, then choose **Replay sample incident**. The worker picks up queued work within the 15-second dispatch interval. Review the report, inspect evidence, request a revision, and approve or reject it. The API reference is at **http://localhost:8000/docs**.

The development API token and PostgreSQL password in `.env.example` are placeholders. Replace them for a shared environment. Compose binds exposed services to loopback and keeps PostgreSQL/Redis private to its network.

## Architecture

```mermaid
flowchart LR
    U[React dashboard / alert producer] --> API[FastAPI + authentication]
    API --> DB[(PostgreSQL: jobs, checkpoints, audit)]
    DB --> D[Periodic durable-work dispatcher]
    D --> R[Redis broker]
    R --> W[Celery worker]
    W --> F[CrewAI typed Flow]
    F --> T[Triage analyst]
    T --> I[Evidence investigator]
    I --> H[Hypothesis reviewer]
    H --> P[Incident reporter]
    P --> DB
    DB --> U
    U --> G[Approve / reject / request revision]
    G --> API
    W --> O[Optional OTLP spans]
```

Each agent has a focused task and typed output. A CrewAI Flow owns execution order; application-managed database checkpoints own durable recovery. The operator approves a **report and proposed mitigation**. The system never applies infrastructure changes.

## What is implemented

| Capability | Behavior |
| --- | --- |
| Bounded evidence | Uploaded events only; one service and at most a one-hour window; maximum 200 events; tool returns at most 20 at a time |
| Evidence guardrail | Every cited event ID must exist in the incident; malformed typed output fails the stage |
| Durable work | An accepted incident is committed before queue dispatch; periodic polling redispatches queued/expired work |
| Duplicate handling | Unique alert ID returns the existing incident; conflicting content returns `409` |
| Worker recovery | Checkpointed stages are skipped after restart; lease tokens fence stale writes |
| Retry budget | At most five claims before a failed state; explicit retry preserves successful checkpoints |
| Human review | Revision-aware approve/reject/revise; stale review returns `409`; prior reports retained in audit |
| Observability | Persisted attempt duration, token usage, optional token-price estimates, authenticated Prometheus endpoint, optional OpenTelemetry spans |
| Dashboard | Progress, evidence browser, report, uncertainty, activity, review controls, failed-job retry, JSON submission |
| Reproducibility | Python and npm lockfiles; synthetic fixtures; a benchmark artifact; browser and full-stack CI |
| Fault demonstration | A synthetic checkout release can emit failures; CI kills a worker after triage and checks recovery |

## Demo versus live

**Demo mode is a scripted regression harness.** Its responses are selected by simple fixture rules and passed through actual CrewAI agents/tasks. It demonstrates orchestration, persistence, tool bounds, review, and recovery. It does not demonstrate autonomous reasoning or establish real root-cause accuracy.

For live generation, set these in your local `.env` and restart/recreate the application containers:

```dotenv
APP_MODE=live
LLM_MODEL=openai/YOUR_ENABLED_MODEL_ID
OPENAI_API_KEY=YOUR_PROVIDER_KEY
```

Choose a model enabled on your account that supports the configured Chat Completions parameters (`max_tokens`, provider timeout). No live calls are made by CI. Supplied evidence and prior stage outputs are sent to that provider. There is no live log-platform connector or web browsing: upload evidence through the incident API. See [CrewAI LLM configuration](https://docs.crewai.com/en/concepts/llms).

## Trigger an actual synthetic checkout failure

```sh
curl -X POST http://localhost:8001/deploy/v2
curl -X POST http://localhost:8001/checkout
curl http://localhost:8001/incident > /tmp/checkout-incident.json
curl http://localhost:8000/api/incidents \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: local-development-token-change-me' \
  --data-binary @/tmp/checkout-incident.json
```

The checkout request intentionally returns `500` for synthetic release `v2`. After investigating, restore the sample explicitly with `curl -X POST http://localhost:8001/deploy/v1`. Human approval itself changes no release. The simulator is not a payment processor and has no production credentials.

## Local development without Docker

Python 3.11–3.13, Node 24+, and [uv](https://docs.astral.sh/uv/) are required. SQLite and a local polling worker replace PostgreSQL/Redis/Celery only for this local path.

```sh
uv sync --frozen
cd frontend
npm ci
npm run build
cd ..
export APP_API_KEY=local-development-token-change-me
uv run --frozen uvicorn incidentops.api:app --host 127.0.0.1 --port 8000
```

In a second terminal, set the same `APP_API_KEY`, then run `uv run --frozen python -m incidentops.local_worker`. Both processes must start from the repository root. For frontend hot reload, `cd frontend && npm run dev`; Vite proxies API requests to port 8000.

## API

All `/api/*` endpoints require `X-API-Key`. Health routes are public.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/incidents` | Validate, redact common secret patterns, persist; return ID and `created` flag with `202` |
| GET | `/api/incidents` | Latest 100 incident summaries |
| GET | `/api/incidents/{id}` | Payload, state, checkpoints, saved attempt metrics, and audit |
| POST | `/api/incidents/{id}/reviews` | `{decision, comment, expected_revision}` |
| POST | `/api/incidents/{id}/retry` | Requeue a failed incident without discarding checkpoints |
| GET | `/api/fixtures` | Synthetic input cases |
| GET | `/api/metrics` | Prometheus exposition from persisted records |
| GET | `/health/live` | API process liveness |
| GET | `/health/ready` | API configuration/database readiness; not worker or provider readiness |

## Test and evaluate

```sh
uv run --frozen ruff check .
uv run --frozen pytest -q
uv run --frozen python -m incidentops.evaluate
cd frontend
npx playwright install --with-deps chromium
npm run build
npm run test:e2e
```

The browser test launches a disposable API/polling worker with a temporary database, records a video, and exercises replay → evidence → revision → approval, plus mobile overflow and browser-error checks. CI publishes its video/screenshot and evaluation JSON as run artifacts.

[Measured scripted benchmark](docs/evaluation.json): three fixture cases matched their scripted expected labels with no invalid-reference stages. These figures are **fixture regression results**, not an evaluation of live model reasoning. Semantic unsupported-claim rate remains unmeasured; ID validation cannot establish factual entailment. See the [evaluation protocol](docs/evaluation.md).

Full-stack CI builds the image, starts PostgreSQL/Redis/Celery/API/sample checkout, triggers a failure, kills the worker after triage, and verifies resumed processing, no second triage attempt, human revision, approval, and explicit sample restoration.

## Operational details

See [design decisions](docs/architecture.md), [operations and recovery](docs/operations.md), and [evaluation protocol](docs/evaluation.md). This project uses a shared service token, not per-user authorization. It has not been load-tested or deployed to a public environment.

Important boundaries: at-least-once processing can repeat a provider call if a worker dies before its checkpoint commits; recorded token costs cover saved successful stages, not a complete provider billing ledger. Redaction handles a few common patterns and does not guarantee removal of sensitive data. Stored evidence, output, local CrewAI metadata, and audit history need access controls and retention policies.
