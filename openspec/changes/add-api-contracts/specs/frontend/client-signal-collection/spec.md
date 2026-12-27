# Spec Delta

## Purpose

Freezes the browser side wire contract for the JavaScript client module:
signal package JSON fields, authentication header, reply reading and the
`session.blocked` WebSocket payload. Closes Phase I TBD-6, TBD-7 (client
side), TBD-9 and TBD-11 for the client module.

## ADDED Requirements

### Requirement: Client signal package metadata

The client SHALL post `application/json; charset=utf-8` to
`POST /v1/fingerprints` with `X-BrowserShield-Key` from host config and a
`schema_version: 1` body containing `package_id` (UUID v4 reused on retry),
`session_id`, `collected_at`, `client.module_version` and `signals`. It
SHALL NOT send digests, entropy, similarity, risk or decision fields.

#### Scenario: Package omits client-computed values

- **WHEN** the client builds a signal package
- **THEN** the body contains only collected raw signals and package metadata, with no digest, entropy, risk or similarity fields

#### Scenario: Retry reuses package ID

- **WHEN** a submission is retried after a network failure
- **THEN** the retried request carries the same `package_id` as the first attempt

### Requirement: Client raw signal groups

The client SHALL send raw values in the optional groups `browser`, `os`,
`screen`, `hardware`, `canvas`, `webgl`, `audio` and `network` as listed in
`docs/shared/api-contracts.md`. It SHALL omit unavailable groups rather
than invent values. The client SHALL never hold or send a server key.

#### Scenario: Unavailable signal group omitted

- **WHEN** a browser cannot provide a WebGL context
- **THEN** the client omits the `webgl` group and still submits the other collected signals

### Requirement: Client reads collection reply and decision headers

The client SHALL parse the reply body (`digests`, `entropy`, `risk`,
`decision`) and MAY read `X-BrowserShield-Decision*` headers. It SHALL
treat 400, 401, 413, 415 and 429 as terminal for that package and SHALL
NOT retry them automatically with a new package ID. It SHALL NOT enforce
the decision itself.

#### Scenario: Terminal rejection not retried

- **WHEN** the server responds 401 or 413 to a package submission
- **THEN** the client stops retrying that package and reports the error to the host application

### Requirement: Client session WebSocket payload

The client SHALL connect to `WS /v1/ws?session={session_id}&key={site_key}`.
It SHALL handle server frames with `type: "session.blocked"`,
`schema_version: 1`, `session_id`, `decision_id`, `reason` (equal to
decision `reason_code`), `rule_id`, `rule_version`, `expires_at` and
`occurred_at`. Receiving a frame SHALL only notify the host application.

#### Scenario: Client reports session.blocked to host application

- **WHEN** the session WebSocket receives a `session.blocked` frame
- **THEN** the client passes the decision details to the host application without blocking or modifying page behaviour itself

#### Scenario: Client ping keeps socket alive

- **WHEN** the client sends `{"type":"ping"}`
- **THEN** the server answers `{"type":"pong"}` and the client keeps the socket open
