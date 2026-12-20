# Operations and recovery

## Launch and inspect

```sh
cp .env.example .env
docker compose up --build -d
docker compose ps
docker compose logs --tail 100 worker beat
curl http://localhost:8000/health/ready
curl -H 'X-API-Key: local-development-token-change-me' http://localhost:8000/api/metrics
```

Set a unique API token and PostgreSQL password in `.env` for a shared setup. The sample Compose database URL assumes a URL-safe password. Use a properly URL-encoded database URL when adapting the deployment. Rotate credentials through your secret manager; do not commit `.env`.

The API can persist submissions while broker/worker service is unavailable. Readiness only tests database access; monitor worker/beat independently. An accumulating queued count or expired lease is an operational signal. Redis persistence reduces broker loss, and the database dispatcher recovers undispatched work even if broker messages are lost.

## Restart a worker

Kill/restart the worker container and wait for the current 180-second lease to expire plus the dispatch interval. A replacement skips committed checkpoints. Five exhausted claims cause `failed`; review the cause, then use `POST /api/incidents/{id}/retry`. Regular provider errors fail immediately rather than creating an unlimited automatic retry loop.

CI accelerates the recovery demonstration with `DEMO_LEASE_SECONDS=5` and `DEMO_PAUSE_AFTER_TRIAGE=30`. These explicit fault-test settings apply only to scripted demo jobs and are not used by live jobs. The test waits for persisted triage, kills the worker, restarts it, and verifies that triage was not repeated. Leave these variables unset for normal operation.

## Review and revise

Review comments are stored with the current report snapshot. `revise` keeps evidence triage/investigation and recomputes the skeptical review/report stages with the comment as context. Demo responses are scripted and do not intelligently adapt to comments; live behavior requires evaluation. Approval never runs a shell command, deploys, rolls back, or sends a notification.

## Cost and trace configuration

Set `INPUT_USD_PER_MILLION` and `OUTPUT_USD_PER_MILLION` to your model's actual rates to estimate completed-stage cost. Leave blank for an explicit unpriced state. Account for cached/reasoning tokens and provider-specific billing when adapting this approximation. Configure provider-side spend budgets separately.

Set `INCIDENTOPS_OTLP_ENDPOINT` to a full traces endpoint such as `http://collector:4318/v1/traces` before starting workers. The application then enables its own OpenTelemetry provider while CrewAI telemetry remains disabled. If you explicitly override `OTEL_SDK_DISABLED=true`, tracing stays disabled. Configure authentication/TLS for your collector outside this reference Compose file.

## Data and access

PostgreSQL stores sanitized uploaded events, checkpoint outputs, review comments, and report snapshots. Regex-based redaction is incomplete; scrub sensitive data before submission. CrewAI may store local execution metadata in `/app/data/crewai`. The browser retains the service API key only in component memory, not localStorage.

Back up PostgreSQL and define retention/deletion policies for database records, generated media, logs, and the CrewAI data volume. There is no retention scheduler or deletion endpoint in this implementation. The sample checkout keeps synthetic events in memory and loses them on restart.

`docker compose down` stops the local stack and preserves named volumes. `docker compose down -v` deletes demo data; CI uses it only for its disposable stack.
