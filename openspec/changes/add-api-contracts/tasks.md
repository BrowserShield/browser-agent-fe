# Tasks

## 1. Contract documentation and spec deltas

- [x] 1.1 Write the shared contract document at `docs/shared/api-contracts.md` with route surface, auth matrix, protected application registry, request/response schemas, headers, WebSocket payloads, admin route shapes, health bodies, Redis keys, async task table and error envelope.
- [x] 1.2 Add the `add-api-contracts` OpenSpec change with spec deltas for `backend/api-contracts`, `backend/fingerprint-collection`, `backend/decision-delivery`, `backend/admin-api`, `frontend/client-signal-collection` and `frontend/dashboard-api`.
- [x] 1.3 Mirror the same `add-api-contracts` change and `docs/shared/api-contracts.md` into `browser-agent-fe/openspec` and `browser-agent-fe/docs/shared/`.
- [x] 1.4 Reconcile `add-ai-investigation-agent` references from `/api/v1/admin/investigations` to `/v1/admin/investigations` and remove the stale `--store browser-agent-specs` validation reference in both repositories.

## 2. Backend contract implementation (after approval)

- [ ] 2.1 Mount the BrowserShield `/v1` route group in `internal/router` for `POST /v1/fingerprints`, `GET /v1/risk/session/{session_id}`, `WS /v1/ws`, `/v1/admin/*` and `WS /v1/admin/ws`, keeping `/api/v1` example routes untouched; verify router tests for route resolution and 404 isolation.
- [ ] 2.2 Add boot validated protected application registry config `BOILERPLATE_BROWSERSHIELD__APPS` (JSON list with `app_id`, `name`, unique `site_key`, secret `server_key`, `allowed_origins`, `status`), fail startup on duplicate/empty/missing values, and add site-key and server-key auth middleware that reject 401 before handler work and never log server keys; verify config and middleware tests.
- [ ] 2.3 Align the existing Clerk 401 body to the shared RFC 7807 envelope and add `RequireRole(analyst|admin)` with deterministic mapping `org:admin` to `admin`, `org:analyst` to `analyst` and 403 for any other role; verify middleware tests.
- [ ] 2.4 Bind accepted collection packages and first session records to the site key's `app_id`, reject packages for a foreign app with 404/403 before compute, and enforce session ownership on `GET /v1/risk/session/{session_id}` and `WS /v1/ws`; verify ownership tests.
- [ ] 2.5 Add the `POST /v1/fingerprints` request and response model and handler matching `schema_version: 1` fields, validation order (401 then 415 then 413 then 400 before compute), missing and out-of-range indicator acceptance, active decision only rules (exclude dry run and expired), `reason_code` and `reason`, decision headers and non-blocking reply; verify handler tests for each status and header case.
- [ ] 2.6 Add the decision delivery handler and WebSocket: `GET /v1/risk/session/{session_id}` with Redis read and PostgreSQL fallback, `WS /v1/ws` site-key, origin and ownership validation, `session.blocked` subscriber frames with `reason` equal to `reason_code`, and ping/pong; verify tests for 200, 404 `SESSION_DECISION_NOT_FOUND`, foreign-session 404, Redis miss fallback and blocked push payload.
- [ ] 2.7 Add the `/v1/admin/*` handlers, resource models and `WS /v1/admin/ws` hub for the route matrix, role checks, cursor pagination, override and expire (with `reason_code`, audit logging and publication), append-only rules, config thresholds, health, tasks requeue and investigation routes at `/v1/admin/investigations`; verify handler and hub tests per role matrix and event type.
- [ ] 2.8 Require `Idempotency-Key` on mutating admin routes (override, expire, rules create, config thresholds, task requeue, investigations create) reusing existing idempotency middleware and rejecting a missing key with 400; verify repeated key returns original response and creates no duplicate decision, audit row or task.
- [ ] 2.9 Define and use the shared Redis keys and channels: `bs:decision:{session_id}` with TTL matching expiry, `bs:pub:session:{session_id}`, `bs:pub:admin:events`, `bs:session:{session_id}:app`; write and publish only active non dry run decisions; verify key, TTL, channel and dry run exclusion tests.
- [ ] 2.10 Align `/healthz` and `/readyz` response bodies to the contract (`/readyz` includes `postgres` and `redis` checks and 503 body) and keep `/status` unchanged; verify dependency-up/down tests.
- [ ] 2.11 Register the shared asynq task types, queues and task IDs (`collection:persist`, `similarity:match`, `rules:evaluate`, `decision:expire`, `investigation:run`, `notify:email`) with JSON payload structs and idempotency keys; verify producer and worker tests for duplicate delivery on each task.
- [ ] 2.12 Add OpenAPI and contract tests that assert the frozen JSON field names, enum values, header names, Redis keys and error codes match `docs/shared/api-contracts.md` and the spec deltas; verify they fail if a field, header or key is renamed.

## 3. Frontend contract implementation (after approval)

- [ ] 3.1 Implement the client module package builder matching `schema_version: 1`, raw signal groups, `X-BrowserShield-Key` from host config, stable `package_id` retry, terminal status handling and session WebSocket `session.blocked` parsing with `reason` equal to decision `reason_code`; verify unit tests for package shape, retry identity and WS frame handling.
- [ ] 3.2 Implement the dashboard API client for the frozen admin REST resources, cursor pagination, RFC 7807 error handling, `Idempotency-Key` on mutating requests reused on retries, role aware controls (mapped `org:admin` and `org:analyst`) and `WS /v1/admin/ws` event envelope with reconnect refresh; verify typecheck and build.

## 4. Verification

- [ ] 4.1 Run `task test`, `gofmt`/`golangci-lint` and `openspec validate --all` in `browser-agent-backend`; run `bunx tsc --noEmit`, `bun run build` and `openspec validate --all` in `browser-agent-fe`; record all pass with no warnings and any environment-only skips.
- [ ] 4.2 Review implemented wire shapes against `docs/shared/api-contracts.md` and update `agent_knowledge_base` TBD register (TBD-6..TBD-11 closed with this change's decision references) when archiving.

## Workflow follow-up

- Archive the OpenSpec change with `openspec archive add-api-contracts` in both repositories after implementation tasks are complete and verified.
- Keep `docs/shared/api-contracts.md` identical in both repositories until the contract is superseded by a `/v2` change.
