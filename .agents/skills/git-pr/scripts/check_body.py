#!/usr/bin/env python3
"""Gate a drafted PR body against the git-pr template: allowed sections + word budgets.

Blocking by design. Tokens that are pure table scaffolding (`|`, `|---|`) are not
words — charging for them would penalize the table form the template mandates.

`## Impacted functionality` has its own budget, outside the visible one: its rows
grow with the areas a PR touches, and squeezing them would cut what QA retests. The
impact.py evidence block (`<details><summary>Evidence: file → area`) is a generated
file list, so it is not charged to the details budget either.
"""

from __future__ import annotations

import argparse
import json
import re
import sys

FOOTER_MARKER = "\U0001f916 Generated with"
DETAILS_RE = re.compile(
    r"^<details.*?</details>", re.DOTALL | re.MULTILINE | re.IGNORECASE
)
H2_RE = re.compile(r"^## (.+?)[ \t]*$", re.MULTILINE)
TABLE_SYNTAX_RE = re.compile(r"^[|:-]+$")

ALLOWED = [
    "What",
    "Why",
    "Why Not (Alternatives Considered)",
    "How",
    "Impacted functionality",
    "Proof of Validation",
    "Follow-ups",
]
REQUIRED = [h for h in ALLOWED if h != "Follow-ups"]
VISIBLE_BUDGET = 150
DETAILS_BUDGET = 400
IMPACT = "Impacted functionality"
IMPACT_BUDGET = 150
EVIDENCE_SUMMARY = "<summary>Evidence: file"
NOT_AFFECTED_RE = re.compile(r"^\*\*Not affected:\*\*\s*(.*)$", re.MULTILINE)
IMPACT_HEADER = ["Area", "How", "User-visible effect", "How to verify", "Risk"]
RISKS = {"high", "medium", "low"}
# The only bullet shapes impact.py prints: an area, a changed file, an importer,
# or the cap note. Anything else is prose and is charged to the details budget.
EVIDENCE_LINE = re.compile(
    r"^- (\*\*[^*]+\*\*|\S+ \(\+\d+/−\d+\)|via \S+ ← \S+|… \d+ more importers of \S+ .*)$"
)
PREAMBLE = "(header)"
ORDER_INDEX = {name: i for i, name in enumerate(ALLOWED)}
BULLET_SECTIONS = {"What", "How", "Follow-ups"}
TABLE_SECTIONS = {"Why Not (Alternatives Considered)", IMPACT, "Proof of Validation"}
METADATA_ROWS = ["Doc", "Risk", "Validated"]
BULLET_RE = re.compile(r"^-\s")
TABLE_ROW_RE = re.compile(r"^\|")
UNESCAPED_PIPE_RE = re.compile(r"(?<!\\)\|")
TABLE_DELIM_RE = re.compile(r"^[|:\- ]+$")


def strip_footer(body: str) -> str:
    """Drop the generated-with footer and everything after it (Greptile, link refs)."""
    lines = body.splitlines()
    for i, line in enumerate(lines):
        if FOOTER_MARKER in line:
            return "\n".join(lines[:i])
    return body


def count_words(text: str) -> int:
    return sum(1 for token in text.split() if not TABLE_SYNTAX_RE.match(token))


def split_sections(visible: str) -> list[tuple[str, str]]:
    parts = H2_RE.split(visible)
    return [(PREAMBLE, parts[0])] + list(zip(parts[1::2], parts[2::2]))


def is_bullet_list(text: str) -> bool:
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    return all(BULLET_RE.match(line) for line in lines)


def has_table(text: str) -> bool:
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    return (
        len(lines) >= 3
        and bool(TABLE_ROW_RE.match(lines[0]))
        and bool(TABLE_DELIM_RE.match(lines[1]))
        and bool(TABLE_ROW_RE.match(lines[2]))
    )


def metadata_row_present(preamble: str, label: str) -> bool:
    return re.search(rf"\|\s*\*\*{label}\*\*\s*\|", preamble) is not None


def is_evidence(block: str) -> bool:
    """impact.py's generated file list: the Evidence summary, then only bullets.
    Anything else in it is prose and is charged to the details budget."""
    first, _, rest = block.partition("\n")
    lines = [ln.strip() for ln in rest.splitlines() if ln.strip()]
    return EVIDENCE_SUMMARY in first and all(
        EVIDENCE_LINE.match(ln) or ln.lower() == "</details>" for ln in lines
    )


def cells(row: str) -> list[str]:
    """A table row's cells. A Markdown-escaped `\\|` is text inside a cell, not a
    column break, so a check such as `producer \\| consumer` stays one cell."""
    row = row.strip()
    if row.startswith("|"):
        row = row[1:]
    if row.endswith("|") and not row.endswith("\\|"):
        row = row[:-1]
    return [cell.strip() for cell in UNESCAPED_PIPE_RE.split(row)]


def impact_violations(text: str) -> list[str]:
    """The table must be the impact.py shape with every cell filled and a Risk on
    the scale; a TODO cell, an UNMAPPED area or a bare Not affected line fails."""
    out = []
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    if not lines or cells(lines[0]) != IMPACT_HEADER:
        out.append(
            f"'## {IMPACT}' table header must be | {' | '.join(IMPACT_HEADER)} |"
        )
    rows = []
    for line in lines[2:]:
        if not TABLE_ROW_RE.match(line):
            break
        rows.append(cells(line))
    for row in rows:
        label = row[0] if row else "?"
        if len(row) != len(IMPACT_HEADER) or any(not c for c in row):
            out.append(f"'## {IMPACT}' row '{label}' must fill all 5 cells")
            continue
        if any("TODO" in c for c in row):
            out.append(f"'## {IMPACT}' row '{label}' still has a TODO cell")
        if label.startswith("UNMAPPED"):
            out.append(f"'## {IMPACT}' has an UNMAPPED row — add a rule to impact.py")
        if row[4].lower() not in RISKS:
            out.append(f"'## {IMPACT}' row '{label}' Risk must be high, medium or low")
    na = NOT_AFFECTED_RE.search(text)
    if not na or not na.group(1).strip() or "TODO" in na.group(1):
        out.append(f"'## {IMPACT}' missing the '**Not affected:** ...' line")
    return out


def check(body: str) -> dict:
    body = strip_footer(body)
    details_words = sum(
        count_words(block)
        for block in DETAILS_RE.findall(body)
        if not is_evidence(block)
    )
    sections = split_sections(DETAILS_RE.sub("", body))
    preamble = sections[0][1]

    counts: dict[str, int] = {}
    for name, text in sections:
        counts[name] = counts.get(name, 0) + count_words(text)
    impact_words = counts.get(IMPACT, 0)
    visible_words = sum(counts.values()) - impact_words

    present = [name for name, _ in sections[1:]]
    violations = []
    for name in present:
        if name not in ALLOWED:
            violations.append(
                f"unknown H2 section '## {name}' — allowed: {', '.join(ALLOWED)}"
            )
    for name in REQUIRED:
        if name not in present:
            violations.append(f"missing required H2 section '## {name}'")

    occurrences: dict[str, int] = {}
    for name in present:
        occurrences[name] = occurrences.get(name, 0) + 1
    for name, n in occurrences.items():
        if n > 1:
            violations.append(f"duplicate H2 section '## {name}' appears {n} times")

    last_idx, last_name = -1, None
    for name in present:
        idx = ORDER_INDEX.get(name)
        if idx is None:
            continue
        if idx < last_idx:
            violations.append(
                f"section order: '## {name}' appears after '## {last_name}' "
                f"— template order is {', '.join(ALLOWED)}"
            )
        elif idx > last_idx:
            last_idx, last_name = idx, name

    for label in METADATA_ROWS:
        if not metadata_row_present(preamble, label):
            violations.append(
                f"metadata table: preamble missing '| **{label}** | ... |' row"
            )

    for name, text in sections[1:]:
        if name in BULLET_SECTIONS and not is_bullet_list(text):
            violations.append(
                f"'## {name}' must be a bullet list (lines starting with '-'); found prose"
            )
        if name in TABLE_SECTIONS and not has_table(text):
            violations.append(
                f"'## {name}' must contain a table (header, delimiter, data row); found prose"
            )

    for name, text in sections[1:]:
        if name == IMPACT:
            violations.extend(impact_violations(text))

    if impact_words > IMPACT_BUDGET:
        violations.append(
            f"'## {IMPACT}' {impact_words} words, budget {IMPACT_BUDGET} "
            f"— cut {impact_words - IMPACT_BUDGET}"
        )
    if visible_words > VISIBLE_BUDGET:
        violations.append(
            f"visible text {visible_words} words, budget {VISIBLE_BUDGET} "
            f"— cut {visible_words - VISIBLE_BUDGET}"
        )
    if details_words > DETAILS_BUDGET:
        violations.append(
            f"<details> text {details_words} words, budget {DETAILS_BUDGET} "
            f"— cut {details_words - DETAILS_BUDGET}"
        )

    return {
        "ok": not violations,
        "visible_words": visible_words,
        "impact_words": impact_words,
        "details_words": details_words,
        "sections": counts,
        "violations": violations,
    }


def self_test() -> int:
    table = "| a | b |\n|---|---|\n| c | d |\n"
    metadata = (
        "**Add five structural checks to check_body.py.**\n\n"
        "| | |\n|---|---|\n"
        "| **Doc** | N/A — see PR body for context |\n"
        "| **Risk** | low — script only |\n"
        "| **Validated** | self-test passes |\n\n"
    )
    itable = (
        "| Area | How | User-visible effect | How to verify | Risk |\n|---|---|---|---|---|\n"
        "| Frontend: primitives | direct (1 files) | changed review card state | "
        "manual harness check | high |\n"
    )
    impact = (
        f"## {IMPACT}\n{itable}\n**Not affected:** publish, read path only\n"
        "<details><summary>Evidence: file → area (abc..def, 1 files)</summary>\n\n"
        + "- **Frontend: primitives**\n"
        + "  - components/x/Card.tsx (+1/−1)\n" * 150
        + "\n</details>\n"
    )
    ok = (
        metadata
        + f"## What\n- x y\n## Why\nz\n## Why Not (Alternatives Considered)\n{table}"
        f"## How\n- q\n{impact}## Proof of Validation\n{table}"
    )
    assert check(ok)["ok"], check(ok)["violations"]
    assert check(table)["visible_words"] == 4, "bare pipes must not count as words"
    unknown = check(ok + "\n## Extra\n")
    assert (
        not unknown["ok"]
        and "unknown H2 section '## Extra'" in unknown["violations"][0]
    )
    fat = check(ok + "\n" + "word " * 200)
    overage = f"cut {fat['visible_words'] - VISIBLE_BUDGET}"
    assert not fat["ok"] and overage in fat["violations"][0], fat["violations"]
    deep = check(
        ok + "\n<details><summary>d</summary>\n" + "word " * 200 + "\n</details>"
    )
    assert deep["visible_words"] == check(ok)["visible_words"], (
        "<details> leaked into visible"
    )
    assert deep["ok"] and deep["details_words"] >= 200, deep
    inline = check(
        ok.replace("- q", "- an inline `<details>` mention")
        + "\n<details>\nd\n</details>\n"
    )
    assert inline["ok"] and "Proof of Validation" in inline["sections"], inline
    assert check(ok + f"\n{FOOTER_MARKER} x\n" + "word " * 500)["ok"], (
        "footer not truncated"
    )

    dup = check(ok + "\n## What\n- z\n")
    assert not dup["ok"] and any(
        "duplicate H2 section '## What'" in v for v in dup["violations"]
    ), dup["violations"]

    wrong_order = (
        metadata + f"## What\n- x y\n## Why\nz\n## How\n- q\n"
        f"## Why Not (Alternatives Considered)\n{table}{impact}"
        f"## Proof of Validation\n{table}"
    )
    order_result = check(wrong_order)
    assert not order_result["ok"] and any(
        "section order" in v and "'## Why Not (Alternatives Considered)'" in v
        for v in order_result["violations"]
    ), order_result["violations"]

    no_meta = check(ok.replace(metadata, "**Add five structural checks.**\n\n"))
    assert not no_meta["ok"] and any(
        "metadata table" in v for v in no_meta["violations"]
    ), no_meta["violations"]

    prose_what = check(ok.replace("- x y", "just prose, not a bullet"))
    assert not prose_what["ok"] and any(
        "'## What' must be a bullet list" in v for v in prose_what["violations"]
    ), prose_what["violations"]

    prose_table = check(ok.replace(table, "just prose\n", 1))
    assert not prose_table["ok"] and any(
        "'## Why Not (Alternatives Considered)' must contain a table" in v
        for v in prose_table["violations"]
    ), prose_table["violations"]

    why_prose = check(
        ok.replace(
            "## Why\nz\n",
            "## Why\nThis is plain prose, two lines.\nSecond line here.\n",
        )
    )
    assert why_prose["ok"], why_prose["violations"]

    assert check(ok)["details_words"] == 0, "evidence block charged to details"
    no_impact = check(ok.replace(impact, ""))
    assert not no_impact["ok"] and any(
        f"missing required H2 section '## {IMPACT}'" in v
        for v in no_impact["violations"]
    ), no_impact["violations"]

    def bad(old: str, new: str, needle: str) -> None:
        assert old in ok, old
        result = check(ok.replace(old, new))
        assert not result["ok"] and any(needle in v for v in result["violations"]), (
            needle,
            result["violations"],
        )

    bad("| high |", "| TODO |", "TODO cell")
    bad("| high |", "| severe |", "Risk must be")
    bad("| Frontend: primitives |", "| UNMAPPED — add a rule |", "UNMAPPED")
    bad("| changed review card state |", "|  |", "fill all 5 cells")
    bad("| Area | How |", "| Area | Kind |", "table header")
    bad("| high |", "| TODO: rate |", "TODO cell")
    bad("**Not affected:** publish, read path only\n", "", "Not affected")
    bad("**Not affected:** publish, read path only\n", "**Not affected:** TODO\n", "Not affected")
    no_doc = check(ok.replace("| **Doc** | N/A — see PR body for context |\n", ""))
    assert not no_doc["ok"] and any(
        "metadata table" in v and "Doc" in v for v in no_doc["violations"]
    ), no_doc["violations"]
    one_line = check(
        ok.replace("- **Frontend: primitives**\n", "- " + "word " * 450 + "\n")
    )
    assert one_line["details_words"] > DETAILS_BUDGET, "prose hid in one bullet"
    prose = check(ok.replace("- **Frontend: primitives**\n", "word " * 450 + "\n"))
    assert prose["details_words"] > DETAILS_BUDGET, "prose hid in the evidence block"
    note = "\n**Not affected:**"
    wide = check(ok.replace(note, "word " * 100 + "\n" + note))
    assert wide["visible_words"] == check(ok)["visible_words"], (
        "impact section charged to visible budget"
    )
    wider = check(ok.replace(note, "word " * 160 + "\n" + note))
    assert not wider["ok"] and any(
        f"'## {IMPACT}'" in v and "budget" in v for v in wider["violations"]
    ), wider["violations"]

    print("self-test: ok")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--body-file", help="Path to the drafted PR body (markdown).")
    parser.add_argument("--json", action="store_true", help="Emit JSON")
    parser.add_argument(
        "--self-test", action="store_true", help="Run inline asserts and exit"
    )
    args = parser.parse_args()

    if args.self_test:
        return self_test()
    if not args.body_file:
        sys.stderr.write("error: --body-file is required\n")
        return 2

    try:
        with open(args.body_file, encoding="utf-8") as handle:
            result = check(handle.read())
    except OSError as exc:
        sys.stderr.write(f"error: cannot read body file: {exc}\n")
        return 2

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for name, words in result["sections"].items():
            print(f"  {name:<34}{words:>4}")
        print(
            f"visible: {result['visible_words']}/{VISIBLE_BUDGET} words"
            f" · impact: {result['impact_words']}/{IMPACT_BUDGET}"
            f" · details: {result['details_words']}/{DETAILS_BUDGET}"
        )
        for violation in result["violations"]:
            print(f"FAIL: {violation}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
