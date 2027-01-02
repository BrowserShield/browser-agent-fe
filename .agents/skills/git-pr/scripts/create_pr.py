#!/usr/bin/env python3
"""Create a GitHub PR via `gh pr create`, validating labels exist first.

Defense in depth: even if `match_labels.py` already validated labels in an
earlier phase, we re-check immediately before the PR call. Labels can be
deleted between phases, and a silently-dropped label is exactly the failure
mode this skill exists to prevent.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys


def fetch_repo_label_names() -> set[str]:
    result = subprocess.run(
        ["gh", "label", "list", "--limit", "500", "--json", "name"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        sys.stderr.write(f"gh label list failed:\n{result.stderr}\n")
        sys.exit(2)
    return {entry["name"] for entry in json.loads(result.stdout)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--title", required=True)
    parser.add_argument(
        "--body-file",
        required=True,
        help="Path to a file containing the PR body (markdown). Avoids shell-escape issues.",
    )
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument(
        "--label",
        action="append",
        default=[],
        help="A label to apply (repeatable). Must already exist in the repo.",
    )
    parser.add_argument(
        "--draft",
        action="store_true",
        help="Open as a draft PR.",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON")
    args = parser.parse_args()

    if args.label:
        repo_labels = fetch_repo_label_names()
        missing = [lbl for lbl in args.label if lbl not in repo_labels]
        if missing:
            sys.stderr.write(
                "error: the following labels do not exist in the repo and will NOT be created:\n"
            )
            for m in missing:
                sys.stderr.write(f"  {m!r}\n")
            sys.stderr.write(
                "Re-run match_labels.py and ask the user to pick from existing labels.\n"
            )
            return 3

    cmd = [
        "gh",
        "pr",
        "create",
        "--title",
        args.title,
        "--body-file",
        args.body_file,
        "--base",
        args.base,
        "--head",
        args.head,
    ]
    for lbl in args.label:
        cmd.extend(["--label", lbl])
    if args.draft:
        cmd.append("--draft")

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        sys.stderr.write("gh pr create failed:\n")
        sys.stderr.write(result.stderr)
        return result.returncode

    url = result.stdout.strip().splitlines()[-1] if result.stdout else ""
    number = url.rsplit("/", 1)[-1] if "/pull/" in url else None

    payload = {
        "url": url,
        "number": number,
        "labels_applied": list(args.label),
        "title": args.title,
        "base": args.base,
        "head": args.head,
        "draft": args.draft,
    }
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"PR created: {url}")
        if args.label:
            print(f"  labels: {', '.join(args.label)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
