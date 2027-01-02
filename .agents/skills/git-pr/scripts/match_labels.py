#!/usr/bin/env python3
"""Resolve wanted PR labels against the repo's actual label set.

NEVER creates new labels. If a wanted label cannot be matched to an existing
one, surfaces it in `unmatched` along with top-3 suggestions so the LLM can
ask the user. Labels are optional; an empty wanted list is valid and common.

Usage:
  match_labels.py --json
  match_labels.py --want "release:patch" --json
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import subprocess
import sys


def fetch_repo_labels() -> list[dict]:
    """Return [{name, description, color}, ...] from `gh label list`."""
    result = subprocess.run(
        ["gh", "label", "list", "--limit", "500", "--json", "name,description,color"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        sys.stderr.write(f"gh label list failed:\n{result.stderr}\n")
        sys.exit(2)
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        sys.stderr.write("gh label list returned non-JSON output\n")
        sys.exit(2)


def normalize(s: str) -> str:
    """Lowercase, strip non-alphanumeric for comparison."""
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def best_matches(wanted: str, available: list[str], k: int = 3) -> list[dict]:
    """Return top-k matches with score, exact-match-aware."""
    wanted_norm = normalize(wanted)
    scored = []
    for label in available:
        label_norm = normalize(label)
        if label_norm == wanted_norm:
            scored.append({"label": label, "score": 1.0, "reason": "exact"})
            continue
        ratio = difflib.SequenceMatcher(None, wanted_norm, label_norm).ratio()
        wanted_tokens = set(re.split(r"[^a-z0-9]+", wanted.lower()))
        label_tokens = set(re.split(r"[^a-z0-9]+", label.lower()))
        overlap = len(wanted_tokens & label_tokens) / max(
            len(wanted_tokens | label_tokens), 1
        )
        combined = 0.6 * ratio + 0.4 * overlap
        scored.append({"label": label, "score": round(combined, 3), "reason": "fuzzy"})
    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:k]


def resolve(wanted: str, available: list[str]) -> dict:
    candidates = best_matches(wanted, available)
    top = candidates[0] if candidates else None
    if top and top["reason"] == "exact":
        return {"wanted": wanted, "matched": top["label"], "candidates": candidates}
    if top and top["score"] >= 0.85:
        return {"wanted": wanted, "matched": top["label"], "candidates": candidates}
    return {"wanted": wanted, "matched": None, "candidates": candidates}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--want",
        action="append",
        default=[],
        help="A label the user explicitly asked for (repeatable). Optional.",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON")
    args = parser.parse_args()

    labels = fetch_repo_labels()
    available = [lbl["name"] for lbl in labels]
    wanted = list(args.want)

    resolutions = [resolve(w, available) for w in wanted]
    matched = [r["matched"] for r in resolutions if r["matched"]]
    unmatched = [r for r in resolutions if not r["matched"]]

    result = {
        "wanted": wanted,
        "matched": matched,
        "unmatched": unmatched,
        "available_count": len(available),
        "resolutions": resolutions,
    }

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"wanted:    {wanted}")
        print(f"matched:   {matched}")
        if unmatched:
            print("unmatched (need user input):")
            for u in unmatched:
                print(f"  {u['wanted']!r}")
                for c in u["candidates"]:
                    print(f"    suggest: {c['label']!r} (score {c['score']})")

    return 1 if unmatched else 0


if __name__ == "__main__":
    sys.exit(main())
