#!/usr/bin/env python3
"""Validate a literature TSV (or the JSON built from it) against the record schema of the library.

Usage: python scripts/validate_literature.py <records.tsv | literature.json>

Importable: read_tsv, validate_rows, validate_tsv, validate_document, first_author, split_authors, link_url, normalise_doi.
Exit status 0 when no error is found, 1 otherwise; every error names the line (TSV) or entry (JSON) it belongs to.

DOIs are stored and shown with plain parentheses. A TSV that spells them in web-address form is read with plain ones (normalise_doi), and a
JSON entry that still holds the encoded form is an error.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

HEADER = ["id", "topic", "role", "year", "authors", "title", "venue", "volume", "issue", "pages", "doi", "pmid", "pmcid", "pub_type",
          "access", "license_note", "note", "note_basis", "verified_utc", "verified_route", "seed_source", "flags"]
OMITTED_FROM_JSON = ("seed_source", "verified_route")  # kept in the TSV for the audit trail, not published
JSON_FIELDS = [f for f in HEADER if f not in OMITTED_FROM_JSON]

TOPICS = ["RESOURCES", "PRIORITIZATION", "LANGUAGE_MODELS", "CALIBRATION", "PROGRAMS", "EVALUATION"]
ROLES = ["Method", "Resource", "Benchmark", "Evaluation study", "Review", "Guideline or standard", "Program report", "Commentary"]
PUB_TYPES = ["Journal Article", "Review", "Preprint", "Conference Paper", "Book", "Guideline", "Other"]
ACCESS = ["PMC_FREE", "PUBLISHER_OA", "PREPRINT_FREE", "SUBSCRIPTION_OR_UNKNOWN"]
FREE_ACCESS = ("PMC_FREE", "PUBLISHER_OA", "PREPRINT_FREE")
NOTE_BASIS = ["title", "abstract", "title+abstract"]
MIN_YEAR, MAX_YEAR = 1950, 2026
MAX_NOTE_WORDS = 25

ID_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
ENCODED_PAREN_RE = re.compile(r"%2[89]")  # a parenthesis written in web-address form; never part of a stored DOI
PMID_RE = re.compile(r"^\d+$")
PMCID_RE = re.compile(r"^PMC\d+$")
ARXIV_RE = re.compile(r"^(?:\d{4}\.\d{4,5}(?:v\d+)?|[a-z]+(?:-[a-z]+)*(?:\.[A-Z]{2})?/\d{7}(?:v\d+)?)$")
UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
FLAG_RES = [re.compile(p) for p in (r"^TITLE_HAS_R-DISEASE$", r"^ERRATUM$", r"^NO_ABSTRACT$", r"^PREPRINT_OF_PMID:\d+$",
                                    r"^ALSO:(?:%s)$" % "|".join(TOPICS), r"^ARXIV:\S+$")]
BANNED_NOTE_RE = re.compile(r"\b(?:first|novel|best|state[- ]of[- ]the[- ]art|outperform(?:s|ed|ing)?|superior|breakthrough|cure[sd]?)\b", re.I)
# The subject-class phrase and its relatives, written so that the phrase is not spelled in this file.
SUBJECT_CLASS_RE = re.compile(r"\bra[r]e\b(?:\W+\w+){0,3}?\W+diseases?\b|\borph[a]n\b|\bultra[- ]?ra[r]e\b", re.I)

# Link helper mirror: web/js/literature.js builds the same URLs from the same fields.
URL_SAFE = "!'()*"  # the characters encodeURIComponent leaves alone


def split_authors(authors: str) -> list[str]:
    """Authors as listed: separated by semicolons when any appears, otherwise by commas."""
    parts = re.split(r"\s*;\s*" if ";" in authors else r"\s*,\s*", authors.strip())
    return [p for p in parts if p]


def first_author(authors: str) -> str:
    parts = split_authors(authors)
    return parts[0] if parts else ""


def arxiv_id(flags: str) -> str:
    for f in (x.strip() for x in flags.split(";")):
        if f.startswith("ARXIV:"):
            return f[len("ARXIV:"):]
    return ""


def normalise_doi(doi: str) -> str:
    """A DOI as it is stored and shown: parentheses written in web-address form become ( and ); every other character is kept as it is."""
    return doi.replace("%28", "(").replace("%29", ")")


def link_url(kind: str, rec: dict) -> str | None:
    """URL for kind in doi, pubmed, pmc, arxiv; None when the field is absent or malformed."""
    if kind == "doi":
        v = str(rec.get("doi") or "")
        return "https://doi.org/" + "/".join(quote(p, safe=URL_SAFE) for p in v.split("/")) if DOI_RE.match(v) else None
    if kind == "pubmed":
        v = str(rec.get("pmid") or "")
        return f"https://pubmed.ncbi.nlm.nih.gov/{v}/" if PMID_RE.match(v) else None
    if kind == "pmc":
        v = str(rec.get("pmcid") or "")
        return f"https://pmc.ncbi.nlm.nih.gov/articles/{v}/" if PMCID_RE.match(v) else None
    if kind == "arxiv":
        v = arxiv_id(str(rec.get("flags") or ""))
        return "https://arxiv.org/abs/" + "/".join(quote(p, safe=URL_SAFE) for p in v.split("/")) if ARXIV_RE.match(v) else None
    raise ValueError(kind)


def normalise_title(title: str) -> str:
    return re.sub(r"[^0-9a-z]+", " ", title.casefold()).strip()


def read_tsv(path: str | Path) -> tuple[list[str], list[dict], list[str]]:
    """Header, rows as dicts, and structural errors (blank lines, wrong column count, control characters)."""
    text = Path(path).read_text(encoding="utf-8-sig")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    lines = [ln[:-1] if ln.endswith("\r") else ln for ln in lines]
    if not lines:
        return [], [], ["the file is empty"]
    header = lines[0].split("\t")
    rows: list[dict] = []
    errors: list[str] = []
    for n, line in enumerate(lines[1:], start=2):
        if not line.strip():
            errors.append(f"line {n}: blank line")
            continue
        cells = line.split("\t")
        if len(cells) != len(header):
            errors.append(f"line {n}: {len(cells)} fields, the header has {len(header)}")
            continue
        row = dict(zip(header, cells))
        if "doi" in row:
            row["doi"] = normalise_doi(row["doi"])
        row["_line"] = n
        rows.append(row)
    return header, rows, errors


def _where(row: dict, i: int) -> str:
    return f"line {row['_line']}" if "_line" in row else f"entry {i + 1}"


def check_note(note: str) -> list[str]:
    errs = []
    words = note.split()
    if not words:
        return ["note is empty"]
    if len(words) > MAX_NOTE_WORDS:
        errs.append(f"note has {len(words)} words, the limit is {MAX_NOTE_WORDS}")
    if re.search(r"\d", note):
        errs.append("note contains a digit")
    m = BANNED_NOTE_RE.search(note)
    if m:
        errs.append(f"note contains the banned word {m.group(0)!r}")
    if SUBJECT_CLASS_RE.search(note):
        errs.append("note contains a banned subject-class phrase")
    return errs


def validate_row(row: dict) -> list[str]:
    """Errors of one record (TSV row or JSON entry); the keys seed_source and verified_route are optional."""
    errs: list[str] = []
    g = lambda k: row.get(k, "")  # noqa: E731
    sg = lambda k: "" if row.get(k) is None else str(row.get(k, ""))  # noqa: E731
    for k in HEADER:
        v = sg(k)
        if CONTROL_RE.search(v):
            errs.append(f"{k} contains a control character (tab, newline or other)")
        elif v != v.strip():
            errs.append(f"{k} has leading or trailing whitespace")
    for k in ("id", "topic", "role", "year", "authors", "title", "venue", "pub_type", "access", "note", "note_basis", "verified_utc"):
        if not sg(k).strip():
            errs.append(f"{k} is missing")
    if sg("id") and not ID_RE.match(sg("id")):
        errs.append(f"id {sg('id')!r} has characters outside A-Z a-z 0-9 . _ -")
    if sg("topic") and sg("topic") not in TOPICS:
        errs.append(f"topic {sg('topic')!r} is not one of {TOPICS}")
    if sg("role") and sg("role") not in ROLES:
        errs.append(f"role {sg('role')!r} is not one of {ROLES}")
    if sg("pub_type") and sg("pub_type") not in PUB_TYPES:
        errs.append(f"pub_type {sg('pub_type')!r} is not one of {PUB_TYPES}")
    if sg("access") and sg("access") not in ACCESS:
        errs.append(f"access {sg('access')!r} is not one of {ACCESS}")
    if sg("note_basis") and sg("note_basis") not in NOTE_BASIS:
        errs.append(f"note_basis {sg('note_basis')!r} is not one of {NOTE_BASIS}")
    y = g("year")
    if isinstance(y, bool) or not (isinstance(y, int) or (isinstance(y, str) and re.fullmatch(r"\d{4}", y))):
        if sg("year"):
            errs.append(f"year {y!r} is not an integer")
    elif not MIN_YEAR <= int(y) <= MAX_YEAR:
        errs.append(f"year {y} is outside {MIN_YEAR} to {MAX_YEAR}")
    if sg("doi") and not DOI_RE.match(sg("doi")):
        errs.append(f"doi {sg('doi')!r} does not match 10.<4-9 digits>/<no whitespace>")
    if ENCODED_PAREN_RE.search(sg("doi")):
        errs.append(f"doi {sg('doi')!r} holds a parenthesis in web-address form; store it as ( or )")
    if sg("pmid") and not PMID_RE.match(sg("pmid")):
        errs.append(f"pmid {sg('pmid')!r} is not digits only")
    if sg("pmcid") and not PMCID_RE.match(sg("pmcid")):
        errs.append(f"pmcid {sg('pmcid')!r} does not match PMC<digits>")
    if sg("verified_utc"):
        if not UTC_RE.match(sg("verified_utc")):
            errs.append(f"verified_utc {sg('verified_utc')!r} is not ISO-8601 UTC with Z (YYYY-MM-DDTHH:MM:SSZ)")
        else:
            try:
                datetime.strptime(sg("verified_utc"), "%Y-%m-%dT%H:%M:%SZ")
            except ValueError:
                errs.append(f"verified_utc {sg('verified_utc')!r} is not a valid date and time")
    if sg("note"):
        errs += check_note(sg("note"))
    flags = [f for f in sg("flags").split(";") if f != ""] if sg("flags") else []
    for f in flags:
        if f == "RETRACTION_NOTICE_FOUND":
            errs.append("flag RETRACTION_NOTICE_FOUND: retracted work is excluded from the library")
        elif not any(rx.match(f) for rx in FLAG_RES):
            errs.append(f"flag {f!r} is not a known flag")
    axv = arxiv_id(sg("flags"))
    if axv and not ARXIV_RE.match(axv):
        errs.append(f"flag ARXIV:{axv} is not an arXiv identifier")
    if sg("title") and SUBJECT_CLASS_RE.search(sg("title")) and "TITLE_HAS_R-DISEASE" not in flags:
        errs.append("title contains a banned subject-class phrase and lacks the flag TITLE_HAS_R-DISEASE")
    if not (sg("doi") or sg("pmid") or axv):
        errs.append("the record has no doi, pmid or ARXIV flag, so it cannot be linked")
    if sg("pmcid") and sg("access") and sg("access") != "PMC_FREE":
        errs.append("a record with a pmcid must have access PMC_FREE")
    if sg("access") == "PMC_FREE" and not sg("pmcid"):
        errs.append("access PMC_FREE requires a pmcid")
    return errs


def validate_rows(rows: list[dict]) -> list[str]:
    """Errors of every record plus the uniqueness of id, pmid, doi and normalised title across the list."""
    errors: list[str] = []
    seen: dict[str, dict[str, int]] = {"id": {}, "pmid": {}, "doi": {}, "title": {}}
    for i, row in enumerate(rows):
        where = _where(row, i)
        errors += [f"{where}: {e}" for e in validate_row(row)]
        keys = {"id": str(row.get("id") or ""), "pmid": str(row.get("pmid") or ""), "doi": str(row.get("doi") or "").lower(),
                "title": normalise_title(str(row.get("title") or ""))}
        for name, key in keys.items():
            if not key:
                continue
            if key in seen[name]:
                errors.append(f"{where}: duplicate {name} {key!r} (first at {_where(rows[seen[name][key]], seen[name][key])})")
            else:
                seen[name][key] = i
    return errors


def validate_tsv(path: str | Path) -> tuple[list[dict], list[str]]:
    header, rows, errors = read_tsv(path)
    if header != HEADER:
        errors.insert(0, f"header differs from the schema: expected {HEADER}, found {header}")
        return rows, errors
    return rows, errors + validate_rows(rows)


def sort_key(rec: dict) -> tuple:
    return (-int(rec["year"]), first_author(str(rec["authors"])).casefold(), str(rec["id"]))


def validate_document(doc: dict) -> list[str]:
    """Errors of a built literature.json: key order, record fields, counts, last_checked_utc and sort order."""
    errs: list[str] = []
    if not isinstance(doc, dict) or list(doc) != ["meta", "entries"]:
        return ["the document must be an object with the keys meta and entries, in that order"]
    meta, entries = doc["meta"], doc["entries"]
    keys = ["schema_version", "generated_utc", "record_count", "counts_by_topic", "counts_by_role", "last_checked_utc", "second_pass", "statement_version"]
    if list(meta) != keys:
        errs.append(f"meta keys must be {keys}, found {list(meta)}")
        return errs
    if meta["schema_version"] != 1 or meta["statement_version"] != 1:
        errs.append("schema_version and statement_version must be 1")
    if not isinstance(meta["second_pass"], bool):
        errs.append("second_pass must be a boolean")
    if not isinstance(meta["generated_utc"], str) or not UTC_RE.match(meta["generated_utc"]):
        errs.append("generated_utc must be ISO-8601 UTC with Z")
    for i, e in enumerate(entries):
        if list(e) != JSON_FIELDS:
            errs.append(f"entry {i + 1}: fields must be {JSON_FIELDS} in that order")
        if not isinstance(e.get("year"), int):
            errs.append(f"entry {i + 1}: year must be an integer")
    if errs:
        return errs
    errs += validate_rows(entries)
    if meta["record_count"] != len(entries):
        errs.append(f"record_count {meta['record_count']} differs from {len(entries)} entries")
    if meta["counts_by_topic"] != {t: sum(1 for e in entries if e["topic"] == t) for t in TOPICS}:
        errs.append("counts_by_topic differs from the entries")
    if meta["counts_by_role"] != {r: sum(1 for e in entries if e["role"] == r) for r in ROLES}:
        errs.append("counts_by_role differs from the entries")
    latest = max((e["verified_utc"] for e in entries), default=None)
    if meta["last_checked_utc"] != latest:
        errs.append(f"last_checked_utc {meta['last_checked_utc']!r} differs from the latest verified_utc {latest!r}")
    if entries and [e["id"] for e in entries] != [e["id"] for e in sorted(entries, key=sort_key)]:
        errs.append("entries are not sorted by year descending, first author, id")
    return errs


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    path = Path(argv[1])
    if path.suffix == ".json":
        errors = validate_document(json.loads(path.read_text(encoding="utf-8")))
        count = len(json.loads(path.read_text(encoding="utf-8")).get("entries", []))
    else:
        rows, errors = validate_tsv(path)
        count = len(rows)
    for e in errors:
        print(e)
    print(f"{count} records, {len(errors)} errors")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
