# Spec Delta

## Purpose

Defines the decision delivery wire contracts: the protected application
decision API, the browser session WebSocket `session.blocked` payload, and
decision header names already added to `backend/fingerprint-collection`.
Closes Phase I TBD-8 and TBD-9.

## ADDED Requirements

### Requirement: Decision API request and errors

`GET /v1/risk/session/{session_id}` SHALL require a valid server key
scoped to the application owning the session. Unknown or foreign sessions
SHALL return 404 `NOT_FOUND`; known sessions without an active non dry run
decision SHALL return 404 `SESSION_DECISION_NOT_FOUND`; missing or invalid
keys SHALL return 401 before lookup.

#### Scenario: Server key cannot read another application's session

- **WHEN** a server key from application A requests a session created with application B's site key
- **THEN** the server returns 404 `NOT_FOUND`

#### Scenario: No active decision

- **WHEN** the session has no unexpired non dry run decision
- **THEN** the server returns 404 with code `SESSION_DECISION_NOT_FOUND` in the shared error envelope

### Requirement: Decision API response shape

A successful response SHALL be HTTP 200 with `schema_version: 1`,
`session_id` and `decision` carrying `decision_id`, `session_id`,
`outcome` (`allow|challenge|block`), `rule_id`, `rule_version`, `reason`,
`reason_code`, `evidence`, `package_ids`, `engine_version`, `dry_run`
(always false), `created_at` and `expires_at`. It SHALL read Redis and
fall back to PostgreSQL on a miss, and never compute or alter a decision.

#### Scenario: Active decision returned to owning application

- **WHEN** the owning application calls `GET /v1/risk/session/{id}` for a session with an active Block decision
- **THEN** the server returns the full decision record with outcome `block` and the stored evidence, rule version and expiry

#### Scenario: Redis miss rebuilt from PostgreSQL

- **WHEN** the Redis decision entry is missing but the decision exists in PostgreSQL
- **THEN** the endpoint returns the same decision record from PostgreSQL

### Requirement: Session WebSocket authentication and ownership

`WS /v1/ws` SHALL require query parameters `session={session_id}` and
`key={site_key}`, validate the site key, allowed origin and that the
session belongs to the key's application before upgrade, and reject with
401, 403 or 404 using the shared error envelope. The server SHALL push JSON
text frames for the subscribed session only.

#### Scenario: Missing or wrong site key rejected before upgrade

- **WHEN** a client opens `WS /v1/ws?session={id}` without a valid `key`
- **THEN** the upgrade is rejected with 401 and no socket is opened

#### Scenario: Foreign application session rejected

- **WHEN** a valid site key from application A opens `WS /v1/ws` for a session owned by application B
- **THEN** the upgrade is rejected with 404 and no socket is opened

### Requirement: `session.blocked` push payload

When an active Block decision is recorded, the session WebSocket SHALL
push a JSON text frame with `type: "session.blocked"`, `schema_version: 1`,
`session_id`, `decision_id`, `reason` (equal to the Decision `reason_code`),
`rule_id`, `rule_version`, `expires_at` (RFC 3339 UTC or null) and
`occurred_at`. Dry run and expired decisions SHALL NOT be pushed. The push
is a convenience notification only, not enforcement.

#### Scenario: Block decision pushes session.blocked

- **WHEN** an active Block decision is recorded for a connected session
- **THEN** the connected socket receives a `session.blocked` frame whose `reason` equals the decision `reason_code`

#### Scenario: Dry run block not pushed

- **WHEN** a dry run rule evaluation would produce Block
- **THEN** no `session.blocked` frame is sent

### Requirement: Session WebSocket ping and pong

The server SHALL answer optional client text frames `{"type":"ping"}` with
`{"type":"pong"}`. The server SHALL NOT accept any other client message.

#### Scenario: Ping answered with pong

- **WHEN** a connected client sends `{"type":"ping"}`
- **THEN** the server responds with `{"type":"pong"}`
