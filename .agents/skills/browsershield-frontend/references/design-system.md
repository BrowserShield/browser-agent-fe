# Design System — Tokens, CSS, Theme, Motion

Source of truth: `app/globals.css` (Tailwind v4, shadcn tokens merged
with the Beautiful UI token set). `app/layout.tsx` loads Inter and
JetBrains Mono via `next/font` and sets the pre-paint theme script.

## CSS structure

1. `@layer ui-sdk;` must stay first, before imports. UI SDK runtime
   styles rely on being the lowest-priority layer.
2. Imports: `tailwindcss`, `tw-animate-css`, `shadcn/tailwind.css`,
   `shadow-plugin/unprefixed`.
3. `@custom-variant dark (&:where(.dark, .dark *));`
4. `@theme inline` maps CSS variables to Tailwind theme tokens
   (`--color-*`, `--font-*`, `--radius-*`, `--shadow-*`, `--ease-*`).
5. `:root` and `.dark` define the actual OKLCH values.
6. Base CSS, interface hygiene, component-specific blocks, keyframes.

Do not create a second global CSS file. Add tokens/variants in
`app/globals.css`. Every new token gets values in both `:root` and
`.dark` and is mapped in `@theme inline` when used as a Tailwind class.

## Color tokens

### Semantic app surfaces and ink (preferred for product UI)

| Token | Tailwind examples | Use |
| --- | --- | --- |
| `--page` | `bg-page` | Outermost page background (striped pattern sits on body) |
| `--canvas` | `bg-canvas` | Harness shell / workspace backdrop |
| `--surface` | `bg-surface` | Cards, panels, elevated controls |
| `--inset` | `bg-inset` | Recessed fields, neutral pills, inert areas |
| `--hover` / `--hover-2` | `bg-hover` / `bg-hover-2` | Hover states, ghost fills |
| `--ink` | `text-ink` | Primary text |
| `--ink-2` | `text-ink-2` | Secondary text |
| `--ink-3` | `text-ink-3` | Muted/tertiary text, icons |
| `--line` | `border-line` | Hairline borders |
| `--line-strong` | `border-line-strong` | Stronger separators |
| `--line-soft` | `border-line-soft` | Faint separators |
| `--field` | `bg-field` | Input fields |
| `--accent` | `bg-accent`, `text-accent` | Brand blue actions/links |
| `--accent-ink` | `text-accent-ink` | Accent text on tint |
| `--accent-tint` | `bg-accent-tint` | Selected/active tint |
| `--green` / `--green-tint` | `text-green`, `bg-green-tint` | Success |
| `--orange` / `--orange-tint` | `text-orange`, `bg-orange-tint` | Warning/attention |
| `--red` / `--red-tint` | `text-red`, `bg-red-tint` | Error/destructive |

Other surfaces: `--stripe`, `--stripe-bg` (body pattern),
`--grid-line` (grid overlays), `--tooltip-bg/fg/muted/border`.

### shadcn compatibility tokens

Both sets exist. `components/ui/*` is generated against shadcn names
(`background`, `foreground`, `card`, `popover`, `primary`, `secondary`,
`muted`, `accent-foreground`, `destructive`, `border`, `input`, `ring`,
`sidebar-*`, `chart-*`, `radius`). Note `--accent` was taken by the
Beautiful UI blue scale while shadcn's `accent` is referenced through
`accent-foreground` etc. Do not rename either set. Prefer the app tokens
above for new custom UI; use shadcn token classes inside `components/ui`.

Resolution traps to verify before using a class:

- `bg-accent` is the Beautiful UI **blue**, not shadcn's muted accent.
  `text-accent-foreground` still maps to shadcn, so generated ui selection
  rows using both render blue-tinted. Use `bg-accent-tint`/`text-accent-ink`
  explicitly or shadcn `bg-muted`/`text-foreground`; do not rename tokens.
- `* { @apply border-border outline-ring/50 }` is a base rule, so an
  unqualified `border` uses shadcn's neutral `--border`. Hand-written UI
  must use `border-line`, `border-line-strong`, or `border-line-soft`.
- The unlayered `body` rule paints the stripe and `--ink` over layered
  `bg-background`; `bg-background` is **not** the page surface. Use
  `bg-page` or `bg-canvas`.
- There is no z-index token scale. UI SDK popups render in place/top layer;
  existing overlays use z-50 and `AgentScreen` uses `z-[100]`. Do not add
  arbitrary `z-*` values to patch stacking.

## Radii

| Token | Value | Use |
| --- | --- | --- |
| `--radius-chip` | 6px | Chips, tags, tiny boxes (`rounded-chip`) |
| `--radius-control` | 8px | Inputs, icon buttons, controls (`rounded-control`) |
| `--radius-card` | 10px | Cards, popovers, panels (`rounded-card`) |
| `--radius-window` | 14px | Windows, sheets, large overlays (`rounded-window`) |
| `rounded-full` | 999px | Pills, buttons (canonical `Button`), chips-as-pills |

Avoid arbitrary `rounded-[Npx]` except inside generated ui primitives.

## Shadows and borders

- `shadow-hairline`: 1px ring via `--line` (dense rows, subtle surfaces)
- `shadow-btn`: hairline + xs layer (buttons, chips, controls)
- `shadow-inset-field`: inset shadow for fields
- `shadow-card`: hairline + sm layer (cards)
- `shadow-raised`: hairline + md layer (menus, raised panels)
- `shadow-overlay`: hairline + lg layer (dialogs, sheets, popovers)

Use borders (`border-line`, `divide-line`) for table/grid structure and
shadows for floating layers. Avoid both heavy borders and heavy shadows.

## Typography

- Sans: Inter (`--font-inter`, `font-sans`, `font-heading`).
- Mono: JetBrains Mono (`--font-mono`, `font-mono`). Use for code,
  identifiers, keycaps, chips (`Chip` uses `<code>`), numeric metadata.
- Base body: 14px, line-height 1.5, letter-spacing -0.01em,
  `font-feature-settings: "cv11", "ss01"`.
- Headings balance; paragraphs pretty. Use existing sizes from
  primitives (12/13px dense UI, 14px body, 16px section titles).
- Use `tabular-nums` for aligned numbers, amounts, counts, timers.

## Spacing utilities

Shared optical spacing from `globals.css`:

- `.primitive-card-pad` = 12px
- `.primitive-card-bar` = 10px 12px
- `.primitive-card-footer` = 10px
- `.primitive-table-cell` = 10px 12px
- `.primitive-icon-button` = 28x28, `--radius-control`

Use these in primitives/cards instead of hand-tuned 10/12/14px values.
Use `gap-*` for stacks; do not use `space-x/y-*`.

## Motion

Global easing tokens:

- `--ease-out-strong: cubic-bezier(0.23, 1, 0.32, 1)` — enter/expand
- `--ease-in-out-strong: cubic-bezier(0.77, 0, 0.175, 1)` — move/morph
- `--ease-link: cubic-bezier(0.16, 1, 0.3, 1)` — link underline

Shared keyframes/classes in `app/globals.css`:

- `shimmer-text` (via `Shimmer`, ThinkingState connectors)
- `fade-up`, `fade-in`, `pop-in`
- `spin`, `pixel-on`, `eq-bounce`, `caret-blink`, `records-pulse`
- `.home-reveal` — staggered home cards with `--reveal-*` custom props
- `.animated-underline` — link underline sweep
- `.stream-caret`, `.stream-tail` — typewriter cursor/fade
- `.records-*`, `.sidebar-*`, `.filter-status-*`, `.insight-chart-*`,
  `.agent-cursor`

Rules:

- Motion should explain state (enter/exit, streaming, progress), not
  decorate idle surfaces.
- Honor `prefers-reduced-motion: reduce`. The global stylesheet disables
  most animations, but JS-driven motion (typewriter `StreamText`,
  `StreamingText`, timers, `ApprovalCard`/`PromptBar` checks) must also
  check `matchMedia` or accept reduced behavior. Disable non-essential
  autoplay loops under reduced motion.
- No layout-affecting animation on large lists; prefer transform/opacity.
- Theme switches add `.theme-switching` to freeze transitions in one
  repaint. Do not remove that mechanism.

## Dark/light and theme switching

- Default is dark: `app/layout.tsx` applies `.dark` before paint unless
  `localStorage["bui-theme"] === "light"`.
- `ThemeSync` listens for storage/theme changes; `InteractionSounds`
  handles delegated click cues and respects `localStorage["bui-sounds"]`.
- All colors, shadows, charts, and transparent mixes must work in both
  themes. Test both.
- Use `color-mix(in oklch, var(...) ...)` for derived translucency rather
  than adding new hard-coded alpha colors.

## Interface hygiene already global

- `:focus-visible` = 2px accent outline, 2px offset. Inputs/textarea/
  select/contenteditable suppress outline because fields use their own
  focus treatment — keep that intentional and visible.
- Touch hover neutralization, cursor pointer restoration for enabled
  controls, selection color, scrollbar hiding utilities
  (`.component-nav-scroll`), `.primitive-showcase` touch rules and
  `touch-action: pan-y` on chart stages.
- Striped page body: `body` paints a fixed diagonal stripe on
  `--stripe-bg`; pages sit on `bg-page` / `bg-canvas`.

## z-index and UI SDK popups

UI SDK popups (menus, popovers, selects, tooltips, dialogs, drawers)
render in place and use top layer (`popover` attribute or `<dialog>`).
Do not add manual `z-50` to fix stacking. Do not assume portaling.
Ancestor child selectors can hit open popups; exclude `[popover]` with
`:where()` as `components/ui/field.tsx` does. For custom fixed popovers
(such as RecordsTable `[data-recpop]`, ToolChips `[data-diffchip]`) follow
the existing primitive's positioning/portal-free patterns.

## Responsive/breakpoints

Tailwind defaults. Harness uses a two-column workspace with a 360–400px
right pane, `lg` split, mobile stacked shell. Sidebar collapses 224px
<-> 52px at `xl`/container width via `--sidebar-*` vars and
`data-sidebar-collapsed`. Support narrow widths without horizontal page
scroll; tables/charts scroll inside their own containers.

## CSS editing rules

- Preserve the `@layer ui-sdk;` ordering and existing merged token blocks.
- Keep `:root` and `.dark` in sync when adding tokens.
- Prefer Tailwind utility classes and existing component CSS classes
  over new bespoke CSS. Add component CSS only when selectors/pseudo
  states/animations cannot be expressed cleanly in Tailwind.
- Use `color-mix`, `oklch`, and vars; no raw hex except where already
  present in component contracts (e.g. monogram fallback).
- Document why a non-obvious rule exists; no narrative comments.
