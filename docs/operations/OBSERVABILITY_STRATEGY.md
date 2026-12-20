# Observability strategy

| | |
| --- | --- |
| Status | Structured JSON logs implemented (#228). Traces and metrics are design targets; none are collected yet. |
| Version | 0.1.0 |
| Date | 2026-12-17 |

Observability has to explain a candidate's failed submit or a stuck workspace without collecting the candidate's answers into the telemetry system.

## 1. Signals

| Signal | Tool | Phase |
| --- | --- | --- |
| Structured logs | JSON to stdout, collected by the cluster | 1 |
| Traces | OpenTelemetry, OTLP export | 1 |
| Metrics | Prometheus client, scraped | 1 |
| Dashboards | Grafana, provisioned later from the repo | When a cluster exists |
| Alerts | Prometheus rules | With the first shared environment |
| Error tracking | Not selected | Optional, must scrub payloads |

Libraries: OpenTelemetry SDK for Python and for Next.js, Prometheus instrumentation on the API and worker. Vendor choice for the collector is the operator's. The applications speak OTLP and Prometheus exposition, so they are not bound to one SaaS.

## 2. Log schema

Every line is one JSON object.

| Field | Required |
| --- | --- |
| `timestamp` | yes, UTC |
| `level` | yes |
| `message` | yes |
| `service` | `api`, `worker`, `web`, `beat` |
| `correlation_id` | yes on request and task lines |
| `trace_id`, `span_id` | when a span is current |
| `organization_id` | when a tenant is resolved |
| `user_id` | when a session is resolved |
| `route` | API |
| `status` | API |
| `duration_ms` | API and tasks |
| `event_type` | domain events, for example `attempt.submitted` |
| `error_type` | on failures, class name, not message if the message is user content |

Forbidden in logs: invitation tokens, session cookies, `Authorization` headers, OIDC codes, answer keys, submission bodies, hidden tests, object pre-signed URLs, and raw SQL with binds.

A unit test in Phase 1 logs a request that contains a known secret marker and asserts the marker is absent from the captured log.

### 2.1 Implemented (#228)

`skillforge.logs` is a stdlib formatter. The API and the Celery worker and beat (through the `setup_logging` signal) write one JSON object per line to stdout. Only allow-listed fields are emitted:

- `correlation_id`, `organization_id`, `user_id`;
- `method`, `route`, `status`, `duration_ms`;
- `task`, `event_type`, `message_id`, `attempts`, `dead_lettered`, `error_type`.

The API writes one `request` line per request. The line carries the route template, never the raw path or query string. Requests refused by the CSRF check are logged too. Uvicorn's own access log is disabled because it prints the query string, which can carry an OIDC code. Library messages keep their template, but their arguments are not rendered: Celery would otherwise print task results. Outbox consumer failures log the event type, message id, attempt count and exception class; the exception text is never logged. Not yet implemented: `trace_id`/`span_id` (section 3) and a `task` line with `duration_ms` per Celery task.

## 3. Traces

One trace per HTTP request. The correlation id returned to the client is the trace id.

Spans:

- HTTP server span.
- Database transaction span. Attribute `db.system=postgresql`. No statement parameters.
- Outbox insert as an event on the transaction.
- Celery consumer span linked to the producer by the trace context stored on the outbox row.

The outbox payload includes `traceparent` so evaluation work continues the submit trace. That is the main debugging story for "submit succeeded but the score never appeared".

Sampling: 100% in local and staging, and a proposed 10% plus 100% of errors in production. Head-based sampling is acceptable at Phase 1 volume. Keep all traces for `evaluation` and `workspace` operations even when general sampling drops, because those are the rare expensive paths. Proposed: always sample those two.

## 4. Metrics

Names use the Prometheus suffix conventions.

| Metric | Labels | Use |
| --- | --- | --- |
| `http_requests_total` | `route`, `status` | Traffic and errors. Route is the template, not the UUID. |
| `http_request_duration_seconds` | `route` | Latency |
| `evaluation_duration_seconds` | `strategy`, `state` | Scoring time |
| `evaluation_timeouts_total` | `strategy` | Bad strategies |
| `outbox_backlog` | `event_type` | Dispatcher health |
| `attempts_expired_total` | | Sweep activity |
| `workspace_state` | `provider`, `state` | Phase 2 gauge |
| `workspace_provision_duration_seconds` | `provider` | Phase 2 |
| `auth_failures_total` | `reason` | Abuse, low cardinality reasons only |

Do not label metrics with organization id if cardinality becomes the tenant count of a SaaS. Phase 1 may include `organization_id` on workspace gauges only, and should drop it if a hosted deployment exceeds a few dozen tenants. Logs and traces carry the organization id instead.

## 5. Dashboards

When Grafana exists, one dashboard per question:

| Dashboard | Question |
| --- | --- |
| API | Are requests failing or slowing? |
| Evaluation | Are scores finishing? What timed out? |
| Tenancy | Not a per-tenant wall of graphs. A single "RLS denied" counter if we emit one. |
| Workspaces | How many are not `destroyed`, and how old is the oldest `provisioning`? |
| Dependencies | Database saturation, broker memory, object-store errors |

Dashboards are JSON or code in the repository once they exist, not click-ops that nobody can rebuild.

## 6. Alerts

Design the first alerts around user harm.

| Alert | Condition | Severity |
| --- | --- | --- |
| API readiness failing | `ready` probe failing for 2 minutes | page |
| Error rate | 5xx over 5% for 5 minutes | page |
| Outbox age | oldest unpublished message older than 2 minutes | page |
| Evaluation stuck | running leases expired and not recovered | ticket |
| Workspace destroy failing | counter increasing for 15 minutes | page, Phase 2 |
| Disk / database connections | operator-standard | page |
| Certificate expiry | under 14 days | ticket |

Alerts do not include candidate content in the notification text. They include correlation ids.

## 7. Audit versus telemetry

Audit events are the compliance record in PostgreSQL. Logs are the debugging record. They are not substitutes. A deletion must be an audit event even if a log line also exists. Logs can be retained for a shorter period (proposed 30 days) than audit (proposed 12 months).

## 8. Privacy of telemetry

No product analytics beacon in the browser in Phase 1. If a later ADR adds one, it is off by default, has no candidate answers, and is listed in the privacy inventory.

The exam UI does not send stack traces that include the draft answer to a third party. Client errors reported to our API include the route and the correlation id only.
