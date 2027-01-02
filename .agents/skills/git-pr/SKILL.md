---
name: git-pr
description: Open or update a GitHub pull request with a structured body (What / Why / Why Not / How / Impacted functionality / Proof of Validation), validated labels, impact analysis and an explicit user-approved push. Use whenever the user asks to create, open, raise, ship or update a PR, or prepare a branch for review. Never call `gh pr create` directly.
---

# git-pr

Create a review-ready PR with a consistent, evidence-backed body. **Never call `gh pr create` directly** — use `scripts/create_pr.py` in phase 7, after the user approves the preview in phase 6.

Repository conventions:

- Default base branch is `master`.
- PR titles follow Conventional Commits: `type(scope): short subject` (for example `feat(primitives): add approval card loading state`).
- Labels are optional. The repo only has GitHub default labels; never invent, auto-create or assume a label exists. If the user asks for a label, resolve it with `scripts/match_labels.py`; if unmatched, ask the user.
- There is no Jira/ticket workflow. Record the design/spec reference in the `Doc` row: an OpenSpec change (`openspec/changes/<name>`) or link path, or `N/A — see PR body for context` only when the user says there is none.
- Do not commit unrelated working-tree changes. Stop if the tree has changes you did not make for this PR.

## Workflow

### 0. Analyze the branch

Run from the repo root:

```bash
python3 .agents/skills/git-pr/scripts/analyze_branch.py --json
```

Use `base` from the result; it defaults to `origin/master` when present. If the user names another base, pass `--base <name>`.

Read the JSON and gate:

- `has_uncommitted: true` → **stop**. Show the changed paths and ask whether to commit, stash or leave out. Never sweep unrelated files into the PR.
- `commits_since_base == 0` → **stop**; there is nothing to review.
- `branch_warnings` containing `has_slash` or `has_uppercase` → warn the user, do **not** rename the branch automatically (it breaks open PRs and remotes). Record the warning for the preview.
- If `pushed_remotes` is non-empty or the branch already has an open PR, this is an update, not a new PR. Do not create a duplicate PR; push the new commits and update the existing PR body after phase 8 approval (`gh pr edit <n> --body-file ...`).

### 1. Gather context

Read the commits, `git diff <base_sha>..HEAD` and the files changed. Confirm the PR title matches the branch's main intent. If the user named an implementation doc, OpenSpec change or design link, keep it for `Doc`; otherwise ask **once**:

> Is there an implementation doc / OpenSpec change to link from the PR? Reply with the link or name, or `none`.

Wait for the answer. `none` → `N/A — see PR body for context`.

### 2. Pre-cache GPG (best effort)

```bash
bash .agents/skills/git-pr/scripts/precache_gpg.sh
```

The script exits 0 even if signing is not configured. Never let a pinentry failure block the PR.

### 3. Resolve labels (optional)

If the user requested labels, validate each against the real repo labels:

```bash
python3 .agents/skills/git-pr/scripts/match_labels.py --want "<label>" --json
```

- Repeat `--want` for each requested label.
- `matched` → use the canonical spelling.
- `unmatched` → show the candidates and ask the user; do not guess and do not create a label.
- No labels requested → skip; zero labels is the normal case here.

### 4. Push explicitly

Push only after the working tree is clean and commits are final for this preview:

```bash
git push -u <remote> <branch>
```

Always name the remote and branch. Never run a bare `git push` and never force-push unless the user explicitly asks. If the branch is already tracking, `git push <remote> <branch>` is also explicit; `-u` is harmless.

### 5. Draft the body

Run the impact analyzer against the remote base:

```bash
python3 .agents/skills/git-pr/scripts/impact.py --base origin/master
```

Paste its whole output into `## Impacted functionality`, then fill every `TODO` from the actual diff:

- Replace each `TODO` in **User-visible effect**, **How to verify** and **Risk**. Risk must be exactly `high`, `medium` or `low`.
- Keep every row the analyzer produced. Add rows for areas it missed; if a row says `UNMAPPED`, add a path rule to `.agents/skills/git-pr/scripts/impact.py` and re-run rather than leaving it.
- Replace `**Not affected:** TODO` with a comma-separated list of adjacent areas you verified are untouched.
- Keep the generated `<details><summary>Evidence: ...</summary>` block. It is exempt from the word budget, but do not add prose inside it.
- Delete no evidence lines and never leave a `TODO` or `UNMAPPED` token in the final body.

Use this exact structure (H2 sections in this order):

```markdown
**<one-line summary of the change>.**
<!-- optional 1-2 sentence context only when needed -->

| | |
|---|---|
| **Doc** | <OpenSpec change/link, or `N/A — see PR body for context`> |
| **Risk** | <high / medium / low> — <one short reason> |
| **Validated** | <one short phrase: commands run, or what is not run and why> |

## What
- <2–4 bullets: what changed in user-visible or engineering terms>

## Why
<1–3 sentences of plain prose: the problem and why this change fixes it>

## Why Not (Alternatives Considered)
| Alternative | Why not |
|---|---|
| <real alternative or "Do nothing (single viable option)"> | <why rejected> |

## How
- <2–5 bullets on technical approach and key decisions; not a file list>

## Impacted functionality
<!-- impact.py output, every TODO filled, evidence block kept -->

## Proof of Validation
| Check | Result |
|---|---|
| <command or manual check> | <pass/fail/not run + why> |

## Follow-ups
<!-- optional; omit when nothing remains -->
- <follow-up or link>
```

Section rules enforced by `check_body.py`:

- Required: `What`, `Why`, `Why Not (Alternatives Considered)`, `How`, `Impacted functionality`, `Proof of Validation`, plus the preamble metadata table with `Doc`, `Risk`, `Validated`.
- `What`, `How`, `Follow-ups` must be bullet lists.
- `Why Not`, `Impacted functionality`, `Proof of Validation` must contain tables.
- `Why` is prose, not a table or bullet constraint.
- The `Impacted functionality` header must be exactly `| Area | How | User-visible effect | How to verify | Risk |`; every row has 5 non-empty cells; `Risk` is `high`, `medium` or `low`; `**Not affected:** ...` is required.
- Word budgets: 150 visible words (all sections except Impacted functionality), 150 for Impacted functionality, 400 for non-evidence `<details>`. Tighten wording rather than deleting required evidence.

Write the draft to a temp file, e.g. `/tmp/pr-body.md` (or `$TMPDIR/pr-body.md`), and gate it:

```bash
python3 .agents/skills/git-pr/scripts/check_body.py --body-file "${TMPDIR:-/tmp}/pr-body.md"
```

Fix every `FAIL:` line and re-run until it prints no failures. The checker exits 1 on violations.

### 6. Get user approval

Show the full preview and wait for explicit approval:

- **Title**, **Base**, **Head**, **Remote**, **Labels** (or `none`), **Draft?** (yes/no)
- **Branch warnings**, if any
- **Full PR body** exactly as saved
- Whether this creates a new PR or updates an existing PR

Do not call `create_pr.py` (or push further) until the user approves. If they request edits, update the file, re-run `check_body.py`, and re-show the preview.

### 7. Create the PR

After approval:

```bash
python3 .agents/skills/git-pr/scripts/create_pr.py \
  --title "type(scope): short subject" \
  --body-file "${TMPDIR:-/tmp}/pr-body.md" \
  --base master \
  --head "<branch>" \
  --json
```

Add `--label "<label>"` only for labels approved in phase 3. Add `--draft` only when the user asked for a draft. The script re-validates labels against `gh label list` and refuses any label that does not exist.

### 8. Verify

```bash
gh pr view <number> --json url,title,baseRefName,headRefName,labels,body \
  --jq '{url,title,base:.baseRefName,head:.headRefName,labels:[.labels[].name],body_words:(.body|split(" ")|length)}'
```

Confirm the URL, title, base/head and labels (or empty labels) match the approved preview. Report the PR URL and a one-line summary of the body checks. If an existing PR was updated, use `gh pr edit <number> --body-file ...` after approval and verify with the same command.

### 9. Optional review monitoring

When the user wants to wait for CI/review feedback and the harness supports background tasks, run:

```bash
bash .agents/skills/git-pr/scripts/monitor_pr.sh <number>
```

It prints one line per state change (`MERGED`, `CLOSED`, `BEHIND`, `DIRTY`, `CHECK_FAILED`, `CHECKS_GREEN`, `NEW_THREAD`, `NEW_REVIEW`, `THREADS_TRUNCATED`) and stores its cursor under `.scratch/` (do not commit `.scratch/`). For each event: fix only failures caused by this diff, respond to review threads, and report back. Never merge or enable auto-merge without the user's explicit instruction.

## Validation commands for this repo

Use the repo's actual commands for `Proof of Validation`:

```bash
bun run build
bunx tsc --noEmit
bun run lint
openspec validate --all
```

If dependencies are not installed and a command cannot run, say so explicitly in `Validated` and `Proof of Validation` with the reason; do not claim a pass you did not observe.

## Anti-patterns

- Calling `gh pr create` directly instead of `create_pr.py`.
- Bare `git push` or force-pushing without explicit instruction.
- Inventing, creating or silently dropping labels.
- Leaving `TODO` or `UNMAPPED` in the PR body.
- Skipping or compacting the impact evidence block, or removing affected rows because the table is long.
- Saying "no alternative" in one word; explain the single-option case in the Why Not table.
- Merging or enabling auto-merge on the user's behalf.
