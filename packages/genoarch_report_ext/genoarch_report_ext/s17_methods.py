"""S17-12: the methods text, the reference file and the reporting-standard checklists, link-out only (S17 section 4.7 and task 12; licence UNVERIFIED).

* `render_methods` fills a methods block from the report's own pins, stage list, guarantee ledger and coverage states: versions, release dates and the pinned
  attribution strings verbatim, software and models, calibration as reported, missing data, abstentions. The wording is the package's own and is
  scanned with the
  report package's lint before it leaves; a hit refuses the build. Author-only items (participants, ethics, funding, conflicts, extent of AI use, conclusions)
  are listed and never filled.
* `render_references` writes a BibTeX file from rows a caller supplies; it never invents a field. The format and a reference manager's import are untested
  (S17 section 4.7).
* `checklist` gives a link-out skeleton for TRIPOD+AI and TRIPOD-LLM: the reference, the link and the item count as the spec states them, and one row
per item with
  the item text UNVERIFIED (item mapping is unread, task 12) and the status `NOT_ASSESSED`. The platform never states that a checklist is satisfied, and the
  reuse terms of the checklists are UNVERIFIED, so items are linked, not copied.

Research use only; the text carries no diagnosis, dose or recommendation.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

from genoarch_report import scan_text

from .errors import ExtRefused

STANDARDS: dict[str, dict[str, Any]] = {  # S17 section 4.7 (scope, counts) and the S17 reference list (tag, first author and year, DOI)
    "TRIPOD+AI": {"tag": "TR24", "first_author_year": "Collins 2024", "doi": "10.1136/bmj-2023-078378", "n_items": 27, "scope": "prediction models"},
    "TRIPOD-LLM": {
        "tag": "LLM25",
        "first_author_year": "Gallifant 2025",
        "doi": "10.1038/s41591-024-03425-5",
        "n_items": 19,
        "scope": "language-model studies (main items)",
    },
}
CHECKLIST_STATEMENT = "The platform never states that a checklist is satisfied; each row is for the authors to assess."
ITEM_TEXT = "UNVERIFIED: item text not read here; open the linked standard"
NO_PINS = "No resource pins were recorded for this run."
_KEY = re.compile(r"^[A-Za-z][A-Za-z0-9_:-]{0,39}$")
_DOI = re.compile(r"^10\.\d{4,9}/\S+$")


def checklist(standard: str) -> dict[str, Any]:
    """The link-out skeleton of one standard (`STANDARD_UNKNOWN` for any other)."""
    info = STANDARDS.get(standard)
    if info is None:
        raise ExtRefused("STANDARD_UNKNOWN")
    return {
        "schema": "udp.report_ext.s17_checklist/1",
        "research_use_only": True,
        "standard": standard,
        "reference_tag": info["tag"],
        "link": f"https://doi.org/{info['doi']}",
        "scope": info["scope"],
        "n_items": info["n_items"],
        "statement": CHECKLIST_STATEMENT,
        "licence_status": "UNVERIFIED",
        "items": [{"n": n, "text": ITEM_TEXT, "status": "NOT_ASSESSED", "report_section": None} for n in range(1, info["n_items"] + 1)],
    }


def _pin_sentence(pin: Mapping[str, Any]) -> str:
    age = (pin.get("age_days_at_asof") or {}).get("value")
    tail = f", {age} days before the as-of date" if isinstance(age, int) and not isinstance(age, bool) else ""
    return f"{pin['attribution']}: version {pin['version_label']}, released {pin['published_at']}{tail}."


def render_methods(report: Mapping[str, Any]) -> dict[str, Any]:
    """The methods block of `report`: text, the lines it was built from and the author-only items.

    Refuses with `REPORT_SHAPE`, `PIN_FIELD_MISSING` or `METHODS_LINT`.
    """
    if not isinstance(report, Mapping):
        raise ExtRefused("REPORT_SHAPE")
    header, pins, methods = report.get("header"), report.get("pins"), report.get("methods")
    if not isinstance(header, Mapping) or not isinstance(pins, list) or not isinstance(methods, Mapping) or not isinstance(methods.get("stages"), list):
        raise ExtRefused("REPORT_SHAPE")
    if any(not isinstance(p, Mapping) or not all(isinstance(p.get(k), str) for k in ("attribution", "version_label", "published_at")) for p in pins):
        raise ExtRefused("PIN_FIELD_MISSING")
    cascade = report.get("cascade")
    ledger = (cascade.get("stage_ledger") if isinstance(cascade, Mapping) else None) or []
    rows_ok = isinstance(ledger, list) and all(isinstance(r, Mapping) and isinstance(r.get("stage"), str) for r in [*methods["stages"], *ledger])
    rows_ok = rows_ok and all(isinstance(r.get("status"), str) for r in methods["stages"]) and all(isinstance(r.get("guarantee"), str) for r in ledger)
    if not rows_ok:
        raise ExtRefused("REPORT_SHAPE")
    stage_lines = [
        f"{st['stage']}: status {st['status']}" + (f", model {st['model_version']}" if st.get("model_version") else "") + "." for st in methods["stages"]
    ]
    guarantees = ledger
    guar_lines = [f"{g['stage']}: guarantee {g['guarantee']}" + (f", {g['n_cal']} calibration cases" if g.get("n_cal") else "") + "." for g in guarantees]
    states: dict[str, int] = {}
    for row in (report.get("coverage") or {}).get("rows", []):
        states[str(row.get("state"))] = states.get(str(row.get("state")), 0) + 1
    n_abstain = len(report.get("abstention_ledger") or [])
    lines = {
        "versions": [_pin_sentence(p) for p in pins] or [NO_PINS],
        "stages": stage_lines,
        "calibration": guar_lines + ["Guarantees are listed as the stages reported them and were not composed."],
        "missing_data": [f"Coverage state {k}: {v} gene row(s)." for k, v in sorted(states.items())]
        or ["No coverage source was supplied, so coverage is unknown."],
        "abstentions": [f"The report lists {n_abstain} ledger entr{'y' if n_abstain == 1 else 'ies'} for abstentions, gaps and limits."],
    }
    text = "\n".join(f"{k}: {line}" for k, group in lines.items() for line in group)
    if scan_text(text):
        raise ExtRefused("METHODS_LINT")
    return {
        "schema": "udp.report_ext.s17_methods/1",
        "research_use_only": True,
        "case_id": header.get("case_id"),
        "lines": lines,
        "text": text,
        "author_only_items": list(methods.get("author_only_items") or []),
        "content_digest": header.get("content_sha256"),
    }


def render_references(rows: Iterable[Mapping[str, Any]]) -> str:
    """A BibTeX file from rows with `key`, `doi` and optional `author`, `year`, `note`; refuses a bad key or DOI (`REFERENCE_INVALID`). Sorted by key."""
    entries = []
    for row in rows:
        if not isinstance(row, Mapping) or not _KEY.match(str(row.get("key", ""))) or not _DOI.match(str(row.get("doi", ""))):
            raise ExtRefused("REFERENCE_INVALID")
        fields = [("doi", row["doi"])] + [
            (k, row[k]) for k in ("author", "year", "note") if isinstance(row.get(k), (str, int)) and not isinstance(row.get(k), bool)
        ]
        if any(re.search(r"[{}\\]", str(v)) for _, v in fields):
            raise ExtRefused("REFERENCE_INVALID")
        entries.append((row["key"], "@misc{%s,\n%s\n}\n" % (row["key"], ",\n".join(f"  {k} = {{{v}}}" for k, v in fields))))
    return "\n".join(text for _, text in sorted(entries))


def standard_references() -> list[dict[str, str]]:
    """The reference rows of the two checklists, as the S17 reference list gives them (first author and year, DOI); titles were not read here."""
    return [
        {
            "key": v["tag"],
            "doi": v["doi"],
            "author": v["first_author_year"].split()[0],
            "year": v["first_author_year"].split()[1],
            "note": "first author and year from the S17 reference list; title not read here",
        }
        for v in STANDARDS.values()
    ]


__all__ = ["CHECKLIST_STATEMENT", "STANDARDS", "checklist", "render_methods", "render_references", "standard_references"]
