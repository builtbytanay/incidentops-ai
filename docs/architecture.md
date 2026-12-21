# Architecture decisions

## 1. Durable state belongs to the application database

CrewAI Flow defines stage order; the `incidents.checkpoints` JSON document records completed typed outputs transactionally. PostgreSQL is authoritative in Compose. We deliberately avoid a second CrewAI SQLite Flow-persistence history as a competing source of job state. A resumed worker constructs a new Flow and skips stored stages.

The normal path is `queued → running → awaiting_review → approved/rejected`. Revision returns to `queued`, increments revision, preserves triage/investigation, and invalidates review/report. The prior report is retained in its review audit event. Failure returns to `failed`; explicit retry requeues with checkpoints intact.

## 2. Level-triggered dispatch closes the database/broker gap

The accepted database row is also the durable pending-work record. Celery beat runs a dispatcher every 15 seconds. If Redis is unavailable after submission, the database row remains discoverable. Dispatch is at least once and duplicate deliveries are expected.

There is no distributed transaction across PostgreSQL and Redis. We prefer redispatch plus atomic claims over assuming a broker publish always happens after a successful request. Pending work is bounded to 100 IDs per sweep; larger backlogs need pagination/fairness tuning.

## 3. Leases fence writes; they do not guarantee exactly-once inference

Atomic conditional `UPDATE` acquires a claim with a fresh random token and expiry. Checkpoint writes require that same token and a nonexpired lease. A reclaimed job prevents the old worker from publishing a stale result. Leases renew after each stage, not continuously. Default lease duration is 180 seconds; each agent has a 120-second execution limit. Celery uses soft/hard task limits of 540/570 seconds and Redis visibility timeout of 600 seconds.

A provider call might finish after a lease expires, or a process might die after receiving a result but before saving it. The next claim can repeat that call and incur additional cost. No exactly-once or zero-duplicate-billing guarantee is made. Slow/hung calls must be bounded by provider timeouts, process limits, budgets, and operational monitoring.

## 4. Revisions use optimistic concurrency

Review requests include `expected_revision`. Updates require `awaiting_review` and a matching revision; competing/stale actions return `409`. State transition and audit insertion share a transaction. Approval records review of a proposed response only; there is no remediation executor.

## 5. Agents do bounded reasoning; code enforces contracts

The four roles have distinct typed outputs and prior-stage context. Evidence tools are read-only and expose uploaded events within the prevalidated service/window. They cannot request arbitrary URLs, execute shell commands, or change infrastructure. Tool calls use in-memory data and have no external query latency; future remote connectors must enforce their own timeouts and scope.

Pydantic validates structure; code rejects unknown event references. These checks do not prove a statement is true, relevant, or entailed by the cited event. Prompt instructions against embedded source instructions are defense in depth, not a complete prompt-injection defense.

## 6. Observability follows saved work

Successful stage attempts persist elapsed time and reported usage. `/api/metrics` reconstructs stage counts, saved duration, token counts, configured-price estimates, and unpriced-stage count from database records. Failed/abandoned calls may have unknown usage; this is not a billing ledger. Counts change if records are deleted. The current exporter scans attempt rows and should be replaced with aggregate queries/materialized summaries for large installations.

Optional OpenTelemetry spans export to an explicitly configured OTLP HTTP endpoint. Span attributes contain incident ID, revision, and mode, not prompts or source contents. CrewAI's own optional telemetry is disabled separately. The application does not promise that upstream framework/provider exception logs never include sensitive values; control log access and review provider settings.

## 7. Scope and future scaling

The shared service token grants access to all incidents. Authentication is not tenant isolation. Multi-tenant use requires identity, authorization checks, tenant-scoped unique keys and queries, and separate provider budgets. PostgreSQL supports concurrent workers; SQLite is only the lightweight local/test backend.

`create_all` bootstraps this initial schema; it is not a schema-migration strategy. Before evolving a deployed database, introduce versioned migrations and rollback procedures. Implement retention, pagination, load tests, queue-depth alerting, rate limiting, ingress TLS, backups, and disaster-recovery drills before an external rollout.
