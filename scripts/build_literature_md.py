#!/usr/bin/env python3
"""Regenerate docs/LITERATURE.md from web/data/literature.json.

Usage: python scripts/build_literature_md.py [--in web/data/literature.json] [--out docs/LITERATURE.md]

The output depends only on the data file (no clock, no environment), so a second run on the same file gives the same bytes.
The statement and the labels are the ones of the Literature page (web/index.html, web/js/literature.js); tests/core/test_literature.py
compares them.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from validate_literature import TOPICS, link_url, normalise_doi  # noqa: E402

TOPIC_LABELS = {
    "RESOURCES": "Ontologies and resources",
    "PRIORITIZATION": "Ranking methods",
    "LANGUAGE_MODELS": "Language models",
    "CALIBRATION": "Calibration and abstention",
    "PROGRAMS": "Undiagnosed disease programs",
    "EVALUATION": "Evaluation",
}
ACCESS_LABELS = {
    "PMC_FREE": "Free full text (PMC)",
    "PUBLISHER_OA": "Free full text (publisher)",
    "PREPRINT_FREE": "Free full text (preprint)",
    "SUBSCRIPTION_OR_UNKNOWN": "Subscription or unknown",
}
STATEMENT = [
    "This library lists published work on phenotype-driven diagnosis of undiagnosed disease: ontologies and resources, ranking methods, "
    "language models, calibration and abstention, undiagnosed disease programs, and evaluation.",
    "It also includes studies from other areas of medicine and machine learning that address language models in clinical diagnosis, "
    "calibration, abstention, dataset shift or evaluation practice.",
    "Each record was read from its PubMed entry, or from the publisher, proceedings or preprint page for work outside PubMed, on the date "
    "shown in the Checked column.",
    "Notes are short descriptions written for this library.",
    "Inclusion is not endorsement, and the library is for research use only.",
]
STATEMENT_SECOND_PASS = [
    "An independent second pass compared every record with its source.",
    "The comparison covers the bibliographic fields, not the quality of the work.",
]
MD_SPECIAL = re.compile(r"([\\`*_{}\[\]<>#|~$])")


def esc(text: str) -> str:
    return MD_SPECIAL.sub(r"\\\1", text)


def dest(url: str) -> str:
    """A URL as a Markdown link destination, written exactly as it is.

    CommonMark takes a balanced pair of parentheses inside a destination, as in a DOI such as 10.1016/S2589-7500(23)00225-X, so the
    address is not rewritten. A destination whose parentheses are not balanced goes between angle brackets, which accept any
    parenthesis. Spaces, angle brackets and backslashes never occur here: link_url has already percent-encoded them.
    """
    depth = 0
    for ch in url:
        depth += (ch == "(") - (ch == ")")
        if depth < 0:
            break
    return url if depth == 0 else f"<{url}>"


def slug(text: str) -> str:
    return re.sub(r"\s+", "-", re.sub(r"[^a-z0-9 -]", "", text.lower()).strip())


def sentence(text: str) -> str:
    text = text.strip()
    return text if text[-1:] in ".?!" else text + "."


def citation_tail(e: dict) -> str:
    out = f"{e['year']}"
    vol, issue, pages = e.get("volume", ""), e.get("issue", ""), e.get("pages", "")
    if vol:
        out += f";{esc(vol)}" + (f"({esc(issue)})" if issue else "") + (f":{esc(pages)}" if pages else "")
    elif pages:
        out += f":{esc(pages)}"
    return out + "."


def entry_line(e: dict) -> str:
    e = {**e, "doi": normalise_doi(str(e.get("doi") or ""))}  # an encoded spelling in the data would otherwise be encoded a second time
    doi_url, pm_url, pmc_url, ax_url = (link_url(k, e) for k in ("doi", "pubmed", "pmc", "arxiv"))
    title_url = doi_url or pm_url or ax_url
    title = esc(e["title"])
    parts = [sentence(esc(e["authors"])), sentence(f"[{title}]({dest(title_url)})" if title_url else title), sentence(esc(e["venue"])), citation_tail(e)]
    if doi_url:
        parts.append(f"doi:[{esc(e['doi'])}]({dest(doi_url)}).")
    if pm_url:
        parts.append(f"PMID [{e['pmid']}]({dest(pm_url)}).")
    if pmc_url:
        parts.append(f"PMCID [{e['pmcid']}]({dest(pmc_url)}).")
    if ax_url:
        parts.append(f"arXiv [{esc(ax_url.rsplit('/abs/', 1)[1])}]({dest(ax_url)}).")
    parts.append(f"{ACCESS_LABELS[e['access']]}.")
    parts.append(sentence(esc(e["note"])))
    if "ERRATUM" in e.get("flags", "").split(";"):
        parts.append("Erratum notice linked.")
    parts.append(f"Checked {e['verified_utc'][:10]}.")
    return "- " + " ".join(parts)


def render(doc: dict) -> str:
    meta, entries = doc["meta"], doc["entries"]
    n = meta["record_count"]
    checked = (meta.get("last_checked_utc") or "")[:10]
    statement = STATEMENT + (STATEMENT_SECOND_PASS if meta.get("second_pass") else [])
    out = ["# Literature", "", " ".join(statement), "",
           f"{n:,} record{'s' if n != 1 else ''}." + (f" Last checked {checked}." if checked else ""), "",
           "The same records are shown as a filterable table on the Literature page of the website (route `#literature`). "
           "The data file is `web/data/literature.json`; this document is generated from it.", "",
           "## Contents", ""]
    by_topic = {t: [e for e in entries if e["topic"] == t] for t in TOPICS}
    for t in TOPICS:
        out.append(f"- [{TOPIC_LABELS[t]}](#{slug(TOPIC_LABELS[t])}) ({len(by_topic[t])})")
    out += ["- [How records are checked](#how-records-are-checked)", "- [Maintenance](#maintenance)", ""]
    for t in TOPICS:
        out += [f"## {TOPIC_LABELS[t]}", ""]
        recs = sorted(by_topic[t], key=lambda e: -e["year"])  # stable: ties keep the order of the data file
        out += [entry_line(e) for e in recs] if recs else ["No records."]
        out.append("")
    out += ["## How records are checked", "",
            "- Reading. Each record was read from its PubMed entry through the PubMed connector, or from the publisher, proceedings or preprint page "
            "for work outside PubMed, on the date given as Checked. Authors, title, venue, year, volume, issue, pages, identifiers and publication type are "
            "copied from that source.",
            "- Retraction screen. A record whose PubMed publication types include a retraction is left out. Where the source shows a linked erratum "
            "notice, the record keeps its place and is marked as such; the PubMed connector used for the check does not list correction links, so "
            "this marking is not exhaustive.",
            "- Notes. Each note is a short description written for this library in its own words, from the title or the abstract. Notes contain no "
            "numbers and no rating words.",
            "- Second pass. " + ("An independent second pass compared every record with its source. The comparison covers the bibliographic fields, "
                                 "not the quality of the work." if meta.get("second_pass") else "No independent second pass is recorded in this data file."),
            "- No endorsement. Inclusion is not endorsement. The library does not rate or rank works and is for research use only.", "",
            "## Maintenance", "",
            "The records come from a tab-separated file with the header defined in `scripts/validate_literature.py`. To rebuild the data file and "
            "this document from such a file:", "",
            "```sh",
            "python scripts/validate_literature.py records.tsv",
            "python scripts/build_literature_json.py records.tsv --second-pass   # writes web/data/literature.json; omit the flag if no second pass was made",
            "python scripts/build_literature_md.py                               # writes docs/LITERATURE.md",
            "python -m pytest -q tests/core/test_literature.py",
            "```", "",
            "The page reads `web/data/literature.json`; `python scripts/build_static.py` copies it into `dist/site`, `dist/hf-space` and the single-file "
            "build. Do not edit this document by hand; the next run overwrites it.", ""]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--in", dest="src", default=str(ROOT / "web" / "data" / "literature.json"))
    ap.add_argument("--out", default=str(ROOT / "docs" / "LITERATURE.md"))
    args = ap.parse_args()
    doc = json.loads(Path(args.src).read_text(encoding="utf-8"))
    text = render(doc)
    Path(args.out).write_text(text, encoding="utf-8")
    print(f"{args.out}: {doc['meta']['record_count']} records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
