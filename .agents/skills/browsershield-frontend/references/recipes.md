# Production Recipes — Composing Real Screens

These are the approved patterns for turning the harness primitives into
product UI. They follow the BrowserShield invariants: the client collects
only, the server computes; sync never waits on computation; risk excludes
similarity; rule sets are immutable and versioned; platform decides, app
enforces; AI explains, never decides; device signals only. Never invent TBD
thresholds/weights/scores.

## 1. Add a route or page

1. Create `app/<route>/page.tsx` as a thin server component. Use typed route
   props (`PageProps<"/...">`) only after checking installed Next docs.
2. Render a client composition from `components/site` or a feature component.
   Keep `"use client"` at the smallest interactive boundary; do not mark a
   page client unless it needs browser APIs/state.
3. Export metadata appropriately; do not hardcode strings that belong to
   configuration.
4. Default theme is dark; test both dark and light via `ThemeSync` toggle.

## 2. Chat / investigation workspace

- Use `IceCreamHarness` as the shell reference, but replace the demo scenario
  machine with real transport via `components/site/agent-adapter.ts`
  (`HarnessAgent` + `AgentEvent`). Its local scroll math predates shadcn's
  `MessageScroller`; keep the harness pattern unless a plan explicitly
  migrates it, rather than mixing both scroll owners in one thread.
- Map real events: `thinking` → `ThinkingState`; `text-delta`/`text-done` →
  `StreamingText` (accumulate deltas, finalize citations/sources from data);
  `tool` running/done/error → `ToolChips`; `approval` → `ApprovalCard` with
  `respond` callback wired to the backend decision endpoint; structured
  `records`/`diff` → `RecordsTable`/`DiffTable`; `error` → accessible inline
  error with retry; `done` → stop streaming/loading indicators.
- Honor `AbortSignal` (`signal`) on unmount/new prompt; cancel streams,
  remove listeners, clear intervals/observers.
- Do not let the client compute risk scores or decide enforcement. Display
  server-provided decisions, scores, reasons, and AI explanations. Never
  auto-approve an approval card or imply AI made the decision.
- Keep streaming accessible: live region announcements polite, stop/retry
  controls keyboard reachable, reduced-motion skips typewriter.

## 3. Tables, lists, and selection

- Use `RecordsTable` for structured inventory/record datasets, `DiffTable`
  for change review, `FilterTable` for status lists, `TaskRows` for job/task
  progress, `SearchList` for command/search pickers, `SelectionActions` for
  selected-text actions, and `ContextCards` for source/context previews.
- Map API DTOs to primitive props at a thin feature boundary; keep primitive
  contracts stable. Generate `key`s from stable server ids, never array index.
- For large datasets add pagination/windowing and server-side filtering;
  don't rely on demo auto-calc, demo sorting, or simulated timers.
- Selection actions must have real handlers and disabled/loading states;
  destructive actions require confirmation via shadcn `AlertDialog`.
- Tables: numeric cells `tabular-nums`; truncate long values with accessible
  title/full value; keep row keyboard interaction consistent with existing
  primitives (Enter/Space toggles, visible focus).

## 4. Settings and forms

- Use `components/ui` form primitives (`Field`, `Input`, `Textarea`, `Select`,
  `Checkbox`, `RadioGroup`, `Slider`, `Switch` from ui, `Label`) or brand
  `Switch`/`SegmentedControl`/`Button` where the design calls for them.
  Use `render={<.../>}` (never `asChild`) with ui-sdk components.
- Labels are explicit; errors are programmatically associated
  (`aria-describedby`, `aria-invalid`), focus moves to first invalid field on
  submit, server errors shown near the action with retry.
- Controlled inputs with validation; sanitize/trim where appropriate; never
  trust client validation for domain rules.
- Toggles/segments update from server response or optimistic state with
  rollback + announcement.

## 5. Loading, empty, error, and permission states

Every async surface needs explicit states:

- **Initial load**: shadcn `Skeleton`/`Spinner` or `LoadingState` with
  `role="status"` and meaningful label. No layout shift; reserve space.
- **Empty**: shadcn `Empty`/custom empty using tokens; one primary action
  (`Button`) and honest copy. No fake demo suggestions in product.
- **Streaming/partial**: `StreamingText`/`Shimmer`/`ProgressRing` showing real
  state; keep last good content visible where appropriate.
- **Error**: inline `Alert`/error text with retry, accessible live region;
  surface server-provided error codes/messages without leaking internals.
- **Permission denied / offline**: explicit state with next step; never show
  a success-looking fallback or silently disable without explanation.
- **Disabled**: real disabled state + reason accessible (`aria-describedby`
  or helper text); no dead buttons.

## 6. Theme, motion, sound

- Tokens only: `bg-page`/`bg-canvas`/`bg-surface`/`bg-inset`, `text-ink*`,
  `border-line*`, `bg-accent`/tints, `shadow-*`, `rounded-*`. No raw hex or
  Tailwind palette colors (`bg-white`, `text-gray-*`, `bg-blue-*`). Exceptions
  exist only inside legacy generated ui; do not add new ones.
- Both themes: add tokens in `:root` and `.dark`; verify contrast ≥ 4.5:1 body
  text and 3:1 large text/UI boundaries.
- Motion: use existing easing tokens and keyframes; wrap animations in
  `prefers-reduced-motion` handling (CSS global + JS checks for timers/
  typewriter). No autoplay/parallax loops in product unless user-controlled.
- Sound: use `data-sound` attributes and `InteractionSounds`; never play sound
  without the user's enabled setting (`bui-sounds`) and skip on silent marked
  regions (`data-sound-silent`).

## 7. Design-system change or new component

1. Confirm no existing atom/primitive/ui component covers the need; search
   across all four layers and hooks/lib.
2. If it is a new brand primitive: add to `components/atoms`, use CVA + `cn`,
   semantic tokens, forward relevant props/`className`, include a focused demo
   state in `/harness` if it is showcaseable.
3. If it is a domain composition: add to `components/primitives` following the
   default-export + exported prop types convention, demo fixture isolated from
   product wiring, keyboard + reduced-motion support, and composition of
   atoms/GlideMenu/ui.
4. If it is a shadcn primitive gap: prefer wrapping existing ui-sdk primitives
   or regenerate via `shadcn` skill; do not hand-edit generated files in a
   feature PR without design-system approval.
5. Add tokens to `app/globals.css` in all required blocks; never create a
   parallel CSS file.
6. Update `openspec/` specs for behaviour changes before code, and validate
   with `openspec validate --all`.

## 8. BrowserShield-specific screens

- Fingerprint collection UI: client **collects device signals only** and
  submits them; displays server-computed digests/scores/decisions. Never
  compute fingerprints, entropy, similarity, or risk in the browser.
- Rule/rule-set UI: rule sets are immutable and versioned — present versions
  read-only or as new versions; edits create new versions, never mutate.
- Risk/decision views: display risk without similarity and show server
  reasons; AI investigation/explanations are advisory text, never the deciding
  control.
- Approval/action surfaces: platform decides, app enforces; actions call
  backend endpoints and reflect authoritative response.
- Sync path: UI must not block the sync reply on computation. Do not add
  client-side waits for server analysis to finish before acknowledging a
  collection sync.
- TBD thresholds/weights: render from backend/config values or show an
  explicit unresolved state; never invent numbers.

## 9. PR and verification workflow

- Run `bun run build`, `bunx tsc --noEmit`, `bun run lint`,
  `openspec validate --all` (install dependencies first with `bun install`).
- For UI changes, exercise the route: both themes, keyboard-only flow, narrow
  viewport, reduced-motion emulation, console/network errors.
- Create/update PRs through the `git-pr` skill only; no direct `gh pr create`.
  Include real validation evidence and honest gaps.
