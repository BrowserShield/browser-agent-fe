#!/usr/bin/env python3
"""Impact skeleton for a branch: which product functionality its diff touches.

    python .agents/skills/git-pr/scripts/impact.py [repo-dir] [--base origin/master] [--head HEAD] [--json]

Prints the Markdown skeleton that git-pr turns into the PR body's
"## Impacted functionality" section:

  1. every changed file, mapped to a functional area by the path rules below;
  2. the *dependents* of each changed source module (files on the base that import
     it), also mapped, because a shared module's blast radius is where it is used,
     not where it lives;
  3. a per-area table with "user-visible effect", "how to verify" and "risk" left
     as TODO for the author to fill from the diff.

The rules are deliberately coarse. They name the product function a user,
reviewer or QA person would recognise. An UNMAPPED row means a rule is missing:
add one here.
"""

from __future__ import annotations

import argparse
import json
import posixpath
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

TESTS = "Tests only (no runtime effect)"
DOCS = "Docs & specs only (no runtime effect)"
TOOLING = "Developer tooling & agent skills (no runtime effect)"
LOCAL = "Local dev stack (no deployed effect)"
NON_RUNTIME = (TOOLING, TESTS, DOCS, LOCAL)

# (path regex, functional area). First match wins, so specific rules go first.
RULES: list[tuple[str, str]] = [
    (r"^\.agents/|^\.github/|^\.gitignore$|^biome\.json$", TOOLING),
    (r"(^|/)(tests?|__tests__)/|\.(test|spec)\.[jt]sx?$", TESTS),
    (r"\.(md|MD)$|^docs/|^openspec/", DOCS),
    (r"^(scripts|tools)/", LOCAL),
    (r"^app/globals\.css$", "Design system: tokens, global styles & animations"),
    (r"^app/layout\.tsx$", "App shell & providers (layout, fonts, theme, sound)"),
    (r"^app/harness/", "Harness showcase page (/harness)"),
    (r"^app/page\.tsx$", "Home page (/)"),
    (r"^app/", "Next.js app routes & pages"),
    (r"^components/atoms/", "Design system atoms (buttons, chips, pills, inputs)"),
    (r"^components/primitives/", "Agent UI primitives (chat, approvals, tables, charts, traces)"),
    (r"^components/site/IceCreamHarness\.tsx$", "Demo chat harness & scenario shell"),
    (r"^components/site/agent-adapter\.ts$", "Agent event adapter contract"),
    (r"^components/site/(ThemeSync|InteractionSounds)\.tsx$", "Theme & interaction sound wiring"),
    (r"^components/site/", "Site-level UI integration"),
    (r"^components/ui/", "shadcn/ui base components"),
    (r"^hooks/", "Shared React hooks"),
    (r"^lib/highlighter\.tsx$|^hooks/use-highlighted-code\.ts$", "Code syntax highlighting"),
    (r"^lib/", "Shared utilities"),
    (r"^public/", "Static assets"),
    (r"^next\.config\.ts$|^package\.json$|^bun\.lockb?$|^postcss\.config\.mjs$", "App build, dependencies & config"),
]

UNMAPPED = "UNMAPPED — add a rule in .agents/skills/git-pr/scripts/impact.py"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout


def classify(path: str) -> str:
    for pattern, area in RULES:
        if re.search(pattern, path):
            return area
    return UNMAPPED


PY_EXT = (".py",)
TS_EXT = (".ts", ".tsx", ".js", ".jsx")
GO_EXT = (".go",)
PY_IMPORT = re.compile(
    r"^\s*(?:from\s+(\.*)([\w.]*)\s+import\s+(.*)|import\s+([\w.,\s]+))"
)
TS_SPEC = re.compile(r"""(?:from|import|import\(|require\()\s*['"]([^'"]+)['"]""")
TS_ALIASES = {"@/": ""}  # tsconfig paths: @/* -> repo root
GO_IMPORT = re.compile(r'"([^"]+)"')
GO_MODULE = "backend"


def module_names(path: str) -> list[str]:
    """Dotted names a Python file is importable as: from after the last `src/`, plus
    every shorter suffix with at least two parts (bare `config` would match the world)."""
    parts = list(Path(path).with_suffix("").parts)
    if "src" in parts:
        parts = parts[len(parts) - parts[::-1].index("src") :]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return [".".join(parts[i:]) for i in range(len(parts) - 1)] or [".".join(parts)]


def py_imports(importer: str, line: str) -> list[str]:
    """Repo paths (no extension) a Python import line can resolve to."""
    match = PY_IMPORT.match(line.split("#", 1)[0])
    if not match:
        return []
    dots, mod, names, plain = match.groups()
    if plain:
        return [
            name.strip().split(" as ")[0].replace(".", "/") for name in plain.split(",")
        ]
    names = [name.strip().split(" as ")[0] for name in names.strip("() \\").split(",")]
    if dots:
        pkg = Path(importer).parent
        for _ in range(len(dots) - 1):
            pkg = pkg.parent
        root = (pkg / mod.replace(".", "/")).as_posix() if mod else pkg.as_posix()
    else:
        root = mod.replace(".", "/")
    return [root] + [f"{root}/{name}" for name in names if name and name != "*"]


def ts_imports(importer: str, line: str) -> list[str]:
    out = []
    for spec in TS_SPEC.findall(line):
        for alias, target in TS_ALIASES.items():
            if spec.startswith(alias):
                spec = target + spec[len(alias) :]
                break
        else:
            if not spec.startswith("."):
                continue
            spec = posixpath.normpath(posixpath.join(posixpath.dirname(importer), spec))
        out.append(re.sub(r"\.(tsx?|jsx?)$", "", spec))
    return out


def go_imports(line: str) -> list[str]:
    return [m for m in GO_IMPORT.findall(line) if m.startswith(GO_MODULE + "/")]


def resolves_to(target: str, imported: list[str]) -> bool:
    if target.endswith(PY_EXT):
        names = module_names(target)
        if "src" in Path(target).parts:
            names = names[:1]
        paths = {name.replace(".", "/") for name in names}
        return any(
            imp == path or imp.endswith("/" + path)
            for imp in imported
            for path in paths
        )
    if target.endswith(GO_EXT):
        target_dir = posixpath.dirname(target)
        return target_dir in imported
    stem = re.sub(r"\.(tsx?|jsx?)$", "", target)
    keys = {stem, stem[: -len("/index")]} if stem.endswith("/index") else {stem}
    return any(imp in keys for imp in imported)


def grep(repo: Path, base: str, pat: str, globs: list[str]):
    """(path, line) for every match of `pat` on `base`; git grep exit 1 = no match."""
    try:
        hits = git(repo, "grep", "-n", "-E", pat, base, "--", *globs)
    except subprocess.CalledProcessError:
        return []
    out = []
    for hit in hits.splitlines():
        _, path, lineno, line = hit.split(":", 3)  # <rev>:<path>:<lineno>:<content>
        out.append((path, line))
    return out


def dependents(repo: Path, base: str, path: str, changed: set[str]) -> list[str]:
    """Files on `base` whose import lines resolve to `path`."""
    target = Path(path)
    stem = target.parent.name if target.stem in ("__init__", "index") else target.stem
    if target.suffix in PY_EXT:
        globs, parse = ["*.py"], py_imports
        hits = grep(
            repo,
            base,
            rf"^[[:space:]]*(from|import)[[:space:]].*{re.escape(stem)}",
            globs,
        )
    elif target.suffix in TS_EXT:
        globs, parse = ["*.ts", "*.tsx", "*.js", "*.jsx"], ts_imports
        # Search on the resolved path and the bare stem so relative and alias imports both match.
        no_ext = re.sub(r"\.(tsx?|jsx?)$", "", path)
        needle = posixpath.basename(no_ext) if no_ext.endswith("/index") else no_ext
        hits = grep(repo, base, rf"['\"][^'\"]*{re.escape(needle)}['\"]", globs)
    elif target.suffix in GO_EXT:
        globs = ["*.go"]
        import_path = target.parent.as_posix()
        hits = grep(repo, base, re.escape(f"{GO_MODULE}/{import_path}"), globs)
        parse = lambda _importer, line: go_imports(line)
    else:
        return []
    out: set[str] = set()
    for importer, line in hits:
        if importer == path or importer in changed or importer in out:
            continue
        if resolves_to(path, parse(importer, line)):
            out.add(importer)
    return sorted(out)


def build(
    repo: Path, base: str, head: str, max_dependents: int
) -> tuple[str, dict, dict]:
    merge_base = git(repo, "merge-base", base, head).strip()
    changed: dict[str, tuple[int, int]] = {}
    numstat = git(repo, "diff", "--numstat", "--no-renames", f"{merge_base}..{head}")
    for line in numstat.splitlines():
        added, removed, path = line.split("\t", 2)
        changed[path] = (
            int(added) if added.isdigit() else 0,
            int(removed) if removed.isdigit() else 0,
        )

    areas: dict[str, dict] = defaultdict(lambda: {"files": [], "via": set()})
    for path, (added, removed) in changed.items():
        areas[classify(path)]["files"].append(f"{path} (+{added}/−{removed})")
    for path in changed:
        if classify(path) in NON_RUNTIME:
            continue
        importers = [
            importer
            for importer in dependents(repo, merge_base, path, set(changed))
            if classify(importer) not in NON_RUNTIME
        ]
        shown = importers[:max_dependents]
        shown_areas = {classify(importer) for importer in shown}
        for importer in importers[max_dependents:]:
            if classify(importer) not in shown_areas:
                shown.append(importer)
                shown_areas.add(classify(importer))
        for importer in shown:
            areas[classify(importer)]["via"].add(f"{importer} ← {Path(path).name}")
        if len(importers) > len(shown):
            more = len(importers) - len(shown)
            areas[classify(path)]["via"].add(
                f"… {more} more importers of {Path(path).name} not shown (--max-dependents)"
            )
    return merge_base, changed, areas


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo", nargs="?", default=".")
    parser.add_argument("--base", default="origin/master")
    parser.add_argument("--head", default="HEAD", help="ref to describe (default HEAD)")
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--max-dependents",
        type=int,
        default=15,
        help="importers shown per changed file; every affected area is still listed",
    )
    args = parser.parse_args()
    repo = Path(args.repo).expanduser().resolve()
    merge_base, changed, areas = build(repo, args.base, args.head, args.max_dependents)

    if args.json:
        out = {
            area: {"files": evidence["files"], "via": sorted(evidence["via"])}
            for area, evidence in areas.items()
        }
        print(json.dumps(out, indent=1))
        return 0

    direct = [
        area
        for area, evidence in areas.items()
        if evidence["files"] and area not in NON_RUNTIME
    ]
    indirect = [
        area
        for area, evidence in areas.items()
        if not evidence["files"] and evidence["via"]
    ]
    quiet = (
        []
        if direct
        else [area for area in NON_RUNTIME if areas.get(area, {}).get("files")]
    )
    head = git(repo, "rev-parse", "--short", args.head).strip()
    span = f"{merge_base[:10]}..{head}, {len(changed)} files"
    print("## Impacted functionality\n")
    print("| Area | How | User-visible effect | How to verify | Risk |")
    print("|---|---|---|---|---|")
    for area in sorted(direct):
        count = len(areas[area]["files"])
        print(f"| {area} | direct ({count} files) | TODO | TODO | TODO |")
    for area in sorted(indirect):
        print(f"| {area} | indirect (imports a changed module) | TODO | TODO | TODO |")
    for area in quiet:
        count = len(areas[area]["files"])
        print(
            f"| {area} | direct ({count} files) | none: no runtime effect | TODO | low |"
        )
    print("\n**Not affected:** TODO\n")
    print(f"<details><summary>Evidence: file → area ({span})</summary>\n")
    for area in sorted(areas):
        print(f"- **{area}**")
        for changed_file in areas[area]["files"]:
            print(f"  - {changed_file}")
        for link in sorted(areas[area]["via"]):
            print(f"  - {link}" if link.startswith("…") else f"  - via {link}")
    print("\n</details>")
    return 0


if __name__ == "__main__":
    sys.exit(main())
