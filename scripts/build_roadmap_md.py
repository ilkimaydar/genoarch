#!/usr/bin/env python3
"""Write the status tables of README.md from web/data/roadmap.json.

Usage: python scripts/build_roadmap_md.py [--check] [--print]

README.md holds one generated block between the markers

    <!-- roadmap:start ... -->
    <!-- roadmap:end -->

The block is the only place where the README states status counts, so the README, the Roadmap page (web/roadmap.html) and the
data file cannot disagree: edit web/data/roadmap.json, run this script (make roadmap), and commit both. The output depends only
on the data file. --check exits with 1 when the README block differs from what the data file produces (tests/core/test_roadmap.py
runs the same comparison); --print writes the block to standard output and changes nothing. The wording helpers mirror
web/js/roadmap.js (tests/js/test_roadmap_js.py compares them).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web" / "data" / "roadmap.json"
README = ROOT / "README.md"

START = "<!-- roadmap:start (generated from web/data/roadmap.json by scripts/build_roadmap_md.py; edit the data file, not this block) -->"
END = "<!-- roadmap:end -->"
BLOCK = re.compile(re.escape(START) + r".*?" + re.escape(END), re.S)

STATUSES = ["Built", "Preview built", "Specified", "Planned"]
GROUPS = [("Foundation", "Foundations (F1 to F6)"), ("Step", "Steps (1 to 22)"), ("Layer", "Layers (L1 to L11)")]


def load(path: Path = DATA) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def status_text(row: dict) -> str:
    """"Built (ranking only)" or the plain status word (mirrors statusText in roadmap.js)."""
    return f"{row['status']} ({row['status_detail']})" if row.get("status_detail") else row["status"]


def spec_text(row: dict) -> str:
    """"SF1 (16 tasks)", "inside SF6" or "none" (mirrors specText in roadmap.js)."""
    if row.get("spec_file"):
        tasks = row.get("tasks")
        return row["spec"] + ("" if tasks is None else f" ({plural(tasks, 'task', 'tasks')})")
    return f"inside {row['spec']}" if row.get("spec") else "none"


def counts(rows: list[dict]) -> dict[str, int]:
    return {s: sum(1 for r in rows if r["status"] == s) for s in STATUSES}


def summary_text(rows: list[dict]) -> str:
    """The one-line count, in the form "N items: B built, V preview built, S specified, P planned." (mirrors summaryText in roadmap.js)."""
    c = counts(rows)
    return f"{plural(len(rows), 'item', 'items')}: " + ", ".join(f"{c[s]} {s.lower()}" for s in STATUSES) + "."


def cell(text: str) -> str:
    if "|" in text or "\n" in text:
        raise ValueError(f"a table cell may not contain a pipe or a line break: {text!r}")
    return text


def table(rows: list[dict], phases: dict[str, str], with_phase: bool = False) -> list[str]:
    """One Markdown table. Steps carry a Phase column; in the other two tables the phase is the same on every row."""
    head = ["ID", "Name"] + (["Phase"] if with_phase else []) + ["Status", "Release target", "Specification", "Note"]
    out = ["| " + " | ".join(head) + " |", "| " + " | ".join("---" for _ in head) + " |"]
    for r in rows:
        cells = [r["id"], r["name"]] + ([phases.get(r["phase"], r["phase"])] if with_phase else [])
        cells += [status_text(r), r["release"], spec_text(r), r["note"]]
        out.append("| " + " | ".join(cell(x) for x in cells) + " |")
    return out


def render_block(doc: dict) -> str:
    rows = doc["rows"]
    phases = {p["id"]: p["label"] for p in doc["phases"]}
    lines = [START, "", f"Status as of {doc['as_of']}. {summary_text(rows)}", "", doc["caveat"], ""]
    for kind, heading in GROUPS:
        lines += [f"### {heading}", ""] + table([r for r in rows if r["kind"] == kind], phases, with_phase=(kind == "Step")) + [""]
    lines += ["### What the labels mean", ""]
    lines += [f"* **{s['id']}**: {s['meaning']}" for s in doc["statuses"]]
    lines += [f"* **{s['id']}**: {s['meaning']}" for s in doc["releases"]]
    lines += ["", doc["substeps"]["note"], "", doc["source"], "", END]
    return "\n".join(lines)


def readme_block(text: str) -> str | None:
    m = BLOCK.search(text)
    return m.group(0) if m else None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="exit 1 if README.md differs from the data file")
    ap.add_argument("--print", action="store_true", help="print the block and change nothing")
    ap.add_argument("--data", default=str(DATA))
    ap.add_argument("--readme", default=str(README))
    args = ap.parse_args()
    block = render_block(load(Path(args.data)))
    if args.print:
        print(block)
        return 0
    readme = Path(args.readme)
    text = readme.read_text(encoding="utf-8")
    current = readme_block(text)
    if current is None:
        print(f"{readme}: markers not found; add the start and end comment lines where the status tables belong", file=sys.stderr)
        return 2
    if args.check:
        if current != block:
            print(f"{readme}: the status block is out of date; run: python scripts/build_roadmap_md.py", file=sys.stderr)
            return 1
        return 0
    readme.write_text(text.replace(current, block, 1), encoding="utf-8")
    print(f"{readme}: status block written ({summary_text(load(Path(args.data))['rows'])})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
