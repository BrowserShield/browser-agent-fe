#!/usr/bin/env python3
"""Analyze the current branch for PR readiness.

Returns JSON with everything needed to draft a PR:
- current branch + remote
- base branch (default `master`, override with --base)
- commits since base (hash, subject, body)
- files changed (with adds/dels)
- has_uncommitted / has_unpushed flags
- has_upstream, pushed_remotes
- branch_warnings (slash, uppercase, etc.)
- suggested_branch_name: slashes replaced by hyphens (null when no slash)
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys


def run(cmd: list[str], check: bool = True) -> str:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if check and result.returncode != 0:
        sys.stderr.write(f"command failed: {' '.join(cmd)}\n{result.stderr}")
        sys.exit(1)
    return result.stdout.strip()


def current_branch() -> str:
    return run(["git", "branch", "--show-current"])


def remote_names() -> list[str]:
    return run(["git", "remote"], check=False).splitlines()


def remote_name(remotes: list[str]) -> str:
    if not remotes:
        return ""
    return "origin" if "origin" in remotes else remotes[0]


def resolve_base(base: str) -> str:
    """Resolve a base branch name to a ref that exists, preferring the remote.

    A stale local base puts the merge-base many commits back, so base's own
    commits and files get attributed to this branch.
    """
    for ref in (f"origin/{base}", base):
        probe = subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
            capture_output=True,
            text=True,
        )
        if probe.returncode == 0:
            return ref
    return base


def merge_base(base: str) -> str:
    return run(["git", "merge-base", "HEAD", base], check=False)


def commits_since(base_sha: str) -> list[dict]:
    if not base_sha:
        return []
    raw = run(
        ["git", "log", f"{base_sha}..HEAD", "--pretty=format:%H%x1f%s%x1f%b%x1e"],
        check=False,
    )
    if not raw:
        return []
    out = []
    for record in raw.split("\x1e"):
        record = record.strip()
        if not record:
            continue
        parts = record.split("\x1f")
        if len(parts) < 3:
            continue
        out.append({"hash": parts[0], "subject": parts[1], "body": parts[2].strip()})
    return out


def files_changed(base_sha: str) -> list[dict]:
    if not base_sha:
        return []
    raw = run(["git", "diff", "--numstat", f"{base_sha}..HEAD"], check=False)
    if not raw:
        return []
    out = []
    for line in raw.splitlines():
        parts = line.split("\t")
        if len(parts) != 3:
            continue
        added, removed, path = parts
        out.append(
            {
                "path": path,
                "added": int(added) if added.isdigit() else 0,
                "removed": int(removed) if removed.isdigit() else 0,
            }
        )
    return out


def has_uncommitted() -> bool:
    return bool(run(["git", "status", "--porcelain"], check=False))


def has_unpushed(branch: str, remote: str) -> bool | None:
    if not remote or not branch:
        return None
    upstream_check = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", f"{branch}@{{upstream}}"],
        capture_output=True,
        text=True,
    )
    if upstream_check.returncode != 0:
        return True
    out = run(["git", "rev-list", "--count", f"{remote}/{branch}..HEAD"], check=False)
    return out != "0" and out != ""


def pushed_remotes(branch: str, remotes: list[str]) -> list[str]:
    """Remotes holding refs/remotes/<remote>/<branch>; exact match, so slashes are safe."""
    if not branch:
        return []
    remote_refs = set(
        run(
            ["git", "for-each-ref", "--format=%(refname)", "refs/remotes/"],
            check=False,
        ).splitlines()
    )
    return [
        remote for remote in remotes if f"refs/remotes/{remote}/{branch}" in remote_refs
    ]


def has_upstream(branch: str, branch_pushed_remotes: list[str]) -> bool:
    if not branch:
        return False
    if branch_pushed_remotes:
        return True
    upstream_check = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", f"{branch}@{{upstream}}"],
        capture_output=True,
        text=True,
    )
    return upstream_check.returncode == 0


def branch_warnings(branch: str) -> list[str]:
    warnings = []
    if "/" in branch:
        warnings.append("has_slash")
    if branch != branch.lower():
        warnings.append("has_uppercase")
    if " " in branch:
        warnings.append("has_space")
    return warnings


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="master", help="Base branch (default: master)")
    parser.add_argument("--json", action="store_true", help="Emit JSON")
    args = parser.parse_args()

    branch = current_branch()
    remotes = remote_names()
    remote = remote_name(remotes)
    base_ref = resolve_base(args.base)
    base_sha = merge_base(base_ref)
    commits = commits_since(base_sha)
    files = files_changed(base_sha)
    branch_pushed_remotes = pushed_remotes(branch, remotes)

    suggested_branch = branch.replace("/", "-") if "/" in branch else None

    result = {
        "branch": branch,
        "base": base_ref,
        "base_sha": base_sha,
        "remote": remote,
        "commits": commits,
        "commits_since_base": len(commits),
        "files_changed": files,
        "files_changed_count": len(files),
        "has_uncommitted": has_uncommitted(),
        "has_unpushed": has_unpushed(branch, remote),
        "has_upstream": has_upstream(branch, branch_pushed_remotes),
        "pushed_remotes": branch_pushed_remotes,
        "branch_warnings": branch_warnings(branch),
        "suggested_branch_name": suggested_branch,
    }

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for key, val in result.items():
            print(f"{key}: {val}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
