#!/usr/bin/env python3
"""Write BibTeX for the literature library (proposal; reads web/data/literature.json, no network).

Usage: python scripts/build_literature_bib.py [--in web/data/literature.json] [--out web/data/literature.bib] [--check]

Keys are the library ids (for example LIB-374), so a key is stable as long as the id is. Authors given as
"Surname Initials" become person names; any other group name (a working group, a consortium) is kept
whole inside braces; "et al." becomes "and others". With --check the file is not written and the script
exits 1 when the output differs from the file given by --out.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_PERSON = re.compile(r"^(?P<sur>\S+(?: \S+)*) (?P<ini>[A-Z]{1,4})$")
_TYPES = {"Journal Article": "article", "Review": "article", "Preprint": "misc", "Conference Paper": "inproceedings",
          "Book": "book", "Guideline": "misc", "Other": "misc"}
_ESCAPES = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_", "~": r"\textasciitilde{}",
            "^": r"\textasciicircum{}"}


def esc(text: str) -> str:
    """Escape BibTeX/LaTeX specials; braces are dropped because records never need them."""
    return "".join(_ESCAPES.get(c, c) for c in text if c not in "{}")


def bib_authors(authors: str) -> str:
    out = []
    for raw in [a.strip() for a in authors.split(",") if a.strip()]:
        if raw.lower().rstrip(".") in ("et al", "and others"):
            out.append("others")
            continue
        raw = re.sub(r"^and\s+", "", raw)
        m = _PERSON.match(raw)
        if m:
            out.append(f"{esc(m['sur'])}, {' '.join(m['ini'])}")
        else:
            out.append("{" + esc(raw) + "}")
    return " and ".join(out)


def entry(rec: dict) -> str:
    kind = _TYPES.get(rec.get("pub_type", ""), "misc")
    venue_field = {"article": "journal", "inproceedings": "booktitle", "book": "publisher", "misc": "howpublished"}[kind]
    fields = [("author", bib_authors(rec["authors"])), ("title", "{" + esc(rec["title"]) + "}"),
              (venue_field, esc(rec.get("venue", ""))), ("year", str(rec["year"])), ("volume", esc(rec.get("volume", ""))),
              ("number", esc(rec.get("issue", ""))), ("pages", re.sub(r"\s*[-\u2013]+\s*", "--", esc(rec.get("pages", "")))),
              ("doi", rec.get("doi", "")), ("note", f"PMID {rec['pmid']}" if rec.get("pmid") else ""),
              ("keywords", rec.get("topic", ""))]
    body = ",\n".join(f"  {k} = {{{v}}}" for k, v in fields if v)
    return f"@{kind}{{{rec['id']},\n{body}\n}}\n"


def render(records: list[dict]) -> str:
    return "\n".join(entry(r) for r in sorted(records, key=lambda r: r["id"]))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--in", dest="src", default=str(ROOT / "web" / "data" / "literature.json"))
    ap.add_argument("--out", default=str(ROOT / "web" / "data" / "literature.bib"))
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    text = render(json.loads(Path(args.src).read_text(encoding="utf-8"))["entries"])
    out = Path(args.out)
    if args.check:
        same = out.exists() and out.read_text(encoding="utf-8") == text
        print("up to date" if same else f"{out} differs from the generated BibTeX", file=sys.stderr)
        return 0 if same else 1
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out} ({text.count('@')} entries)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
