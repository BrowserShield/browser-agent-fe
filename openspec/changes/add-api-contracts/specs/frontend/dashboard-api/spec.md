# Spec Delta

## Purpose

Defines how the analyst and admin dashboard consumes the frozen
`/v1/admin` REST and WebSocket contracts, including Clerk authentication,
pagination, role aware controls and live updates.

## ADDED Requirements

### Requirement: Dashboard uses frozen admin contract

The dashboard SHALL authenticate with Clerk and call `/v1/admin/*` routes
using the resource shapes in `docs/shared/api-contracts.md`. It SHALL use
`limit` and `cursor` pagination and surface the shared RFC 7807 error
envelope. The actor comes from the session; the dashboard SHALL NOT send an
actor field.

#### Scenario: List page consumes cursor pagination

- **WHEN** the dashboard loads the sessions or alerts list
- **THEN** it requests with `limit`, renders `items`, and follows `next_cursor` until null

#### Scenario: Dashboard shows mapped role controls

- **WHEN** the signed-in user has mapped role `analyst`
- **THEN** rule creation, threshold config, task requeue and audit log controls are hidden

### Requirement: Dashboard sends idempotency keys

The dashboard SHALL send a fresh `Idempotency-Key` on every mutating
admin request and reuse the same key when retrying the same action after a
network failure. It SHALL NOT generate a new key for a retry of the same
action.

#### Scenario: Retry reuses idempotency key

- **WHEN** an override request times out and the dashboard retries it
- **THEN** the retry sends the same `Idempotency-Key` and receives the original result

### Requirement: Dashboard live stream envelope

The dashboard SHALL connect to `WS /v1/admin/ws` with the Clerk session
cookie or bearer token and SHALL handle JSON frames `{type,
schema_version, occurred_at, data}` for `session.updated`,
`decision.created`, `decision.updated`, `alert.created`,
`alert.updated`, `investigation.updated`, `rule.created`,
`health.changed`, `ping` and `pong`. Event `data` SHALL render as the
matching REST resource.

#### Scenario: Decision event updates dashboard state

- **WHEN** the dashboard receives a `decision.updated` frame
- **THEN** it updates the affected session or decision view using the frame `data`

### Requirement: Dashboard reconnect refresh

On WebSocket disconnect the dashboard SHALL reconnect and refresh current
REST state rather than assuming missed events.

#### Scenario: Reconnect refreshes state

- **WHEN** the admin WebSocket disconnects and reconnects
- **THEN** the dashboard re-fetches current REST resources and continues handling new events
