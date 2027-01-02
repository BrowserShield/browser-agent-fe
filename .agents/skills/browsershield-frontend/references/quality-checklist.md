# Quality Checklist — Pre-Merge Gate

Use this before claiming a frontend task done and before creating a PR. Mark
each item pass/fail/not-applicable; fix failures or state honestly why not.

## 1. Repository process

- [ ] Loaded `browsershield-frontend` first; checked `AGENTS.md`,
      `openspec/config.yaml`, and `docs/shared/api-contracts.md` where
      relevant.
- [ ] For behaviour changes: OpenSpec under `openspec/` updated and approved
      before implementation; `openspec validate --all` passes. (Pure
      docs/skills/typo changes may skip proposal only if no contract
      changes.)
- [ ] Read installed Next 16 docs in `node_modules/next/dist/docs/` before
      touching App Router APIs/cache/params/config.
- [ ] No dependency added where an existing primitive/helper covers it.
- [ ] PR created/updated via `git-pr` skill, not raw `gh pr create`.

## 2. Design system and tokens

- [ ] Reused existing layers in order: ui (shadcn) → atoms → primitives →
      site. No duplicated component or one-off fork of a primitive.
- [ ] All colors/surfaces/shadows/radii use semantic tokens from
      `app/globals.css`; no raw hex/rgb/hsl/palette classes.
- [ ] Any new token added to `:root`, `.dark`, and `@theme inline` as
      needed; no second global stylesheet.
- [ ] Verified both dark (default) and light themes, including popovers,
      borders, focus rings, charts, and disabled states.
- [ ] Typography uses Inter/JetBrains Mono; numeric tables use tabular nums;
      spacing matches primitive helpers/rhythm.
- [ ] `cn()` used for conditional classes; no class concatenation.
- [ ] Generated `components/ui/*` not casually modified; if regenerated,
      changes reviewed against ui-sdk-vega patterns.

## 3. Component contracts

- [ ] New/changed component follows layer conventions: naming, imports
      (`@/lib/utils` in hand-written files, `"cn"` in generated ui), client
      boundary, `className` pass-through, data attributes preserved.
- [ ] Existing public prop types/defaults preserved unless breaking change
      is explicitly specified in OpenSpec.
- [ ] `"use client"` only where needed; server components kept server-side;
      hooks don't cross boundaries incorrectly; React Compiler rules
      respected (no unnecessary manual memo, no prop/state mutation, stable
      keys, effect cleanup including observers/intervals/abort).
- [ ] Demo/showcase data and simulated timers are not wired into production
      paths; all visible content/actions/statuses come from real props/state/
      API; no dead controls, fake success, lorem ipsum, or TODO copy.
- [ ] Agent UI events map through the documented adapter types
      (`ThinkingState`, `StreamingText`, `ToolChips`, `ApprovalCard`, etc.);
      cancellation (`AbortSignal`) and error/done paths handled.

## 4. Accessibility

- [ ] Semantic elements (button, a, table, headings) and correct ARIA roles
      preserved; accessible names on icon-only controls.
- [ ] Full keyboard operation: Tab order visible and logical; Enter/Space/
      Arrow/Escape work where expected; focus visible (`focus-visible` token)
      and focus restored after dialogs/popovers/menus.
- [ ] State communicated with text/icon + color, not color alone;
      `aria-selected`, `aria-expanded`, `aria-pressed`, `aria-invalid`,
      `aria-describedby`, `role="status"`, `aria-live` used consistently.
- [ ] Popups/dialogs/tooltips have Escape/outside handling and scroll lock
      where applicable; no keyboard traps; portal/in-place popover layers
      remain reachable.
- [ ] Reduced motion respected (CSS media query and JS checks for timers,
      typewriter, animated transitions); no flashing/seizure risk.
- [ ] Touch targets adequate; hover-only affordances duplicated on focus/
      touch; contrast checked in both themes.

## 5. Visual and responsive

- [ ] Matches harness visual language: surfaces, hairlines, pill buttons,
      tight radii scale, restrained shadows, strong easings.
- [ ] Works at narrow mobile/tablet/desktop widths (sidebar collapse,
      workspace panes, tables scroll/wrap without clipping, composer stays
      usable).
- [ ] Loading/empty/error/partial/disabled/offline states present where the
      contract requires; layout stable (no surprising shift).
- [ ] Long text, long values, empty collections, large/live streams behave
      (truncation with accessible full value, scroll pinning, windowing).

## 6. BrowserShield domain invariants

- [ ] Client collects device signals only; no fingerprint/entropy/risk/
      similarity computation in the browser.
- [ ] Sync reply UI never waits on computation.
- [ ] Risk excludes similarity where surfaced; server values displayed as-is.
- [ ] Rule sets are immutable and versioned in UI/actions.
- [ ] Platform decides; app enforces. AI explanations never decide or
      auto-apply; approvals require explicit human action.
- [ ] No invented thresholds, weights, scores, or TBD values; unresolved
      values flagged/surfaced honestly.
- [ ] Frozen v1 API contracts in `docs/shared/api-contracts.md` respected.

## 7. Verification evidence

Run from repo root (install deps first if needed: `bun install`):

```bash
bun run build
bunx tsc --noEmit
bun run lint
openspec validate --all
```

- [ ] All commands pass with output recorded; if any cannot run (e.g.
      dependencies unavailable), state exactly why and what remains
      unverified.
- [ ] Manual/browser check when runnable: primary flow, both themes,
      keyboard path, narrow viewport, console/network errors, reduced
      motion, streaming/cancel/error where relevant.
- [ ] PR body includes real validation commands/results and impacted
      functionality; no TODO/UNMAPPED rows; labels (if any) exist in repo.
