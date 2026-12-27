# BrowserShield API Contracts (v1)

Status: **frozen contract** for Phase I follow-up implementation. Decided by
OpenSpec change `openspec/changes/add-api-contracts/` in
`browser-agent-backend` and `browser-agent-fe`. Source design: *Project
Report Final.pdf* §4.2.2, §4.2.10, §4.2.11, §4.3 Table 4.5, §4.2.7 Table
4.4, §4.6; knowledge base docs `04`–`07`, `10`. This document closes Phase
I wire TBDs TBD-6, TBD-7, TBD-8, TBD-9, TBD-10 and TBD-11. TBD-1..TBD-5
and TBD-12 remain open.

## 1. Conventions

- **Prefix:** all BrowserShield product routes are under `/v1`. Boilerplate
  `/api/v1/posts` example routes are not part of this contract.
- **Media types:** JSON bodies use `application/json; charset=utf-8`;
  errors use `application/problem+json`.
- **Time:** RFC 3339 UTC ending in `Z`.
- **IDs:** lowercase UUID v4 strings unless stated otherwise.
- **Digests:** lowercase 64-character hex SHA-256.
- **Versioning:** URL `/v1` plus body `schema_version: 1` on every
  BrowserShield request and response body. Additive optional fields are
  compatible within `v1`; removed or changed field meaning requires a new
  major version and `schema_version`.
- **Numbers:** numeric limits (rate limits, TTLs, thresholds, risk weights,
  page-size maximum, clock skew) are configuration, not fixed by this
  contract.

### 1.1 Error envelope

All `/v1` errors (including WebSocket upgrade failures) use the existing
`internal/errs.HTTPError` RFC 7807 shape:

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

Optional fields: `instance`, `override`, `errors` (`[{field, error}]`),
`action` (`{type, message, value}`). Codes used by this contract:
`UNAUTHORIZED` (401), `FORBIDDEN` (403), `VALIDATION_ERROR` (400),
`MALFORMED_PACKAGE` (400), `PAYLOAD_TOO_LARGE` (413),
`UNSUPPORTED_MEDIA_TYPE` (415), `RATE_LIMITED` (429, with `Retry-After`
when known), `NOT_FOUND` (404), `SESSION_DECISION_NOT_FOUND` (404),
`CONFLICT` (409), `UNPROCESSABLE_ENTITY` (422),
`INTERNAL_SERVER_ERROR` (500), `SERVICE_UNAVAILABLE` (503).

### 1.2 Authentication matrix

| Surface | Credential | Header / carrier | Notes |
|---|---|---|---|
| `POST /v1/fingerprints` | Site key | `X-BrowserShield-Key: <site_key>` | Non-secret application identifier; ships in browser; origin allowlist + per-key rate limit + 1 MiB cap |
| `WS /v1/ws` | Site key | Query `?session={session_id}&key={site_key}` | Browser WebSocket cannot set headers; origin checked before upgrade |
| `GET /v1/risk/session/{id}` | Server key | `Authorization: Bearer <server_key>` | Secret server-to-server key scoped to one protected application |
| `/v1/admin/*` | Clerk session + role | `Authorization: Bearer <clerk-session-token>` | Role `analyst` or `admin` from context `user_role`; actor from `user_id`, never body |
| `WS /v1/admin/ws` | Clerk session + role | `__session` cookie or `Authorization: Bearer <clerk-session-token>` | Checked before upgrade |
| `/healthz`, `/readyz` | none | — | Liveness/readiness only |

Missing/unknown/disabled credential → 401. Authenticated dashboard user
without an allowed role → 403. Credential checks happen before compute,
lookup or upgrade.

Clerk organization roles map deterministically: `org:admin` → `admin`,
`org:analyst` → `analyst`; `admin` includes all `analyst` permissions. Any
other role or missing organization gives 403. Site keys and server keys
are validated against the boot config registry and a session belongs to
the application of the site key that first created it; a foreign
application gets 404 on the decision API and session WebSocket.

### 1.3 Protected application registry

Protected applications are configured at boot through the existing koanf
loader under `BOILERPLATE_BROWSERSHIELD__APPS`, a JSON list of objects:

```json
[
  {
    "app_id": "uuid v4",
    "name": "Demo shop",
    "site_key": "public site key",
    "server_key": "secret server key",
    "allowed_origins": ["https://shop.example.com"],
    "status": "active"
  }
]
```

Duplicate `app_id` or `site_key`, empty keys or an empty allowed origin
list fail startup clearly. `server_key` is never logged or returned by
any API. Every accepted collection package stores the `app_id` derived
from its `X-BrowserShield-Key`; sessions store the same `app_id` (first
accepted package wins, a package for the same session from another app is
rejected 404/403 before compute). Rotation requires editing config and
restarting the backend in Phase I.

## 2. `POST /v1/fingerprints` (collection)

Report §4.2.2, §4.3; closes TBD-6, TBD-8 (reply headers), TBD-11.

### 2.1 Request

Headers:

| Header | Required | Value |
|---|---|---|
| `Content-Type` | yes | `application/json; charset=utf-8` |
| `X-BrowserShield-Key` | yes | protected application site key |
| `X-Request-ID` | no | client correlation ID (server echoes/generates) |

Validation order before compute: `401` missing/invalid site key →
`415` wrong content type → `413` body > 1 MiB → `400`
`VALIDATION_ERROR`/`MALFORMED_PACKAGE` invalid JSON, wrong known-field
type, missing required top-level field, unsupported `schema_version`.
Rate limit → `429` before compute.

Body schema `schema_version: 1`:

| Field | Type | Required | Notes |
|---|---|---|---|
| `schema_version` | int | yes | `1` |
| `package_id` | UUID v4 string | yes | Generated once per package, reused on retry; primary key of persisted collection event |
| `session_id` | UUID v4 string | yes | Host application session identifier |
| `collected_at` | RFC 3339 UTC string | yes | Client collection time |
| `client.module_version` | string | yes | Non-empty |
| `signals` | object | yes | Raw collected values; groups optional |

Signal groups (all optional; missing groups/fields are recorded as
missing-feature indicators, not rejected; out-of-range values recorded as
out-of-bounds indicators, not rejected; unknown extra fields ignored):

| Group | Fields (raw values; client computes nothing) |
|---|---|
| `browser` | `user_agent` string, `name` string, `version` string, `language` string, `languages` string[], `timezone` string, `cookies_enabled` bool, `do_not_track` string \| null, `touch_points` int, `plugins` string[] |
| `os` | `name` string, `version` string, `platform` string, `architecture` string |
| `screen` | `width` int, `height` int, `avail_width` int, `avail_height` int, `color_depth` int, `pixel_ratio` number, `orientation` string |
| `hardware` | `hardware_concurrency` int, `device_memory_gb` number, `max_touch_points` int |
| `canvas` | `data_url` string (raw rendering output) |
| `webgl` | `vendor` string, `renderer` string, `version` string, `shading_language_version` string, `parameters` object (string/number/bool values), `extensions` string[] |
| `audio` | `sum` string (raw rendered-buffer value), `sample_rate` int |
| `network` | `effective_type` string, `downlink_mbps` number, `rtt_ms` number, `save_data` bool |

Example:

```json
{
  "schema_version": 1,
  "package_id": "6f1c8d2e-5a41-4c5e-9f5a-7b2f4b4f1a01",
  "session_id": "a6d9e0c1-2f3b-4c7d-8e9f-0a1b2c3d4e5f",
  "collected_at": "2026-12-27T10:00:00Z",
  "client": {"module_version": "1.0.0"},
  "signals": {
    "browser": {"user_agent": "Mozilla/5.0 ...", "name": "chrome", "version": "131.0.0.0", "language": "en-US", "languages": ["en-US"], "timezone": "Asia/Kolkata", "cookies_enabled": true, "do_not_track": null, "touch_points": 0, "plugins": []},
    "os": {"name": "macOS", "version": "15.1", "platform": "MacIntel", "architecture": "arm64"},
    "screen": {"width": 1728, "height": 1117, "avail_width": 1728, "avail_height": 1057, "color_depth": 30, "pixel_ratio": 2, "orientation": "landscape"},
    "hardware": {"hardware_concurrency": 10, "device_memory_gb": 16, "max_touch_points": 0},
    "canvas": {"data_url": "data:image/png;base64,..."},
    "webgl": {"vendor": "Google Inc.", "renderer": "ANGLE ...", "version": "WebGL 2.0", "shading_language_version": "WebGL GLSL ES 3.00", "parameters": {"max_texture_size": 16384}, "extensions": ["EXT_color_buffer_float"]},
    "audio": {"sum": "-0.1234", "sample_rate": 44100},
    "network": {"effective_type": "4g", "downlink_mbps": 10, "rtt_ms": 50, "save_data": false}
  }
}
```

### 2.2 Response `200`

Body:

| Field | Type | Notes |
|---|---|---|
| `schema_version` | int | `1` |
| `package_id`, `session_id` | UUID v4 strings | Echoed from request |
| `digests` | `{canonical, core}` | Lowercase 64-hex SHA-256 |
| `entropy` | `{aggregate, features}` | `features` maps flattened feature IDs (`browser.user_agent`, `screen.width`, ...) to numbers |
| `risk` | `{score, engine_version, indicators}` | `indicators`: `{missing_fraction, out_of_bounds_fraction, coverage_shortfall, entropy_deficit}`; similarity never included |
| `decision` | object \| null | Last-known active decision from Redis; `null` when absent, expired, or only a dry run exists |
| `received_at` | RFC 3339 UTC string | Server receipt time |

`decision` object when non-null: `{decision_id, outcome, rule_id,
rule_version, reason, reason_code, created_at, expires_at}` with
`outcome` in `allow|challenge|block`. `reason_code` is a short machine
safe string (e.g. `impossible_travel`, `analyst_override`), `reason` is
human readable text. Full record is available from the decision API.

A decision is **active** only when `dry_run = false` and `expires_at` is
null or strictly after the current time. Inactive, expired or dry run
decisions are never surfaced in the reply or headers, the decision API
or the session WebSocket.

```json
{
  "schema_version": 1,
  "package_id": "6f1c8d2e-5a41-4c5e-9f5a-7b2f4b4f1a01",
  "session_id": "a6d9e0c1-2f3b-4c7d-8e9f-0a1b2c3d4e5f",
  "digests": {"canonical": "…64 hex…", "core": "…64 hex…"},
  "entropy": {"aggregate": 0.0, "features": {"browser.user_agent": 0.0, "screen.width": 0.0}},
  "risk": {"score": 0.0, "engine_version": "engine-0.1.0", "indicators": {"missing_fraction": 0.0, "out_of_bounds_fraction": 0.0, "coverage_shortfall": 0.0, "entropy_deficit": 0.0}},
  "decision": null,
  "received_at": "2026-12-27T10:00:01Z"
}
```

### 2.3 Decision response headers (TBD-8)

Present only when an active last-known decision exists for the session;
the body `decision` is authoritative:

| Header | Value |
|---|---|
| `X-BrowserShield-Decision` | `allow` \| `challenge` \| `block` |
| `X-BrowserShield-Decision-Id` | decision UUID |
| `X-BrowserShield-Rule-Id` | rule ID (when the decision cites one) |
| `X-BrowserShield-Rule-Version` | integer version |
| `X-BrowserShield-Decision-Expires-At` | RFC 3339 UTC |
| `X-BrowserShield-Decision-Reason` | single-line text, ASCII, non-ASCII percent-encoded, no CR/LF |

When no active decision exists, none of these headers is sent and
`decision` is `null`. The reply never waits for persistence, similarity,
rule evaluation or AI (FR1–FR4, NFR1).

## 3. Decision API

`GET /v1/risk/session/{session_id}` — `Authorization: Bearer <server_key>`.

- `200`: `{schema_version: 1, session_id, decision}` where `decision` is
  the full record: `decision_id`, `session_id`, `outcome`
  (`allow|challenge|block`), `rule_id`, `rule_version`, `reason`,
  `reason_code`, `evidence` (JSON object snapshot), `package_ids` (UUID
  array), `engine_version`, `dry_run` (bool, always false here),
  `created_at`, `expires_at`.
- `404 SESSION_DECISION_NOT_FOUND`: known session, no active unexpired
  decision.
- `404 NOT_FOUND`: unknown session or session belongs to another
  application's site key.
- Returns only active decisions (`dry_run = false`, unexpired). Reads
  Redis first and falls back to PostgreSQL when the Redis entry is
  missing (decisions rebuildable from PostgreSQL, Report §4.2.9). A dry
  run evaluation returns 404 `SESSION_DECISION_NOT_FOUND`.

```json
{
  "schema_version": 1,
  "session_id": "a6d9e0c1-2f3b-4c7d-8e9f-0a1b2c3d4e5f",
  "decision": {
    "decision_id": "f4b2c3d4-...",
    "session_id": "a6d9e0c1-...",
    "outcome": "challenge",
    "rule_id": "impossible_travel",
    "rule_version": 3,
    "reason": "login location changed since baseline",
    "reason_code": "impossible_travel",
    "evidence": {"rule_hits": []},
    "package_ids": ["6f1c8d2e-..."],
    "engine_version": "engine-0.1.0",
    "dry_run": false,
    "created_at": "2026-12-27T10:00:05Z",
    "expires_at": "2026-12-27T11:00:05Z"
  }
}
```

## 4. Session WebSocket

`WS /v1/ws?session={session_id}&key={site_key}`. Site key, origin and
session ownership (the session must belong to the key's application) are
validated before upgrade; failure returns 401/403 or 404 in the error
envelope. Server-to-client text frames are JSON. `session.blocked` is
pushed when an active Block decision is recorded:

```json
{
  "type": "session.blocked",
  "schema_version": 1,
  "session_id": "a6d9e0c1-2f3b-4c7d-8e9f-0a1b2c3d4e5f",
  "decision_id": "f4b2c3d4-...",
  "reason": "impossible_travel",
  "rule_id": "impossible_travel",
  "rule_version": 3,
  "expires_at": "2026-12-27T11:00:05Z",
  "occurred_at": "2026-12-27T10:00:05Z"
}
```

`reason` in the push equals the Decision `reason_code` (short machine safe
string, `expires_at` may be `null`); full human readable text stays in
the Decision `reason` field. Dry run and expired decisions are never
pushed. Client may send `{"type":"ping"}` → `{"type":"pong"}`. Push is
convenience only; enforcement stays in the protected application.

## 5. Admin REST API

All routes require Clerk authentication plus role `analyst` or `admin`;
minimum role per route below. Actor comes from auth context `user_id`.

| Method | Path | Minimum role | Request / response |
|---|---|---|---|
| `GET` | `/v1/admin/sessions` | analyst | Query `status`, `limit`, `cursor` → list of Session |
| `GET` | `/v1/admin/sessions/{session_id}` | analyst | Session |
| `GET` | `/v1/admin/decisions` | analyst | Query `session_id`, `outcome`, `limit`, `cursor` → list of Decision |
| `GET` | `/v1/admin/decisions/{decision_id}` | analyst | Decision |
| `POST` | `/v1/admin/decisions/{decision_id}/override` | analyst | `{outcome, reason, reason_code?, expires_at?}` → new Decision; audit logged; published; `Idempotency-Key` required |
| `POST` | `/v1/admin/decisions/{decision_id}/expire` | analyst | `{reason}` → Decision made inactive; audit logged; published; `Idempotency-Key` required |
| `GET` | `/v1/admin/alerts` | analyst | Query `session_id`, `status`, `limit`, `cursor` → list of Alert |
| `GET` | `/v1/admin/alerts/{alert_id}` | analyst | Alert |
| `PATCH` | `/v1/admin/alerts/{alert_id}` | analyst | `{analyst_status}` → Alert |
| `POST` | `/v1/admin/investigations` | analyst | see `add-ai-investigation-agent` (moved to `/v1`) |
| `GET` | `/v1/admin/investigations` | analyst | query `session_id`, `status`, `limit`, `cursor` |
| `GET` | `/v1/admin/investigations/{id}` | analyst | Investigation |
| `POST` | `/v1/admin/investigations/query` | analyst | A2A v1.0 JSON RPC `SendMessage` / `SendStreamingMessage` |
| `GET` | `/v1/admin/rules` | analyst | list of Rule |
| `POST` | `/v1/admin/rules` | admin | new Rule version; 409 on duplicate `(rule_id, version)`; `Idempotency-Key` required |
| `POST` | `/v1/admin/rules/{rule_id}/dry-run` | admin | body `{session_id?, package_id?}` → 202 `{task_id}`; evaluates without changing decisions |
| `GET` | `/v1/admin/config` | admin | ThresholdsConfig |
| `PUT` | `/v1/admin/config/thresholds` | admin | ThresholdsConfig update → ThresholdsConfig; `Idempotency-Key` required |
| `GET` | `/v1/admin/health` | analyst | `{status, checks, queues, workers}` |
| `GET` | `/v1/admin/tasks` | admin | query `queue`, `state`, `limit`, `cursor` → archived task list |
| `POST` | `/v1/admin/tasks/{task_id}/requeue` | admin | 202 `{task_id}`; `Idempotency-Key` required |
| `GET` | `/v1/admin/audit-log` | admin | query `actor`, `action`, `target_type`, `limit`, `cursor` → list of AuditLogEntry |

List envelope: `{schema_version: 1, items: [...], next_cursor: string|null}`;
`next_cursor` is `null` on the last page. `limit` and cursor format are
configuration/opaque.

Resource shapes (fields from Report Table 4.7, wire JSON snake_case):

```json
Session: {
  "session_id": "uuid", "baseline": {"ip": "string", "user_agent": "string", "location": "string"},
  "fingerprint_digest": "64hex|null", "anomaly_flags": ["string"], "status": "active|flagged|closed",
  "active_decision": "Decision|null", "created_at": "RFC3339", "last_seen_at": "RFC3339"
}
Decision: {
  "decision_id": "uuid", "session_id": "uuid", "outcome": "allow|challenge|block",
  "rule_id": "string|null", "rule_version": "int|null", "reason": "string",
  "reason_code": "string", "evidence": {}, "package_ids": ["uuid"],
  "engine_version": "string", "dry_run": false,
  "created_at": "RFC3339", "expires_at": "RFC3339"
}
Alert: {
  "alert_id": "uuid", "timestamp": "RFC3339", "session_id": "uuid", "decision_id": "uuid",
  "outcome": "allow|challenge|block", "risk_score": 0.0,
  "rule_hits": [{"rule_id": "string", "rule_version": 1, "fired": true, "severity": "string", "evidence": {}}],
  "ai_explanation": "string|null", "recommendation": "string|null",
  "analyst_status": "open|acknowledged|resolved|dismissed"
}
Rule: {
  "rule_id": "string", "version": 1, "name": "string", "condition": {},
  "severity": "low|medium|high|critical", "state": "draft|active|disabled",
  "created_at": "RFC3339", "created_by": "user_id"
}
ThresholdsConfig: {
  "thresholds": {"allow_max": 0.0, "block_min": 0.0},
  "weights": {"missing_fraction": 0.0, "out_of_bounds_fraction": 0.0, "coverage_shortfall": 0.0, "entropy_deficit": 0.0},
  "decision_ttl_seconds": 3600, "updated_at": "RFC3339", "updated_by": "user_id"
}
AuditLogEntry: {
  "id": "uuid", "actor": "user_id", "action": "string", "target_type": "string",
  "target_id": "string", "timestamp": "RFC3339", "details": {}
}
```

Rule versions are append-only: no update-in-place or delete route. Numeric
values shown as `0.0` are examples only; weights/thresholds/TTL are
configuration and remain Phase I TBDs. Override/expire creates a new
decision row and audit entry and publishes the update so collection
headers, the decision API, session WebSocket and admin WebSocket reflect it.
Override default `reason_code` is `analyst_override` when omitted.

Mutating admin routes (`POST` override, `POST` expire, `POST` rules,
`PUT` thresholds, `POST` requeue, `POST` investigations) require the
`Idempotency-Key` header and reuse the existing idempotency middleware
(`idemp:` prefix, existing TTL). A repeated key returns the original
response and creates no second decision, audit row or task. Reads ignore
the header.

## 6. Admin WebSocket

`WS /v1/admin/ws` (Clerk cookie `__session` or bearer token, role
`analyst` or `admin`, checked on upgrade). Text frame envelope:

```json
{"type": "decision.updated", "schema_version": 1, "occurred_at": "2026-12-27T11:00:00Z", "data": {}}
```

Event types: `session.updated`, `decision.created`, `decision.updated`,
`alert.created`, `alert.updated`, `investigation.updated`,
`rule.created`, `health.changed`, `ping`, `pong`. `data` matches the
matching REST resource. Client may send
`{"type":"subscribe","topics":["sessions","decisions","alerts","investigations","rules","health"]}`;
without it the socket streams all topics allowed by the caller's role.
Admin-only management events are not streamed to `analyst`.

## 7. Health endpoints

- `GET /healthz` → `200 {"status":"ok"}` (liveness, no dependency checks,
  no auth).
- `GET /readyz` → `200 {"status":"ready","checks":{"postgres":"ok","redis":"ok"}}`
  or `503 {"status":"not_ready","checks":{"postgres":"ok|down","redis":"ok|down"}}`
  (no auth).
- `/status` stays the boilerplate detailed health endpoint, not part of
  this contract.

## 8. Shared Redis keys and pub/sub channels

Shared by the `http` and `worker` roles (Report §4.6, §4.2.9):

| Key / channel | Meaning |
|---|---|
| `bs:decision:{session_id}` | JSON active Decision record with TTL equal to `expires_at - now`, or no TTL when `expires_at` is null |
| `bs:pub:session:{session_id}` | Pub/sub channel for session WebSocket frames (`session.blocked`) |
| `bs:pub:admin:events` | Pub/sub channel for admin WebSocket event envelopes |
| `bs:session:{session_id}:app` | `app_id` ownership cache for session WebSocket and decision API; PostgreSQL is authoritative |

Only active decisions (`dry_run = false`, unexpired) are written to
`bs:decision:*` and published. Expired entries are absent and treated as
no decision.

## 9. Shared async task contract (http → worker roles)

Report §4.2.7 Table 4.4; single binary with `http` and `worker` roles
sharing PostgreSQL and Redis/asynq. Fast server consumes `critical` and
`default`; slow server consumes `low`.

| Task type | Queue | Task ID / idempotency key | JSON payload |
|---|---|---|---|
| `collection:persist` | `default` | `collection:<package_id>` | `{"package_id": "uuid"}` |
| `similarity:match` | `default` | `similarity:<session_id>:<canonical_digest>` | `{"session_id": "uuid", "package_id": "uuid", "canonical_digest": "64hex"}` |
| `rules:evaluate` | `critical` | `rules:<session_id>:<rule_version>:<package_id>` | `{"session_id": "uuid", "package_id": "uuid", "rule_version": 1}` |
| `decision:expire` | `critical` | `decision:expire:<decision_id>` | `{"decision_id": "uuid"}` |
| `investigation:run` | `low` | `investigation:<investigation_id>` | `{"investigation_id": "uuid"}` |
| `notify:email` | `low` | `notify:<message_key>` | `{"message_key": "string"}` |

Retries, backoff, archive retention and timeouts remain configuration
(TBD-12 untouched).

## 10. TBD closure ledger

| TBD | Closed by |
|---|---|
| TBD-6 | §2 request/response field names |
| TBD-7 | §1.2 three-credential scheme (site key, server key, Clerk session) |
| TBD-8 | §2.3 `X-BrowserShield-Decision*` headers and §3/§4 decision body/push (active non dry run decisions only) |
| TBD-9 | §4 `session.blocked` payload |
| TBD-10 | §1.2 and §5/§6 Clerk + `analyst`/`admin` role model and admin WS auth |
| TBD-11 | §2/§3 stable JSON schemas with `schema_version: 1` |
