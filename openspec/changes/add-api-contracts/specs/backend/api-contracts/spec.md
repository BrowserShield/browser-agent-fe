# Spec Delta

## Purpose

Defines the frozen shared API contract for BrowserShield: canonical `/v1`
route prefix, media types, versioning, the shared RFC 7807 error envelope,
the three authentication schemes, protected application registry, shared
Redis keys and rate limit signaling. It closes Phase I TBD-7 and the shared
parts of TBD-6/TBD-11.

## ADDED Requirements

### Requirement: Canonical `/v1` prefix for product routes

All BrowserShield HTTP product routes SHALL live under `/v1`:
`POST /v1/fingerprints`, `GET /v1/risk/session/{session_id}`,
`WS /v1/ws`, `/v1/admin/*` and `WS /v1/admin/ws`, plus root `/healthz` and
`/readyz`. The boilerplate example routes under `/api/v1` SHALL stay outside
the contract, and investigation routes SHALL use `/v1/admin/investigations`.

#### Scenario: Product routes resolve under /v1

- **WHEN** a client calls `POST /v1/fingerprints` or `GET /v1/risk/session/{session_id}` or `/v1/admin/sessions` with valid credentials
- **THEN** the request is routed to the BrowserShield handler, not the `/api/v1` example group

#### Scenario: Boilerplate example routes stay untouched

- **WHEN** a client calls `/api/v1/posts`
- **THEN** the existing boilerplate example route handles the request unchanged

### Requirement: Versioned JSON media types

BrowserShield JSON bodies SHALL use `application/json; charset=utf-8`, and
error responses SHALL use `application/problem+json`. Every BrowserShield
body SHALL carry `schema_version: 1` until a new major version changes it.
Timestamps SHALL be RFC 3339 UTC (`Z`), IDs lowercase UUID v4 strings and
digests lowercase 64 character hex SHA-256.

#### Scenario: Unsupported media type rejected before processing

- **WHEN** a client sends `POST /v1/fingerprints` with a `Content-Type` other than `application/json`
- **THEN** the server responds 415 with the shared error envelope and performs no fingerprint computation

#### Scenario: Unsupported schema version rejected

- **WHEN** a request body declares `schema_version` other than `1`
- **THEN** the server responds 400 with code `VALIDATION_ERROR` and performs no fingerprint computation

### Requirement: Shared RFC 7807 error envelope

All `/v1` error responses, including WebSocket upgrade failures, SHALL use
the `internal/errs.HTTPError` RFC 7807 envelope with `type`, `title`,
`status`, `detail`, `code`, `message` and optional `instance`, `override`,
`errors`, `action`. Rate limited responses SHALL be 429 with `Retry-After`
seconds when known.

#### Scenario: Error body has RFC 7807 fields

- **WHEN** any `/v1` request fails authentication or validation
- **THEN** the response content type is `application/problem+json` and the body contains `type`, `title`, `status`, `detail`, `code` and `message`

### Requirement: Three credential types

The contract SHALL use a non-secret site key (`X-BrowserShield-Key`) for
browser collection and session WebSocket, a secret server key
(`Authorization: Bearer`) for the decision API, and a Clerk dashboard
session (bearer token or `__session` cookie) for admin routes.

#### Scenario: Missing site key rejected before compute

- **WHEN** a client posts to `/v1/fingerprints` without a valid `X-BrowserShield-Key`
- **THEN** the server responds 401 with the shared error envelope and performs no computation

#### Scenario: Server key scoped to its application

- **WHEN** a protected application calls `GET /v1/risk/session/{id}` with a valid server key for a session belonging to another application
- **THEN** the server responds 404 and does not return the decision

### Requirement: Credential checks before work

Credential checks SHALL happen before compute, lookup or upgrade. Missing,
unknown or disabled credentials SHALL return 401; an authenticated
dashboard user without an allowed role SHALL return 403; a foreign
application session SHALL return 404.

#### Scenario: Authenticated dashboard user without role is forbidden

- **WHEN** a Clerk authenticated user whose mapped role is neither `analyst` nor `admin` calls `/v1/admin/sessions`
- **THEN** the server responds 403 with the shared error envelope

### Requirement: Protected application registry and session ownership

Protected applications SHALL load at boot from existing koanf config
`BOILERPLATE_BROWSERSHIELD__APPS` as a JSON list with `app_id`, `name`,
unique `site_key`, `server_key`, `allowed_origins` and `status`
(`active|disabled`). Duplicate IDs or keys, empty keys and empty origins
SHALL fail startup. Server keys SHALL never be logged or returned. Each
collection and session SHALL store the `app_id` of its site key; the first
accepted package fixes session ownership.

#### Scenario: Invalid app config fails startup

- **WHEN** two protected applications share a `site_key`
- **THEN** the backend fails startup with a clear error before serving requests

#### Scenario: Foreign app key cannot claim a session

- **WHEN** a package uses application B's site key with a `session_id` already owned by application A
- **THEN** the server rejects it with 404 or 403 before compute and does not alter the session

#### Scenario: Server key never exposed

- **WHEN** any admin or public response is inspected
- **THEN** no `server_key` value appears in a response body, header or log line

### Requirement: Shared Redis keys and pub/sub channels

The http and worker roles SHALL share these Redis keys:
`bs:decision:{session_id}` for the JSON active decision with TTL matching
expiry, `bs:pub:session:{session_id}` for session WebSocket frames,
`bs:pub:admin:events` for admin WebSocket frames, and
`bs:session:{session_id}:app` for session ownership cache (PostgreSQL is
authoritative). Only active decisions SHALL be written or published.

#### Scenario: Expired decision is not published

- **WHEN** a decision is already expired or is a dry run evaluation
- **THEN** no entry is written to `bs:decision:{session_id}` and no frame is published to any channel
