# Design

## Context

See `proposal.md` for motivation. BrowserShield is a single Go binary with
two roles (`http` and `worker`) over PostgreSQL (system of record) and
Redis/asynq (queues, active-session state, expiring decisions, pub/sub)
(Report §4.6). The backend boilerplate already provides Echo routing
(`internal/router/router.go`), global middleware, `/healthz` and
`/readyz` (`internal/router/system.go`), an RFC 7807 error envelope
(`internal/errs/http.go`), idempotency middleware keyed by
`Idempotency-Key`, and a Clerk-backed `RequireAuth` middleware that sets
`user_id` and `user_role` in context (`internal/middleware/auth.go`).

Phase I fixed the interface surface (Report §4.3 Table 4.5, §4.2.2,
§4.2.10, §4.2.11) and left the wire details TBD (TBD-6..TBD-11). This
design fixes those wire details so the four implementation areas (client
module + compute engine; storage, queue + similarity; rules, session
monitor + AI agent; delivery, dashboard + integration; project timeline)
can build against one contract. Everything below is a new implementation
decision recorded by this change, not a Phase I report finding, except
where a report section is cited.

## Goals / Non-Goals

**Goals:**

- One canonical, versioned contract with no guessed field names, header
  names, auth scheme or WebSocket payloads.
- Preserve every Phase I invariant: client never computes, synchronous
  reply never waits on DB/rules/AI, similarity never enters risk, rules
  immutable with evidence, platform decides and application enforces, AI
  explains but never decides.
- Reuse existing backend primitives (`errs.HTTPError`, `RequireAuth`,
  `/healthz`, `/readyz`, Echo groups) rather than parallel shapes.
- Keep all numeric values (weights, thresholds, TTLs, limits, backoff)
  as configuration and out of the contract.

**Non-Goals:**

- Implementing any route, middleware, compute, worker, client module or
  dashboard UI.
- Deciding TBD-1..TBD-5 (risk weights, entropy estimator, similarity
  function, rule thresholds, numeric target) or TBD-12 (latency and
  throughput targets).
- Redesigning the boilerplate `/api/v1` example routes.

## Decisions

### 1. Canonical route prefix and surface

All BrowserShield product routes live under `/v1`, matching the Phase I
report and the existing `backend/fingerprint-collection` spec. The
boilerplate `/api/v1` example group and `/api/v1/posts` stay untouched and
are not part of the BrowserShield contract.

| Method | Path | Role | Purpose |
|---|---|---|---|
| `POST` | `/v1/fingerprints` | `http` | Client signal-package collection (Report §4.2.2) |
| `GET` | `/v1/risk/session/{session_id}` | `http` | Protected application decision API (Report §4.2.10, Table 4.5) |
| `GET` (upgrade) | `/v1/ws?session={session_id}&key={site_key}` | `http` | Client session decision push (Report §4.2.10) |
| `GET/POST/...` | `/v1/admin/*` | `http` | Analyst/admin dashboard API (Report §4.2.11) |
| `GET` (upgrade) | `/v1/admin/ws` | `http` | Dashboard live stream (Report §4.2.11) |
| `GET` | `/healthz` | `http` | Liveness probe (no dependency checks) |
| `GET` | `/readyz` | `http` | Readiness probe (PostgreSQL + Redis) |

The draft `add-ai-investigation-agent` change mounted investigations under
`/api/v1/admin/investigations`. This change reconciles it to
`/v1/admin/investigations`; no agent routes are implemented yet, so the
rename has no code impact.

Media types: JSON request and response bodies use
`application/json; charset=utf-8`; errors use
`application/problem+json`. All timestamps are RFC 3339 UTC (`Z`); all IDs
are lowercase UUID v4 strings unless stated otherwise; all digests are
lowercase 64-character hex SHA-256.

Versioning: URL major version `/v1` plus a body `schema_version` integer
(`1`) on every BrowserShield request and response body. Additive optional
fields are allowed within `v1`; removed or changed field meanings require
`/v2` and a new `schema_version`.

### 2. Shared error envelope

Errors reuse `internal/errs.HTTPError` (RFC 7807) as the single envelope on
all `/v1` routes, including WebSocket upgrade failures. Response body:

```json
{
  "type": "/problems/unauthorized",
  "title": "Unauthorized",
  "status": 401,
  "detail": "missing or invalid X-BrowserShield-Key",
  "code": "UNAUTHORIZED",
  "message": "missing or invalid X-BrowserShield-Key"
}
```

Optional fields already on `HTTPError` remain supported: `instance`,
`override`, `errors` (`[{field, error}]`), `action`. Application codes
used by this contract: `UNAUTHORIZED` (401), `FORBIDDEN` (403),
`VALIDATION_ERROR` (400), `PAYLOAD_TOO_LARGE` (413),
`UNSUPPORTED_MEDIA_TYPE` (415), `MALFORMED_PACKAGE` (400),
`RATE_LIMITED` (429), `NOT_FOUND` (404), `SESSION_DECISION_NOT_FOUND`
(404), `CONFLICT` (409), `UNPROCESSABLE_ENTITY` (422),
`INTERNAL_SERVER_ERROR` (500), `SERVICE_UNAVAILABLE` (503).

The existing Clerk auth middleware returns a 401 JSON body that is not an
`HTTPError`; an implementation task aligns it to this envelope. Rate
limits return 429 with `Retry-After` seconds when known.

### 3. Authentication and authorization (closes TBD-7 and TBD-10)

Three distinct credentials, because the callers have different trust
levels:

- **Site key** (`X-BrowserShield-Key: <site_key>`): identifies a protected
  application. Not a secret — it ships in the browser module — so it is
  paired with origin allowlisting, per-key rate limiting and package size
  limits. A collection key identifies the protected application for session
  scoping. Missing, unknown or disabled key → 401 before compute.
- **Server key** (`Authorization: Bearer <server_key>`): secret
  server-to-server credential for `GET /v1/risk/session/{id}`, bound to one
  protected application. A server key can read only sessions belonging to
  its own site key; an unknown or foreign session returns 404. Missing or
  invalid key → 401 before lookup.
- **Dashboard session** (Clerk): `/v1/admin/*` and `/v1/admin/ws` require
  an authenticated Clerk session through the existing `RequireAuth`
  middleware, plus a BrowserShield role in context `user_role` with value
  `analyst` or `admin`. The Clerk organization role mapping must yield one
  of those two values via the fixed mapping `org:analyst` → `analyst`
  and `org:admin` → `admin` (Decision 12); unmapped or missing role →
  403. `RequireRole(roles...)` middleware enforces route access; request
  bodies never carry the actor, which comes from auth context `user_id`.
  - Admin REST accepts `Authorization: Bearer <clerk-session-token>`.
  - `/v1/admin/ws` upgrade accepts the Clerk session cookie (`__session`)
    or `Authorization: Bearer <clerk-session-token>`; rejected with
    401/403 before upgrade.

Route-level role matrix is specified in the `backend/admin-api`
capability and `docs/shared/api-contracts.md`.

Alternative considered: one `Authorization: Bearer` scheme for every
caller. Rejected because the browser module cannot keep a secret and
native browser WebSockets cannot set custom headers; a non-secret site
key plus origin/rate-limit controls is honest about the trust level, while
server keys stay secret. Site key and server key storage and
ownership are defined in Decision 9.

### 4. Collection request and reply schema (closes TBD-6 and TBD-11)

`POST /v1/fingerprints` accepts JSON (not the binary format used by an
unrelated engine repository; the Phase I report defines the signal
package as collected signals plus a package identifier, Report §4.3).
`Content-Type: application/json` is required; any other type → 415 before
compute. Body limit is 1 MiB; larger → 413 before compute.

Request body (`schema_version: 1`) fields:

- `schema_version` (int, required, `1`)
- `package_id` (UUID v4 string, required) — generated once per package by
  the client and reused on retry; it is the primary key of the persisted
  collection event, making duplicate delivery idempotent (Report §4.3).
- `session_id` (UUID v4 string, required)
- `collected_at` (RFC 3339 UTC string, required)
- `client.module_version` (string, required)
- `signals` (object, required): optional groups `browser`, `os`,
  `screen`, `hardware`, `canvas`, `webgl`, `audio`, `network` with fields
  listed in `docs/shared/api-contracts.md`. Signals are raw collected
  values; the client sends no hashes, digests, entropy, similarity or
  risk. Missing groups or fields are not a 400 — the server records them
  as missing-feature indicators and still computes digests, entropy and
  risk (Report §4.2.3). Out-of-range values are recorded as out-of-bounds
  indicators, not rejected. Only malformed JSON, wrong known-field JSON
  types, missing required top-level fields or unsupported
  `schema_version` return 400 `VALIDATION_ERROR`/`MALFORMED_PACKAGE`, all
  before compute. Unknown extra fields are ignored for forward
  compatibility.

Response body (`schema_version: 1`, HTTP 200) fields:

- `schema_version`, `package_id`, `session_id`
- `digests`: `{canonical, core}`
- `entropy`: `{aggregate, features}` where `features` maps flattened
  feature IDs (e.g. `browser.user_agent`, `screen.width`) to numbers
- `risk`: `{score, engine_version, indicators: {missing_fraction,
  out_of_bounds_fraction, coverage_shortfall, entropy_deficit}}`
- `decision`: `null` or the last-known active decision object
  (`decision_id`, `outcome` in `allow|challenge|block`, `rule_id`,
  `rule_version`, `reason`, `reason_code`, `created_at`, `expires_at`)
  read from Redis; only active decisions (Decision 11) are surfaced
- `received_at`

The reply never waits for persistence, similarity, rules or AI
(Report §4.2.2, FR1–FR4, NFR1). `persist`, `similarity` and `rules`
work is enqueued after the reply payload is computed (or before
returning, non-blocking). A missing/expired decision yields `decision:
null`.

Decision response headers (closes TBD-8), present on `POST /v1/fingerprints`
only when an active last-known decision exists:

- `X-BrowserShield-Decision: allow|challenge|block`
- `X-BrowserShield-Decision-Id: <uuid>`
- `X-BrowserShield-Rule-Id: <rule_id>` (when the decision cites a rule)
- `X-BrowserShield-Rule-Version: <version>`
- `X-BrowserShield-Decision-Expires-At: <RFC 3339 UTC>`
- `X-BrowserShield-Decision-Reason: <single-line text>` (ASCII; non-ASCII
  percent-encoded; no CR/LF)

When no active decision exists, none of these headers is sent and
`decision` is `null`. Response headers are a convenience copy of the
body decision; the body is authoritative.

### 5. Decision API and session WebSocket (closes TBD-8 and TBD-9)

`GET /v1/risk/session/{session_id}` returns `200` with
`{schema_version, session_id, decision}` where `decision` has the full
decision record fields from Report Table 4.7/§4.2.10: `decision_id`,
`session_id`, `outcome` (`allow|challenge|block`), `rule_id`,
`rule_version`, `reason`, `evidence` (JSON object snapshot), `package_ids`
(array of UUID strings), `engine_version`, `dry_run` (bool), `created_at`,
`expires_at`. No active decision → `404` `SESSION_DECISION_NOT_FOUND`;
unknown/foreign session → `404` `NOT_FOUND`. The endpoint reads Redis and
falls back to PostgreSQL if the Redis entry is missing (decisions are
rebuildable from PostgreSQL, Report §4.2.9).

`WS /v1/ws` query parameters: `session={session_id}` and
`key={site_key}` (required; native browser WebSockets cannot set
headers). The server validates the site key and origin before upgrade and
subscribes to the session channel. Server-to-client text frames are JSON;
the push event when a Block decision is recorded is:

```json
{
  "type": "session.blocked",
  "schema_version": 1,
  "session_id": "uuid",
  "decision_id": "uuid",
  "reason": "impossible_travel",
  "rule_id": "impossible_travel",
  "rule_version": 3,
  "expires_at": "2026-12-27T12:00:00Z",
  "occurred_at": "2026-12-27T11:00:00Z"
}
```

In the push, `reason` is a short machine-safe string equal to the
Decision `reason_code`; the full human readable text stays in the Decision
`reason` field (Decision 11). `expires_at` may be `null` when the decision
does not expire. The server does not accept client messages except
optional `{"type":"ping"}` answered with `{"type":"pong"}`. Push is
convenience only; enforcement stays in the protected application
(Report §4.2.10, FR6).

The site key is also checked against session ownership: the session must
belong to the application identified by the key (Decision 9), otherwise
the upgrade is rejected with 404 before opening the socket.

### 6. Admin API and dashboard WebSocket (closes TBD-10)

All admin routes live under `/v1/admin`, require Clerk authentication and
`analyst` or `admin` role, and return the shared error envelope. List
endpoints use `limit` (default and maximum are configuration, not Phase I
facts) and opaque `cursor` pagination, returning `{schema_version, items,
next_cursor}` where `next_cursor` is `null` on the last page.

Route matrix and minimum role:

| Method | Path | Minimum role |
|---|---|---|
| `GET` | `/v1/admin/sessions` | `analyst` |
| `GET` | `/v1/admin/sessions/{session_id}` | `analyst` |
| `GET` | `/v1/admin/decisions` | `analyst` |
| `GET` | `/v1/admin/decisions/{decision_id}` | `analyst` |
| `POST` | `/v1/admin/decisions/{decision_id}/override` | `analyst` |
| `POST` | `/v1/admin/decisions/{decision_id}/expire` | `analyst` |
| `GET` | `/v1/admin/alerts` | `analyst` |
| `GET` | `/v1/admin/alerts/{alert_id}` | `analyst` |
| `PATCH` | `/v1/admin/alerts/{alert_id}` | `analyst` |
| `POST` | `/v1/admin/investigations` | `analyst` |
| `GET` | `/v1/admin/investigations` | `analyst` |
| `GET` | `/v1/admin/investigations/{id}` | `analyst` |
| `POST` | `/v1/admin/investigations/query` | `analyst` |
| `GET` | `/v1/admin/rules` | `analyst` |
| `POST` | `/v1/admin/rules` | `admin` |
| `POST` | `/v1/admin/rules/{rule_id}/dry-run` | `admin` |
| `GET` | `/v1/admin/config` | `admin` |
| `PUT` | `/v1/admin/config/thresholds` | `admin` |
| `GET` | `/v1/admin/health` | `analyst` |
| `GET` | `/v1/admin/tasks` | `admin` |
| `POST` | `/v1/admin/tasks/{task_id}/requeue` | `admin` |
| `GET` | `/v1/admin/audit-log` | `admin` |

Overrides and expiries require `reason` in the body, record the actor
from auth context, write an `audit_log` entry, store a new decision record
(never edit a rule version in place), and publish the update to Redis so
the next collection reply header, decision API, session WebSocket and
dashboard WebSocket reflect it. Override body: `{outcome, reason,
reason_code?, expires_at?}` (default `reason_code` is `analyst_override`);
expire body: `{reason}`. These routes require `Idempotency-Key`
(Decision 12). Rules are append-only versions:
`POST /v1/admin/rules` creates a new version (or returns 409 on duplicate
`(rule_id, version)`); there is no update-in-place or delete route.
Investigation routes and shapes are owned by `add-ai-investigation-agent`
and only move to the `/v1` prefix here.

Resource JSON shapes are documented in `docs/shared/api-contracts.md`
using the fields from Report Table 4.7/4.9 (Session, Decision, Alert,
Rule, RuleEvaluation, Investigation, AuditLogEntry, ThresholdsConfig).

`WS /v1/admin/ws` authenticates the dashboard session during upgrade and
streams JSON text frames:

```json
{
  "type": "decision.updated",
  "schema_version": 1,
  "occurred_at": "2026-12-27T11:00:00Z",
  "data": { }
}
```

Event `type` values: `session.updated`, `decision.created`,
`decision.updated`, `alert.created`, `alert.updated`,
`investigation.updated`, `rule.created`, `health.changed`, plus
`ping`/`pong`. `data` carries the same JSON shape as the matching REST
resource. Clients may send `{"type":"subscribe","topics":[...]}` with
topics `sessions`, `decisions`, `alerts`, `investigations`, `rules`,
`health`; without a subscribe frame the socket receives all topics
allowed by the caller's role.

### 7. Health endpoints

`GET /healthz` (liveness, no auth, no dependency checks) returns `200`
`{"status":"ok"}` whenever the process is running.

`GET /readyz` (readiness, no auth) returns `200`
`{"status":"ready","checks":{"postgres":"ok","redis":"ok"}}` when both
dependencies answer, or `503`
`{"status":"not_ready","checks":{"postgres":"ok|down","redis":"ok|down"}}`
otherwise. Existing handlers in `internal/router/system.go` are aligned
to this body by an implementation task; `/status` remains the detailed
boilerplate health endpoint and is not part of the product contract.

### 8. Shared async task contract (http to worker roles)

Single binary with two roles share Redis/asynq queues (Report §4.2.7,
Table 4.4). Task type names and idempotency keys are part of the shared
contract so producers and workers agree:

| Task type | Queue | Task ID / idempotency key | Payload fields |
|---|---|---|---|
| `collection:persist` | `default` | `collection:<package_id>` | `package_id` |
| `similarity:match` | `default` | `similarity:<session_id>:<canonical_digest>` | `session_id`, `package_id`, `canonical_digest` |
| `rules:evaluate` | `critical` | `rules:<session_id>:<rule_version>:<package_id>` | `session_id`, `package_id`, `rule_version` |
| `decision:expire` | `critical` | `decision:expire:<decision_id>` | `decision_id` |
| `investigation:run` | `low` | `investigation:<investigation_id>` | `investigation_id` |
| `notify:email` | `low` | `notify:<message_key>` | `message_key` |

Fast server consumes `critical` and `default`; slow server consumes
`low` (Report §4.2.7). Payloads are JSON objects; retries, backoff and
archive settings stay configuration (TBD-12 untouched).

### 9. Protected application registry and session ownership

Protected applications are configured at boot from the existing koanf
config loader under `BOILERPLATE_BROWSERSHIELD__APPS` as a JSON list of
objects with fields `app_id` (UUID v4), `name`, `site_key` (unique),
`server_key` (secret, compared in constant time), `allowed_origins`
(array of origin strings) and `status` (`active|disabled`). The config is
validated at startup: duplicate `app_id` or `site_key`, empty key, or no
allowed origin fails boot clearly. `server_key` is never logged or
returned by any API.

Every accepted collection event stores the `app_id` derived from its
`X-BrowserShield-Key`, and the session record stores the same `app_id`
(first writer wins; a later package for the same session from another
app is rejected 404/403 before compute). The decision API and
`WS /v1/ws` reject a session whose `app_id` differs from the credential's
`app_id` with 404 before lookup or upgrade. Frontend host applications
receive `site_key` at init from their own config; the client module
never stores a server key.

Alternative considered: a PostgreSQL `protected_apps` table with an
admin API for key rotation. That allows rotation without restart but adds
a table, migration and admin surface beyond the Phase I report tables.
Chosen: boot config for Phase I; it reuses the existing koanf loader and
keeps the contract small. Rotation means editing config and restarting.
The runner up remains an easy later change.

### 10. Shared Redis keys and pub/sub channels

Because the http role and the worker role are separate processes sharing
one Redis (Report §4.6, §4.2.9), keys and channels are part of the shared
contract:

- `bs:decision:{session_id}`: JSON active Decision record with TTL equal
to `expires_at - now` (or no TTL when `expires_at` is null). Written by
decision producers and overrides; read by collection reply, decision API
and WebSockets; rebuildable from PostgreSQL.
- `bs:pub:session:{session_id}`: pub/sub channel for session WebSocket
frames (`session.blocked`).
- `bs:pub:admin:events`: pub/sub channel for admin WebSocket event
envelopes (`{type, schema_version, occurred_at, data}`).
- `bs:session:{session_id}:app`: string `app_id` used for ownership checks
when the database is unavailable; authoritative value is PostgreSQL.

Only active decisions (Decision 11) are written to `bs:decision:*` and
published. Expired entries are absent and treated as no decision.

### 11. Active decision rules, dry run and reason fields

A Decision is **active** only when `dry_run = false` and `expires_at` is
null or strictly after the current time. Inactive, expired or dry run
decisions are never returned in collection reply `decision` or headers,
never returned by `GET /v1/risk/session/{id}` (which returns 404
`SESSION_DECISION_NOT_FOUND`), and never pushed on `WS /v1/ws`. Dry run
evaluations are recorded as rule evaluation records only; they do not
create, change or publish a decision.

Every Decision record and collection reply decision object carries
`reason_code` (short machine safe string, e.g. `impossible_travel`,
`analyst_override`, `expired`) and `reason` (human readable text). The
`session.blocked` push carries `reason` equal to `reason_code` to keep the
original payload shape, and the decision ID lets a client fetch the full
record. This removes the earlier ambiguity where `reason` meant two
different things.

### 12. Admin role mapping and mutating route idempotency

The Clerk organization roles are mapped deterministically by the auth
middleware or a tiny wrapper: `org:admin` → `admin`, `org:analyst` →
`analyst`; `admin` includes all `analyst` permissions. Any other
organization role, missing role or missing organization gives 403 after
authentication. The mapping is code, not deployment configuration, so all
four members see the same rule.

Mutating admin routes (`POST /v1/admin/decisions/{id}/override`,
`POST /v1/admin/decisions/{id}/expire`, `POST /v1/admin/rules`,
`PUT /v1/admin/config/thresholds`, `POST /v1/admin/tasks/{id}/requeue`,
`POST /v1/admin/investigations`) require the `Idempotency-Key` header and
reuse the existing idempotency middleware (`internal/middleware/idempotency.go`)
with its existing TTL and Redis key prefix `idemp:`. A repeated key
returns the original response and does not create a second decision,
audit entry or task. Other admin reads ignore the header.

### 13. Value sourcing

| Contract value | Source |
|---|---|
| `site_key`, `server_key`, `allowed_origins`, `app_id` | `BOILERPLATE_BROWSERSHIELD__APPS` boot config (Decision 9) |
| `session_id` | Protected application, passed to the client module |
| `package_id`, `collected_at`, `client.module_version`, `signals` | Client module at collection time |
| `digests`, `entropy`, `risk`, `engine_version` | Server compute engine (Report §4.2.3) |
| Decision fields (`decision_id`, `outcome`, `rule_id`, `rule_version`, `reason`, `reason_code`, `evidence`, `package_ids`, `expires_at`) | Rule evaluation or analyst override persisted to PostgreSQL and cached in Redis |
| `user_id` (actor), `user_role` | Clerk auth middleware context (`user_id`, `user_role` mapped as in Decision 12) |
| `app_id` on a session | Site key from the first accepted collection package (Decision 9) |
| `schema_version`, contract field names | This change and `docs/shared/api-contracts.md` |
| Numeric weights, thresholds, TTLs, limits, backoff | Runtime configuration, TBD-1..TBD-5 and TBD-12, never in this contract |

### 14. Options considered (summary)

- Route prefix: `/v1` (chosen, matches Report Table 4.5 and existing spec)
  vs `/api/v1` (consistent with boilerplate example routes but contradicts
  the report and spec).
- Auth: three credential schemes (chosen, matches browser vs server vs
  dashboard trust levels) vs single bearer token (rejected, cannot keep a
  secret in the browser).
- App registry: boot config (chosen, small and reuses koanf) vs PostgreSQL
  table (runner up, rotation without restart).
- Reason field: split `reason_code` and `reason` (chosen, removes
  ambiguity) vs single dual purpose `reason` (rejected, ambiguous in push
  vs record).
- Mutating admin idempotency: require `Idempotency-Key` reusing existing
  middleware (chosen) vs no idempotency (rejected, retries duplicate
  decisions and audit rows).

### 15. TBD closure ledger

| TBD | Decision in this change |
|---|---|
| TBD-6 | Request/response field names for `POST /v1/fingerprints` frozen in Decision 4 and the spec deltas |
| TBD-7 | Site key (`X-BrowserShield-Key`), server key (`Authorization: Bearer`), Clerk session for dashboard — Decision 3 |
| TBD-8 | `X-BrowserShield-Decision*` headers and body/JSON decision shape — Decision 4 and 5 |
| TBD-9 | `session.blocked` JSON payload and `WS /v1/ws` query auth — Decision 5 |
| TBD-10 | Clerk session + `user_role` in `{analyst, admin}` with route role matrix; WS cookie/bearer auth — Decision 3 and 6 |
| TBD-11 | Stable signal package and decision JSON schema with `schema_version: 1` — Decision 4 and 5 |

TBD-1..TBD-5 and TBD-12 remain open.

## Risks / Trade-offs

- **Public site key is not a secret** → it is only an application
  identifier; real protection is origin allowlisting, per-key rate limits,
  package size/shape checks and rate-limited 401/429, and no secret ever
  ships to the browser.
- **Browser WebSockets cannot set headers** → session WS uses query
  `key`; admin WS accepts Clerk cookie or bearer token, with both checked
  before upgrade.
- **Single status code for wrong/foreign server key scope** → decision API
  returns 404 for foreign sessions to avoid leaking session existence.
- **Field list for raw signals is new and may be extended** → unknown
  fields are ignored and additive optional fields stay compatible in
  `schema_version: 1`; removed or changed meaning requires a version bump.
- **Stale `/api/v1` references in the draft investigation change** →
  reconciled in this change; no code exists yet to migrate.
- **Contract doc duplicated in two repos** → content is identical and
  validated in both OpenSpec stores; change both copies together.

## Migration Plan

No runtime migration. This change adds OpenSpec deltas and
`docs/shared/api-contracts.md` in both repositories and edits the draft
`add-ai-investigation-agent` references from `/api/v1/admin/...` to
`/v1/admin/...`. Implementation tasks in `tasks.md` apply the contract to
router, middleware, handlers, models, client module and dashboard later.
Rollback is deleting the change directory and contract doc and reverting
the reconciliation edits.

## Open Questions

- Exact numeric values for rate limits, pagination maximum, decision TTL
  default, clock-skew tolerance, rule thresholds and task retry/backoff
  are configuration chosen during implementation and are deliberately not
  in this contract.
- Clerk organization role names mapped to BrowserShield `analyst`/`admin`
  are configured in the auth provider; the mapping table itself is
  deployment configuration, while the contract accepts only the two
  values in `user_role`.

## Sources and links

Knowledge base and Phase I report (existing findings):

- Collection endpoint flow: Report §4.2.2; `04-what-system-modules.md`.
- Decision record and four delivery paths: Report §4.2.10; `04-what-system-modules.md`.
- Dashboard role-based access: Report §4.2.11; `04-what-system-modules.md`.
- Interface surface and TBDs: Report §4.3 Table 4.5; `05-what-interfaces-and-data.md`.
- Data structures and tables: Report Tables 4.7 and 4.9; `05-what-interfaces-and-data.md`.
- Async tasks, queues and failures: Report §4.2.7 Table 4.4, Table 4.10; `07-when-flow-timing-and-failures.md`.
- Single binary with two roles: Report §4.6; `06-where-architecture-and-deployment.md`.
- Open decisions register: `10-open-decisions-tbd.md` (TBD-6..TBD-11 closed here; TBD-1..5 and 12 remain open).
- Existing backend code: `internal/router/router.go`, `internal/router/system.go`, `internal/errs/http.go`, `internal/middleware/auth.go`, `internal/middleware/idempotency.go`.

New decisions (not in the Phase I report):

- This change's `docs/shared/api-contracts.md` and the spec deltas under `openspec/changes/add-api-contracts/specs/`.
- `add-ai-investigation-agent` investigation routes moved to `/v1/admin/investigations`.
