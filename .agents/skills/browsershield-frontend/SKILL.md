---
name: browsershield-frontend
description: Mandatory first-read skill for every prompt that touches the browser-agent-fe repository — building, changing, reviewing, or testing pages, components, styles, hooks, design tokens, or frontend specs. Encodes the production design system, component layers (shadcn/ui-sdk -> atoms -> primitives -> site harness), accessibility, React/Next 16 conventions, BrowserShield invariants, and verification gates. Load this before any other skill whenever work touches this repo.
---

# BrowserShield Frontend

This is the house standard for every change in `browser-agent-fe`.
Load it first, before `frontend-design`, `shadcn`,
`web-design-guidelines`, `vercel-react-best-practices`,
`vercel-composition-patterns`, or any other skill. Those skills may add
detail, but where they disagree with this document or the repository
code, this document and the code win.

## Read before editing

1. `AGENTS.md` — repository layout, OpenSpec rules, verification commands.
2. `openspec/config.yaml` — BrowserShield invariants. Never invent TBD
   thresholds, weights, or scores; flag them instead.
3. `docs/shared/api-contracts.md` — frozen v1 contract when the UI reads or
   sends API data.
4. `node_modules/next/dist/docs/` — the installed Next.js version has
   breaking changes. Read the relevant guide before writing App Router
   code. Run `bun install` if `node_modules` is absent.
5. The matching reference in this skill:
   - Tokens, CSS, theme, motion: `references/design-system.md`
   - Component catalog and APIs: `references/components.md`
   - Production recipes: `references/recipes.md`
   - Pre-merge gate: `references/quality-checklist.md`

## Non-negotiables

- **Use the layers in order.** `components/ui` (generated
  shadcn/ui-sdk primitives) -> `components/atoms` (brand primitives) ->
  `components/primitives` (domain compositions) -> `components/site`
  (app compositions such as `IceCreamHarness`). Never build raw markup
  when an existing layer already expresses the need. Never edit
  generated `components/ui/*` imports or visual language casually.
- **Tokens only.** Use semantic Tailwind tokens and CSS variables from
  `app/globals.css` (`bg-surface`, `text-ink-2`, `border-line`,
  `shadow-card`, `rounded-card`, etc.). No raw hex, `bg-white`,
  `text-gray-500`, arbitrary colors, or manual `dark:` color swaps unless
  the token is missing and you add it to both `:root` and `.dark`.
- **Dark is the default.** Every new surface must render in both themes.
  Check `:root` and `.dark` token coverage; do not assume light.
- **Client boundary is explicit.** Add `"use client"` only to files that
  use state, effects, refs, event handlers, portals, or browser APIs. Keep
  pages and shells server-rendered where possible; isolate interactive
  islands. Follow `components.json` (`rsc: true`).
- **Compose, don't fork.** Reuse atoms/primitives/shadcn components and
  wrap them with clear props and `className` passthrough. Do not copy a
  demo primitive into a page to tweak one detail; parameterize it or
  compose it.
- **Demo data is fixture data.** Primitives ship with mock data for
  showcase. In production, every visible field, status, action, and
  callback comes from props/state/API. Remove hard-coded names, fake
  percentages, dead buttons, and simulated timers from product paths.
- **Accessibility is part of done.** Keyboard operation, visible focus,
  accessible names, `aria-*` state, reduced motion, and no hover-only
  affordances. Follow existing primitive patterns (`role`, `aria-live`,
  `aria-expanded`, `aria-selected`, `role="dialog"`).
- **Performance is part of done.** Respect React Compiler conventions:
  no manual memoization unless measured, no mutating props/state, stable
  keys, cleanup intervals/observers/abort controllers. Avoid layout
  thrash; use `content-visibility`/windowing for long lists. Do not add
  dependencies if an existing primitive covers it.
- **Next 16 reality.** Read the installed docs before using params,
  searchParams, `LayoutProps`/`PageProps`, caching, prefetching, or route
  handlers. `next.config.ts` enables `cacheComponents`,
  `partialPrefetching`, and `reactCompiler`. No `useSearchParams` without
  the appropriate Suspense boundary.
- **Changes follow the workflow.** Behaviour changes start with an
  OpenSpec proposal under `openspec/` and wait for approval before code.
  Specs and skills live in this repo. Validation and PRs follow
  `AGENTS.md`; PR creation uses the `git-pr` skill, never raw
  `gh pr create`.
- **BrowserShield domain law.** The client collects only; the server
  computes. The sync reply never waits on computation. Risk excludes
  similarity. Rule sets are immutable and versioned. The platform decides,
  the app enforces. AI explains, never decides. Device signals only. Do
  not move computation, decisions, or enforcement into the browser UI.

## Where code goes

| Need | Use |
| --- | --- |
| Brand button, pill, chip, switch | `components/atoms/*` (`Button`, `StatusPill`, `Chip`, `Switch`, ...) |
| Generic accessible UI primitive | `components/ui/*` (shadcn/ui-sdk) |
| Agent screen, chat composer, approvals, code/diff, tables, insights, streaming, tool steps, loading, sidebar, prompt bar | `components/primitives/*` |
| Full harness shell / scenario orchestration | `components/site/IceCreamHarness.tsx` |
| Transport -> UI event mapping | `components/site/agent-adapter.ts` (extend; it is a stub) |
| Theme switching | `components/site/ThemeSync.tsx` + `.dark` tokens |
| Click sound cues | `components/site/InteractionSounds.tsx` + `data-sound*` |
| Shared helpers | `lib/`, `hooks/` |
| Route | `app/**/page.tsx` (thin server component; render site/feature composition) |

File naming: PascalCase for `atoms`, `primitives`, `site`; kebab-case
for `ui`, `hooks`, `lib`. Do not create `components/agents` or other
parallel layers without a spec.

## Import and style conventions

- Hand-written files (`atoms`, `primitives`, `site`, `app`): double
  quotes, semicolons, 2 spaces, `cn` from `@/lib/utils`, `@/` alias.
- Generated `components/ui/*`: follow the existing ui-sdk style (`cn`
  from `"cn"`, no semicolons). Prefer regenerating over reformatting.
- Use `cn()` for conditional classes. No template-literal class
  concatenation.
- Tailwind v4 utilities and the tokens in `@theme inline`. Use
  `size-*` for square elements, `gap-*` instead of space utilities,
  `rounded-chip/control/card/window/full`, `shadow-hairline/btn/card/raised/overlay`.
- Typography: `font-sans` (Inter) and `font-mono` (JetBrains Mono).
  Headings use `text-wrap: balance`; body paragraphs `text-wrap: pretty`
  (already global). Use tabular numerals for numeric table columns.
- Respect the 8px-ish rhythm and existing primitive spacing utilities
  (`.primitive-card-pad`, `.primitive-card-bar`, `.primitive-card-footer`,
  `.primitive-table-cell`, `.primitive-icon-button`).
- Animations: use the strong curves (`ease-out-strong`,
  `ease-in-out-strong`, `ease-link`) and existing keyframes/classes
  (`shimmer-text`, `fade-up`, `fade-in`, `pop-in`, `stream-caret`,
  `records-pulse`). Honor `prefers-reduced-motion` and skip typewriter /
  parallax / autoplay under reduced motion.

## Working method for every task

1. **Ground the task.** Identify the route/component entry point, read the
   implementation and its props end to end, and check `openspec/` plus
   `docs/shared/` for the expected contract.
2. **Search for reuse.** Check `components/atoms`, `components/ui`,
   `components/primitives`, `components/site`, `hooks/`, and `lib/`
   before adding new code. Check sibling components for the pattern.
3. **If behaviour changes, write the spec first.** Use OpenSpec under
   `openspec/` and wait for approval. Do not silently change domain
   semantics.
4. **Implement the smallest coherent change.** Keep server/client
   boundaries, preserve public props, forward `className` and relevant
   HTML/data attributes, and keep demo variants behind props.
5. **Wire real states.** Loading, empty, error, streaming, partial,
   disabled, permission-denied, and offline/reconnect states where the
   contract requires them. Never show a fake success state.
6. **Verify.** Add or update tests where the repo has a test setup; run
   `bunx tsc --noEmit`, `bun run lint`, `bun run build`, and
   `openspec validate --all`. Exercise the UI in the browser if a dev
   server is runnable; check console errors, keyboard flow, both themes,
   and narrow viewport.
7. **Report.** State files changed, what was verified, and anything not
   verified. Create/update PRs only through the `git-pr` skill.

## Red flags — stop and fix before finishing

- Raw colors, arbitrary values, or missing `.dark` counterpart.
- Unqualified `border`/`bg-background` where `border-line`/`bg-page` is
  required, or `asChild` passed to a `components/ui` component.
- A new component duplicating an atom/primitive/shadcn component.
- `"use client"` spread across an entire route when an island would do.
- Mock data, lorem ipsum, fake latency, dead controls, or `TODO` copy in
  product UI.
- Missing accessible name, keyboard handling, focus restoration, or
  reduced-motion handling.
- Domain computation, scoring, enforcement, or AI decision logic in the
  client.
- Invented thresholds/weights not present in `openspec/` or
  `docs/shared/api-contracts.md`.
- Skipped validation or a PR that bypasses the `git-pr` skill.
