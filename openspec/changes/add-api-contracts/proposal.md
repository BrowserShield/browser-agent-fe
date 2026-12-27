# Proposal

## Why

The Phase I report fixes the BrowserShield architecture and the interface
surface (`POST /v1/fingerprints`, `GET /v1/risk/session/{id}`,
`WS /v1/ws?session={id}`, `/v1/admin/...`, `WS /v1/admin/ws`, `/healthz`,
`/readyz`; Report §4.3 Table 4.5), but deliberately leaves the wire
contracts open: request and response field names (TBD-6), the
authentication scheme (TBD-7), decision response header names (TBD-8), the
`session.blocked` payload format (TBD-9), the dashboard auth and role
model (TBD-10), and the stable JSON schema for the signal package and
decision (TBD-11). Without one frozen contract all four members would
invent different shapes, and the frontend client module, compute engine,
storage/queue workers, rules/AI agent and dashboard cannot be built in
parallel.

The backend boilerplate currently registers only its example CRUD routes
under `/api/v1` with a Clerk-only auth middleware, and the draft
`add-ai-investigation-agent` change uses `/api/v1/admin/investigations`.
The report and the existing fingerprint-collection spec use `/v1`. This
change freezes the canonical `/v1` contract and reconciles those
references.

Success looks like the issue #2 acceptance criterion: the contract
document is merged in the specs repositories and all four members can
build against it without guessing shapes, credentials or error formats.

## What Changes

- Record concrete decisions closing Phase I TBD-6, TBD-7, TBD-8, TBD-9,
  TBD-10 and TBD-11 for the BrowserShield API surface:
  - canonical `/v1` prefix for product routes, leaving the boilerplate
    CRUD example on `/api/v1` untouched;
  - authentication and authorization per route (site key for browser
    collection and session WebSocket, server key for the decision API,
    Clerk session plus `analyst` / `admin` roles for the admin REST and
    WebSocket surface), plus the boot time protected application registry
    and session to application ownership rule;
  - shared Redis keys and pub/sub channels for active decisions and
    WebSocket fan out;
  - active decision rules (non dry run, unexpired) and separate
    `reason_code` (machine safe) and `reason` (human readable) fields;
  - required `Idempotency-Key` handling on mutating admin routes;
  - `POST /v1/fingerprints` request and response JSON schemas, signal
    group fields, and `X-BrowserShield-*` decision response headers;
  - `GET /v1/risk/session/{session_id}` decision record schema;
  - `WS /v1/ws?session={id}&key={site_key}` `session.blocked` payload;
  - the `/v1/admin/*` route matrix and `WS /v1/admin/ws` event envelope;
  - `/healthz` and `/readyz` response bodies;
  - the shared RFC 7807 error envelope reused from `internal/errs`;
  - the asynq task type names, queues and idempotency keys shared by the
    http and worker roles (Report Table 4.4).
- Add the `backend/api-contracts`, `backend/decision-delivery`,
  `backend/admin-api` capabilities and extend `backend/fingerprint-collection`,
  `frontend/client-signal-collection` and the dashboard capability with
  the frozen wire shapes.
- Add the human-readable contract document at
  `docs/shared/api-contracts.md` in both `browser-agent-backend` and
  `browser-agent-fe`, mirrored by the same OpenSpec change in both
  repositories.
- Reconcile the draft `add-ai-investigation-agent` change to the canonical
  `/v1/admin/investigations` prefix and remove its stale
  `browser-agent-specs` store reference.

This change is specification and contract documentation only. No handler,
client or worker code is implemented here; the tasks list the
implementation work that follows once this change is approved.

## Capabilities

### New Capabilities

- `backend/api-contracts`: canonical route prefix, media types, versioning,
  shared error envelope, authentication schemes and rate-limit signaling.
- `backend/decision-delivery`: decision API (`GET /v1/risk/session/{id}`),
  session WebSocket and `session.blocked` payload, decision response
  headers.
- `backend/admin-api`: admin REST route matrix, role rules for `analyst`
  and `admin`, and the admin WebSocket event envelope.
- `frontend/dashboard-api`: dashboard consumption of the admin REST and
  WebSocket contracts.

### Modified Capabilities

- `backend/fingerprint-collection`: frozen signal package request schema,
  collection reply schema and decision response headers.
- `frontend/client-signal-collection`: frozen package JSON fields,
  authentication headers and `session.blocked` payload.

## Out of Scope

- Implementing handlers, middleware, routes, compute engine, workers,
  persistence, client module or dashboard UI.
- Numeric risk weights, entropy estimator, similarity function, rule
  thresholds, TTLs, rate limits, retry/backoff values and latency targets
  (TBD-1..TBD-5, TBD-12; configuration values chosen during
  implementation, never fixed by this contract).
- Changing the boilerplate example CRUD routes under `/api/v1/posts` and
  `/api/v1` example middleware behaviour.
- Enforcement inside BrowserShield or inside the protected application.
- Closing any TBD other than TBD-6, TBD-7, TBD-8, TBD-9, TBD-10 and
  TBD-11.

## Impact

- `browser-agent-backend`: `openspec/changes/add-api-contracts/`,
  `docs/shared/api-contracts.md`, and reconciliation edits in
  `openspec/changes/add-ai-investigation-agent/`.
  Implementation tasks later touch `internal/router`, `internal/middleware`,
  `internal/errs`, `internal/handler`, `internal/model`, `internal/lib/job`
  and `internal/config`.
- `browser-agent-fe`: mirrored `openspec/changes/add-api-contracts/`,
  `docs/shared/api-contracts.md` and the same reconciliation edits in its
  copy of `add-ai-investigation-agent`.
- `agent_knowledge_base`: TBD register update for TBD-6..TBD-11 when the
  change is archived (not part of this draft).
- No new dependencies and no production code change.
