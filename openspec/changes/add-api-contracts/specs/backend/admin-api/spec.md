# Spec Delta

## Purpose

Defines the analyst and admin REST surface and the dashboard WebSocket
event envelope under `/v1/admin`, including Clerk authentication, the fixed
role mapping and mutating route idempotency. Closes Phase I TBD-10.

## ADDED Requirements

### Requirement: Admin authentication and role mapping

`/v1/admin/*` and `WS /v1/admin/ws` SHALL require an authenticated Clerk
session. Clerk role `org:admin` SHALL map to `admin` and `org:analyst` to
`analyst`; admin includes analyst permissions. Any other or missing role
SHALL return 403. The actor SHALL come from context `user_id`, never from
the request body.

#### Scenario: Analyst can read sessions

- **WHEN** a Clerk authenticated user with mapped role `analyst` calls `GET /v1/admin/sessions`
- **THEN** the server returns the paginated session list

#### Scenario: Analyst cannot mutate rules or config

- **WHEN** a user with role `analyst` calls `POST /v1/admin/rules` or `PUT /v1/admin/config/thresholds`
- **THEN** the server returns 403 and no rule or config change occurs

#### Scenario: Unmapped Clerk role forbidden

- **WHEN** an authenticated user has Clerk organization role `org:member`
- **THEN** every `/v1/admin/*` route returns 403 in the shared error envelope

### Requirement: Admin WebSocket authentication

`WS /v1/admin/ws` SHALL accept the Clerk `__session` cookie or
`Authorization: Bearer <clerk-session-token>` on upgrade and reject
missing sessions with 401 and disallowed roles with 403 before upgrade.

#### Scenario: Unauthenticated admin WebSocket rejected

- **WHEN** a client connects to `WS /v1/admin/ws` without a valid Clerk session cookie or bearer token
- **THEN** the upgrade is rejected with 401 and no event stream is opened

### Requirement: Analyst admin route matrix

Analyst role SHALL allow `GET /v1/admin/sessions`, `GET /v1/admin/sessions/{id}`,
`GET /v1/admin/decisions`, `GET /v1/admin/decisions/{id}`,
`POST /v1/admin/decisions/{id}/override`, `POST /v1/admin/decisions/{id}/expire`,
`GET /v1/admin/alerts`, `GET /v1/admin/alerts/{id}`,
`PATCH /v1/admin/alerts/{id}`, investigation routes under
`/v1/admin/investigations`, `GET /v1/admin/rules` and `GET /v1/admin/health`.

#### Scenario: Analyst reads decisions list

- **WHEN** an analyst calls `GET /v1/admin/decisions`
- **THEN** the server returns a paginated decision list

### Requirement: Admin-only route matrix

Admin role SHALL allow all analyst routes plus `POST /v1/admin/rules`,
`POST /v1/admin/rules/{rule_id}/dry-run`, `GET /v1/admin/config`,
`PUT /v1/admin/config/thresholds`, `GET /v1/admin/tasks`,
`POST /v1/admin/tasks/{task_id}/requeue` and `GET /v1/admin/audit-log`.

#### Scenario: Admin can read audit log

- **WHEN** an admin calls `GET /v1/admin/audit-log`
- **THEN** the server returns a paginated audit log list

### Requirement: Admin cursor pagination

List endpoints SHALL use `limit` and opaque `cursor` query parameters and
return `{schema_version, items, next_cursor}` where `next_cursor` is null
on the last page. Resource shapes SHALL match
`docs/shared/api-contracts.md`.

#### Scenario: Cursor pagination ends with null

- **WHEN** a client pages through `GET /v1/admin/alerts` until the last page
- **THEN** the final response has `next_cursor: null` and every response carries `schema_version` and `items`

### Requirement: Append-only rule versions

`POST /v1/admin/rules` SHALL create a new immutable rule version and
return 409 on duplicate `(rule_id, version)`. No route SHALL update or
delete a rule version in place. Admin dry run SHALL evaluate without
changing any decision.

#### Scenario: Duplicate rule version rejected

- **WHEN** an admin posts a rule version whose `(rule_id, version)` already exists
- **THEN** the server returns 409 `CONFLICT` and leaves the stored rule unchanged

### Requirement: Overrides, expiries and audit logging

Override SHALL accept `{outcome, reason, reason_code?, expires_at?}` and
create a new decision with actor from context; default `reason_code` is
`analyst_override`. Expire SHALL accept `{reason}` and deactivate the
decision immediately. Both SHALL write an `audit_log` entry and publish the
update to Redis.

#### Scenario: Analyst override creates decision and audit entry

- **WHEN** an analyst posts a valid override for a decision
- **THEN** a new decision record with the new outcome and actor exists, an audit log entry is written, and the change is published

#### Scenario: Expire removes decision from next reply

- **WHEN** an analyst expires a decision
- **THEN** the next collection reply has no decision headers and no decision body, and the decision API returns 404 `SESSION_DECISION_NOT_FOUND`

### Requirement: Mutating admin idempotency

Mutating admin routes (`POST` override, `POST` expire, `POST` rules,
`PUT` thresholds, `POST` requeue, `POST` investigations) SHALL require the
`Idempotency-Key` header and reuse existing idempotency middleware. A
repeated key SHALL return the original response and create no second
decision, audit entry or task.

#### Scenario: Repeated override key creates one decision

- **WHEN** an analyst sends the same override request twice with the same `Idempotency-Key`
- **THEN** the second call returns the first response and only one decision and one audit entry exist

#### Scenario: Missing idempotency key rejected

- **WHEN** a mutating admin request omits the `Idempotency-Key` header
- **THEN** the server responds 400 `VALIDATION_ERROR` and makes no change

### Requirement: Admin WebSocket event envelope

`WS /v1/admin/ws` SHALL stream JSON text frames `{type, schema_version,
occurred_at, data}`. `data` SHALL match the matching REST resource. Event
types SHALL be `session.updated`, `decision.created`, `decision.updated`,
`alert.created`, `alert.updated`, `investigation.updated`, `rule.created`,
`health.changed`, `ping` and `pong`.

#### Scenario: Decision update pushed to dashboard

- **WHEN** an active decision is created or overridden while the dashboard is connected
- **THEN** the dashboard receives a `decision.created` or `decision.updated` frame whose `data` matches the decision REST shape

### Requirement: Admin WebSocket topic subscriptions

Clients MAY send `{"type":"subscribe","topics":[...]}` with topics
`sessions`, `decisions`, `alerts`, `investigations`, `rules` and `health`.
Without a subscribe frame the socket SHALL stream all topics allowed by
the caller's role and SHALL NOT stream admin only management events to an
analyst.

#### Scenario: Analyst limited to allowed topics

- **WHEN** an analyst subscribes to topics including `health`
- **THEN** the socket streams requested topics allowed for analyst and never streams admin only events

#### Scenario: Dry run decision not streamed

- **WHEN** a dry run rule evaluation happens
- **THEN** no `decision.created` or `decision.updated` frame is sent

### Requirement: Health endpoint bodies

`GET /healthz` SHALL return 200 `{"status":"ok"}` with no dependency
checks and no auth. `GET /readyz` SHALL return 200
`{"status":"ready","checks":{"postgres":"ok","redis":"ok"}}` or 503
`{"status":"not_ready","checks":{"postgres":"ok|down","redis":"ok|down"}}`
with no auth.

#### Scenario: Redis down makes process not ready

- **WHEN** PostgreSQL responds but Redis is unreachable
- **THEN** `/readyz` returns 503 with `status: not_ready` and `checks.redis: down`, while `/healthz` still returns 200 `status: ok`
