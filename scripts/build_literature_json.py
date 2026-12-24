#!/usr/bin/env python3
"""Build web/data/literature.json from a literature TSV.

Usage: python scripts/build_literature_json.py <input.tsv> [--out web/data/literature.json] [--second-pass] [--generated-utc <ISO-8601 Z>]

The TSV must carry the exact header of the record schema and pass scripts/validate_literature.py; on any error nothing is
written. Entries are sorted by year (descending), first author, id. The fields seed_source and verified_route stay in the
TSV and are not published. The field flags is kept as the semicolon-separated string of the TSV. A DOI whose parentheses are written
in web-address form is stored with plain parentheses; nothing else in a DOI is changed.
--second-pass records that an independent second pass compared every record with its source (the page and docs/LITERATURE.md
then say so); without it the statement omits that claim.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from validate_literature import JSON_FIELDS, ROLES, TOPICS, UTC_RE, normalise_doi, sort_key, validate_tsv  # noqa: E402


def build(rows: list[dict], second_pass: bool, generated_utc: str) -> dict:
    entries = []
    for row in rows:
        e = {k: row[k] for k in JSON_FIELDS}
        e["year"] = int(e["year"])
        e["doi"] = normalise_doi(e["doi"])  # the data file carries plain parentheses, whatever spelling the rows use
        entries.append(e)
    entries.sort(key=sort_key)
    meta = {
        "schema_version": 1,
        "generated_utc": generated_utc,
        "record_count": len(entries),
        "counts_by_topic": {t: sum(1 for e in entries if e["topic"] == t) for t in TOPICS},
        "counts_by_role": {r: sum(1 for e in entries if e["role"] == r) for r in ROLES},
        "last_checked_utc": max((e["verified_utc"] for e in entries), default=None),
        "second_pass": bool(second_pass),
        "statement_version": 1,
    }
    return {"meta": meta, "entries": entries}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("input", help="TSV with the header of the record schema")
    ap.add_argument("--out", default=str(ROOT / "web" / "data" / "literature.json"))
    ap.add_argument("--second-pass", action="store_true", help="an independent second pass compared every record with its source")
    ap.add_argument("--generated-utc", default=None, help="fixed timestamp for reproducible output (default: now)")
    args = ap.parse_args()
    generated = args.generated_utc or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if not UTC_RE.match(generated):
        print("--generated-utc must look like 2026-11-29T12:00:00Z", file=sys.stderr)
        return 2
    rows, errors = validate_tsv(args.input)
    if errors:
        for e in errors:
            print(e, file=sys.stderr)
        print(f"{len(errors)} errors; {args.out} was not written", file=sys.stderr)
        return 1
    doc = build(rows, args.second_pass, generated)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{out}: {doc['meta']['record_count']} records, last checked {doc['meta']['last_checked_utc']}, second_pass {doc['meta']['second_pass']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
