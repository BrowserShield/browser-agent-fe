# Spec Delta

## Purpose

Freezes the wire contract of `POST /v1/fingerprints` on top of the existing
`backend/fingerprint-collection` capability: signal package request schema,
collection reply schema, decision response headers and site key
authentication. Closes Phase I TBD-6, TBD-8 (collection reply) and TBD-11.

## ADDED Requirements

### Requirement: Frozen signal package metadata

`POST /v1/fingerprints` SHALL accept `schema_version: 1` JSON with required
top level fields `schema_version`, `package_id` (UUID v4 generated once per
package and reused on retry), `session_id` (UUID v4), `collected_at`
(RFC 3339 UTC), `client.module_version` and `signals`. Unknown extra
fields SHALL be ignored; client sent digest or risk fields SHALL be
ignored and never trusted.

#### Scenario: Client-supplied digest is ignored

- **WHEN** a package includes an unknown field claiming a digest or risk value
- **THEN** the server ignores it and computes digests, entropy and risk itself

#### Scenario: Malformed package rejected before compute

- **WHEN** a client sends malformed JSON or omits `session_id`
- **THEN** the server returns 400 `VALIDATION_ERROR` or `MALFORMED_PACKAGE` and performs no computation

### Requirement: Frozen signal group schema and tolerance

`signals` SHALL allow optional groups `browser`, `os`, `screen`,
`hardware`, `canvas`, `webgl`, `audio` and `network` with fields listed in
`docs/shared/api-contracts.md`. Missing groups or fields SHALL be accepted
and recorded as missing feature indicators; out of range values SHALL be
accepted and recorded as out of bounds indicators. Bodies over 1 MiB
SHALL return 413 and wrong content types 415.

#### Scenario: Missing signal group still computes

- **WHEN** a valid package omits the `audio` group
- **THEN** the server accepts it, records a missing feature indicator, and returns digests, entropy and risk

#### Scenario: Out-of-range value recorded not rejected

- **WHEN** a package sends a known numeric signal outside its expected range
- **THEN** the server accepts the package and records an out of bounds indicator

#### Scenario: Oversized or wrong type rejected

- **WHEN** a package body exceeds 1 MiB or sends a non JSON content type
- **THEN** the server returns 413 or 415 before compute

### Requirement: Frozen collection reply schema

A successful collection reply SHALL be HTTP 200 with `schema_version: 1`,
`package_id`, `session_id`, `digests` (`canonical`, `core`), `entropy`
(`aggregate`, `features`), `risk` (`score`, `engine_version`,
`indicators`) and `received_at`. Indicators SHALL be `missing_fraction`,
`out_of_bounds_fraction`, `coverage_shortfall` and `entropy_deficit`.
Similarity SHALL NOT appear in risk.

#### Scenario: Reply includes computed fields

- **WHEN** a valid package is submitted
- **THEN** the reply returns 200 with digests, entropy, risk indicators and engine version

### Requirement: Non-blocking reply with last-known decision

The reply SHALL NOT wait for persistence, similarity, rule evaluation or
AI. `decision` SHALL be null when absent, expired or only a dry run
exists, otherwise the last-known active decision object with `decision_id`,
`outcome`, `rule_id`, `rule_version`, `reason`, `reason_code`,
`created_at` and `expires_at`.

#### Scenario: Reply returns before async work

- **WHEN** workers and database writes are slow or unavailable
- **THEN** the reply returns 200 with computed fields and `decision` without waiting

#### Scenario: Active decision included in body

- **WHEN** an active non dry run decision exists for the session
- **THEN** the reply `decision` object carries `reason_code` and human `reason` along with ID, outcome, rule and expiry

#### Scenario: Dry run and expired decision hidden

- **WHEN** the only stored decision is a dry run or expired
- **THEN** the reply `decision` is null and no decision headers are sent

### Requirement: Decision response headers

When an active decision exists, the reply SHALL include
`X-BrowserShield-Decision` (`allow|challenge|block`),
`X-BrowserShield-Decision-Id`, `X-BrowserShield-Rule-Id` when cited,
`X-BrowserShield-Rule-Version`, `X-BrowserShield-Decision-Expires-At`
(RFC 3339 UTC) and `X-BrowserShield-Decision-Reason` (single line ASCII,
non ASCII percent encoded, no CR/LF). Without an active decision none of
these headers SHALL be sent. The body decision is authoritative.

#### Scenario: Headers mirror active decision

- **WHEN** an active Block decision exists for the session
- **THEN** the response carries `X-BrowserShield-Decision: block` with matching decision ID, rule ID, rule version and expiry headers

#### Scenario: No headers without decision

- **WHEN** no active decision exists for the session
- **THEN** the response sends none of the `X-BrowserShield-Decision*` headers and `decision` is null

### Requirement: Site key authentication on collection

`POST /v1/fingerprints` SHALL require a valid `X-BrowserShield-Key`
checked before size or shape processing, reject missing, unknown or
disabled keys with 401, and bind the accepted package and first session
record to that key's `app_id` (see `backend/api-contracts`).

#### Scenario: Unknown site key rejected

- **WHEN** a client submits a package with an unknown `X-BrowserShield-Key`
- **THEN** the server returns 401 before reading or computing the package
