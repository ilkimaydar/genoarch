"""Exports of a dossier version as notes, references or a lab-notebook structure (SL08 4.4, backlog tasks 9, 10 and 11).

Every builder is a pure function of stored records: no network, no key, no clock. Each takes the `audit_seq` that the export ledger returned when the
export was authorised and writes it into its manifest; each file opens with the research-use-only banner and the attribution strings of the resources
that were used (A10 `attribution_req`, copied exactly); class D content is id and link only and class C carries its CC BY-SA label (`licensing`).
Notes and decisions appear only when the caller toggles them on, and then only case-scope notes (a private note never leaves).

What was not checked against the original text: Obsidian's forbidden file-name characters (the spec did not read them; names here use letters, digits,
space and hyphen only), the RIS standard (the original is not available; the syntax is from a secondary read), the ELN file format (read from the
spec's stored page notes only) and nbformat (no validator is installed; `check_notebook` is this package's own structural check).
"""

from __future__ import annotations

import io
import json
import re
import zipfile
from collections.abc import Mapping, Sequence
from typing import Any, Optional

from genoarch_prov import CONTEXTS
from genoarch_schema import canonical_json
from pydantic import Field

from .hashing import sha256_text
from .licensing import attribution_lines, export_view
from .models import Decision, DossierVersion, IsoDate, Note, S15Item, Text, _Model
from .vocab import RUO_NOTICE

__all__ = [
    "Reference",
    "build_review_crate",
    "check_notebook",
    "check_obsidian_links",
    "evidence_tsv",
    "export_bibtex",
    "export_eln",
    "export_notebook",
    "export_obsidian",
    "export_ris",
    "safe_name",
    "zip_bytes",
]

_NAME_BAD = re.compile(r"[^A-Za-z0-9 -]+")
_ZIP_DATE = (1980, 1, 1, 0, 0, 0)


def safe_name(text: str) -> str:
    """A file name stem of letters, digits, space and hyphen (SL08 4.4); anything else becomes a hyphen, runs are squeezed."""
    cleaned = re.sub(r"-{2,}", "-", _NAME_BAD.sub("-", text)).strip(" -")
    return cleaned or "item"


def zip_bytes(files: Mapping[str, str | bytes]) -> bytes:
    """A deterministic zip: sorted names, a fixed time stamp and fixed attributes, so the same files always give the same bytes."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, date_time=_ZIP_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            data = files[name]
            archive.writestr(info, data.encode("utf-8") if isinstance(data, str) else data)
    return buffer.getvalue()


def _banner(items: Sequence[S15Item]) -> list[str]:
    lines = [f"> {RUO_NOTICE}"]
    lines += [f"> {line}" for line in attribution_lines(tuple(items))]
    return lines


def _block_ids(keys: Sequence[str]) -> dict[str, str]:
    """`ev-` plus the shortest prefix of the item key (at least 6 characters) that is unique among `keys` (SL08 4.4 block links)."""
    out: dict[str, str] = {}
    for key in keys:
        size = 6
        while sum(1 for other in keys if other.startswith(key[:size])) > 1 and size < 64:
            size += 1
        out[key] = "ev-" + key[:size]
    return out


def evidence_tsv(items: Sequence[S15Item]) -> str:
    """The `evidence.tsv` bundled with a notebook or a crate: one row per item, class D reduced to id and link, tabs and line breaks removed from values."""

    def cell(value: Any) -> str:
        return re.sub(r"[\t\r\n]+", " ", "" if value is None else (value if isinstance(value, str) else canonical_json(value)))

    header = ["item_key", "stage", "subject", "predicate", "object", "source", "value", "label", "licence_class", "licence_label", "link"]
    rows = ["\t".join(header)]
    for item in sorted(items, key=lambda i: i.key()):
        view = export_view(item)
        rows.append("\t".join(cell(view.get(name)) for name in header))
    return "\n".join(rows) + "\n"


# ----------------------------------------------------------------------------------------------------------------------------- Obsidian


def export_obsidian(
    version: DossierVersion,
    items: Sequence[S15Item],
    *,
    audit_seq: int,
    review_state: str,
    decisions: Sequence[Decision] = (),
    notes: Sequence[Note] = (),
    include_notes: bool = False,
) -> dict[str, str]:
    """An Obsidian folder as `{path: text}`: one index note and one note per candidate (a distinct item subject), block links from `item_key`."""
    root = safe_name(f"Dossier {version.case_id} {version.version_id}")
    created = version.assembled_at[:10]
    by_subject: dict[str, list[S15Item]] = {}
    for item in sorted(items, key=lambda i: i.key()):
        by_subject.setdefault(item.subject, []).append(item)
    names = {subject: safe_name(f"Candidate {subject}") for subject in by_subject}
    if len(set(names.values())) != len(names):
        raise ValueError("EX-01: two candidates give the same file name")
    visible = [n for n in notes if include_notes and n.scope == "case"]
    decided = {(d.subject.gene): d for d in decisions}

    def front(title: str, extra: dict[str, str]) -> list[str]:
        lines = ["---", f'title: "{title}"', "status: draft", f"created: {created}", "tags: [dossier, research-use-only]"]
        lines += [f"{key}: {value}" for key, value in extra.items()]
        return lines + ["---"]

    meta = {"case": version.case_id, "version": version.version_id, "asof": version.knowledge_asof or "not-stated", "review_state": review_state}
    files: dict[str, str] = {}
    index = front(f"Index {version.case_id} {version.version_id}", meta) + ["", f"# Dossier {version.case_id} {version.version_id}", ""] + _banner(items)
    index += [
        "",
        "## Manifest",
        "",
        f"- content hash: {version.content_sha256}",
        f"- audit sequence: {audit_seq}",
        f"- pins digest: {version.pins_digest}",
        f"- items: {len(items)}",
        "",
        "## Candidates",
        "",
    ]
    for subject, group in by_subject.items():
        ids = _block_ids([item.key() for item in group])
        verdict = decided[subject].decision if subject in decided else "no decision recorded"
        index.append(f"- [[{names[subject]}]] ({verdict})")
        for item in group:
            index.append(f"  - [[{names[subject]}#^{ids[item.key()]}]] {item.predicate}")
        note_lines = front(f"Candidate {subject}", meta) + ["", f"# Candidate {subject}", ""] + _banner(group) + ["", "## Evidence", ""]
        for item in group:
            view = export_view(item)
            text = f"- {item.stage} {item.predicate}: " + ("id and link only" if item.licence_class == "D" else canonical_json(view.get("value")))
            if item.licence_class == "C":
                text += f" ({view['licence_label']})"
            note_lines.append(f"{text} ^{ids[item.key()]}")
        if visible:
            wanted = {item.key() for item in group}
            mine = [n for n in visible if n.item_key in wanted]
            if mine:
                note_lines += ["", "## Notes", ""] + [f"- {n.author} {n.at}: {n.body or (n.tag.kind if n.tag else '')}" for n in mine]
        files[f"{root}/{names[subject]}.md"] = "\n".join(note_lines) + "\n"
    files[f"{root}/Index.md"] = "\n".join(index) + "\n"
    return files


_WIKILINK = re.compile(r"\[\[([^\]|#]+)(?:#\^([A-Za-z0-9-]+))?(?:\|[^\]]*)?\]\]")
_BLOCK_DEF = re.compile(r"\^([A-Za-z0-9-]+)\s*$", re.MULTILINE)


def check_obsidian_links(files: Mapping[str, str]) -> list[str]:
    """Problems with wikilinks and block links in an exported folder: a link to a missing note or to a block id that note does not define."""
    notes = {path.rsplit("/", 1)[-1].removesuffix(".md"): text for path, text in files.items() if path.endswith(".md")}
    problems = []
    for path, text in sorted(files.items()):
        for match in _WIKILINK.finditer(text):
            target, block = match.group(1), match.group(2)
            if target not in notes:
                problems.append(f"{path}: no note named {target}")
            elif block is not None and block not in _BLOCK_DEF.findall(notes[target]):
                problems.append(f"{path}: {target} has no block ^{block}")
    return problems


# ---------------------------------------------------------------------------------------------------------------------------- references


class Reference(_Model):
    """Stored metadata of one cited paper (`kind` article) or resource pin (`kind` dataset). Nothing is fetched; missing fields give a DOI-only entry."""

    ref_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")
    kind: str = Field(pattern=r"^(article|dataset)$")
    authors: tuple[str, ...] = ()
    title: Optional[Text] = None
    journal: Optional[Text] = None
    year: Optional[int] = Field(default=None, ge=1000, le=2999, strict=True)
    doi: Optional[str] = Field(default=None, pattern=r"^10\.[0-9]{4,9}/[^\s]+$")
    url: Optional[str] = Field(default=None, pattern=r"^https?://[^\s]+$")
    version: Optional[Text] = None
    retrieved: Optional[IsoDate] = None


def _bib_value(text: str) -> str:
    """Escape LaTeX specials inside a braced BibTeX value; unbalanced braces are refused (they would break the file)."""
    depth = 0
    for char in text:
        depth += (char == "{") - (char == "}")
        if depth < 0:
            break
    if depth != 0:
        raise ValueError("EX-02: a BibTeX value has balanced braces")
    return re.sub(r"([&%#_$])", r"\\\1", re.sub(r"[\r\n]+", " ", text))


def _complete_article(ref: Reference) -> bool:
    return bool(ref.authors and ref.title and ref.journal and ref.year)


def export_bibtex(refs: Sequence[Reference], *, version: DossierVersion, audit_seq: int) -> tuple[str, list[str]]:
    """BibTeX text and the ids that could not be written. A paper without author, title, journal and year (the `article` minimum) becomes a DOI-only `@misc`."""
    cited = f"Cited in dossier {version.content_sha256[:8]}"
    out = [f"% {RUO_NOTICE}", f"% export of {version.case_id} {version.version_id}, audit sequence {audit_seq}", ""]
    skipped: list[str] = []
    for ref in sorted(refs, key=lambda r: r.ref_id):
        fields: list[tuple[str, str]]
        if ref.kind == "article" and _complete_article(ref):
            entry = "article"
            fields = [("author", " and ".join(ref.authors)), ("title", ref.title or ""), ("journal", ref.journal or ""), ("year", str(ref.year))]
            note = cited
        elif ref.kind == "article":
            if ref.doi is None:
                skipped.append(ref.ref_id)
                continue
            entry, fields, note = "misc", [], f"DOI-only entry, stored metadata incomplete. {cited}"
        else:
            entry = "misc"
            fields = [("title", ((ref.title or ref.ref_id) + (f" (version {ref.version})" if ref.version else "")))]
            if ref.year:
                fields.append(("year", str(ref.year)))
            note = "Resource pin" + (f", retrieved {ref.retrieved}" if ref.retrieved else "") + f". {cited}"
        if ref.doi:
            fields.append(("doi", ref.doi))
        if ref.url:
            fields.append(("url", ref.url))
        fields.append(("note", note))
        body = ",\n".join(f"  {name} = {{{_bib_value(value)}}}" for name, value in fields)
        out.append(f"@{entry}{{{ref.ref_id},\n{body}\n}}\n")
    return "\n".join(out), skipped


def export_ris(refs: Sequence[Reference], *, version: DossierVersion, audit_seq: int) -> tuple[str, list[str]]:
    """RIS text, every line ending CR LF (secondary read, UNVERIFIED against the original), and the ids that could not be written."""
    cited = f"Cited in dossier {version.content_sha256[:8]}; audit sequence {audit_seq}"
    lines: list[str] = []
    skipped: list[str] = []

    def put(tag: str, value: str) -> None:
        lines.append(f"{tag}  - " + re.sub(r"[\r\n]+", " ", value))

    for ref in sorted(refs, key=lambda r: r.ref_id):
        if ref.kind == "article" and _complete_article(ref):
            put("TY", "JOUR")
            for author in ref.authors:
                put("AU", author)
            put("TI", ref.title or "")
            put("JO", ref.journal or "")
            put("PY", str(ref.year))
            note = cited
        elif ref.kind == "article":
            if ref.doi is None:
                skipped.append(ref.ref_id)
                continue
            put("TY", "JOUR")
            note = f"DOI-only entry, stored metadata incomplete. {cited}"
        else:
            put("TY", "DATA")
            put("TI", (ref.title or ref.ref_id) + (f" (version {ref.version})" if ref.version else ""))
            if ref.year:
                put("PY", str(ref.year))
            note = "Resource pin" + (f", retrieved {ref.retrieved}" if ref.retrieved else "") + f". {cited}"
        if ref.doi:
            put("DO", ref.doi)
        if ref.url:
            put("UR", ref.url)
        put("N1", note)
        lines.append("ER  - ")
    return "".join(line + "\r\n" for line in lines), skipped


# ----------------------------------------------------------------------------------------------------------------------------- notebook


def export_notebook(version: DossierVersion, items: Sequence[S15Item], *, audit_seq: int) -> tuple[str, str]:
    """A Jupyter notebook (nbformat 4.5) and its `evidence.tsv`: a markdown cell with the banner and one code cell that reads the TSV with the standard library.

    The code cell opens no network connection and uses no key. Re-running it is the user's job (G03-033 in the spec); nothing is executed here.
    """
    tsv = evidence_tsv(items)
    narrative = [
        f"# Dossier {version.case_id} {version.version_id}\n",
        "\n",
        f"{RUO_NOTICE}\n",
        "\n",
        f"Content hash `{version.content_sha256}`, audit sequence {audit_seq}, evidence items {len(items)}.\n",
    ]
    narrative += [f"\n{line}\n" for line in attribution_lines(tuple(items))]
    code = [
        "import csv\n",
        "\n",
        "with open('evidence.tsv', newline='', encoding='utf-8') as handle:\n",
        "    rows = list(csv.DictReader(handle, delimiter='\\t'))\n",
        "print(len(rows), 'evidence items')\n",
    ]
    cells = [
        {"cell_type": "markdown", "id": "cell-" + sha256_text("narrative" + version.content_sha256)[:12], "metadata": {}, "source": narrative},
        {
            "cell_type": "code",
            "execution_count": None,
            "id": "cell-" + sha256_text("evidence" + version.content_sha256)[:12],
            "metadata": {},
            "outputs": [],
            "source": code,
        },
    ]
    notebook = {
        "cells": cells,
        "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}, "language_info": {"name": "python"}},
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    return json.dumps(notebook, indent=1, sort_keys=True) + "\n", tsv


def check_notebook(text: str) -> list[str]:
    """This package's own structural check of a notebook (not nbformat's validator, which is not installed here): format numbers, unique valid cell ids."""
    problems = []
    try:
        data = json.loads(text)
    except ValueError:
        return ["not JSON"]
    if data.get("nbformat") != 4 or data.get("nbformat_minor", 0) < 5:
        problems.append("nbformat 4.5 or newer expected (cell ids need 4.5)")
    seen = set()
    for index, cell in enumerate(data.get("cells", [])):
        cid = cell.get("id")
        if not isinstance(cid, str) or re.fullmatch(r"[A-Za-z0-9_-]{1,64}", cid) is None:
            problems.append(f"cell {index}: bad id")
        elif cid in seen:
            problems.append(f"cell {index}: repeated id")
        seen.add(cid)
        if cell.get("cell_type") not in ("markdown", "code", "raw") or not isinstance(cell.get("source"), (list, str)) or "metadata" not in cell:
            problems.append(f"cell {index}: bad shape")
        if cell.get("cell_type") == "code" and ("outputs" not in cell or "execution_count" not in cell):
            problems.append(f"cell {index}: code cell lacks outputs or execution_count")
    return problems


# ----------------------------------------------------------------------------------------------------------------------------------- ELN


def export_eln(
    version: DossierVersion, items: Sequence[S15Item], *, audit_seq: int, notes: Sequence[Note] = (), include_notes: bool = False, ro_crate_version: str = "1.2"
) -> bytes:
    """An `.eln` file: a zip with one top-level folder that holds `ro-crate-metadata.json` and `evidence.tsv`; notes become Comment nodes when toggled on.

    RO-Crate 1.2 is the default because the ELN format pins it (D-SL08-6 is the owner's, and has not been decided). The context URL comes from
    `genoarch_prov.CONTEXTS`. The structure is built from the spec's stored notes on the ELN format, not from its text: UNVERIFIED until an owner-run import.
    """
    if ro_crate_version not in CONTEXTS:
        raise ValueError("EX-03: unsupported RO-Crate version")
    folder = safe_name(f"ELN {version.case_id} {version.version_id}")
    tsv = evidence_tsv(items)
    graph: list[dict[str, Any]] = [
        {
            "@id": "ro-crate-metadata.json",
            "@type": "CreativeWork",
            "about": {"@id": "./"},
            "conformsTo": {"@id": f"https://w3id.org/ro/crate/{ro_crate_version}"},
        },
        {
            "@id": "./",
            "@type": "Dataset",
            "name": f"Dossier {version.case_id} {version.version_id}",
            "description": RUO_NOTICE,
            "datePublished": version.assembled_at[:10],
            "version": version.content_sha256,
            "identifier": f"audit-seq-{audit_seq}",
            "hasPart": [{"@id": "evidence.tsv"}],
        },
        {"@id": "evidence.tsv", "@type": "File", "name": "Evidence items", "encodingFormat": "text/tab-separated-values", "sha256": sha256_text(tsv)},
    ]
    for line in attribution_lines(tuple(items)):
        graph[1].setdefault("citation", []).append(line)
    if include_notes:
        comments = []
        for note in notes:
            if note.scope != "case":
                continue
            node = {
                "@id": f"#comment-{note.note_id}",
                "@type": "Comment",
                "text": note.body or (note.tag.kind if note.tag else ""),
                "dateCreated": note.at,
                "author": {"@id": f"#author-{note.author}"},
            }
            graph.append(node)
            graph.append({"@id": f"#author-{note.author}", "@type": "Person", "name": note.author})
            comments.append({"@id": node["@id"]})
        if comments:
            graph[1]["comment"] = comments
    crate = {"@context": CONTEXTS[ro_crate_version], "@graph": graph}
    return zip_bytes({f"{folder}/ro-crate-metadata.json": json.dumps(crate, indent=2, sort_keys=True) + "\n", f"{folder}/evidence.tsv": tsv})


def build_review_crate(versions: Sequence[DossierVersion], events: Sequence[Any], *, ro_crate_version: str = "1.2") -> dict[str, Any]:
    """A review crate (SL08 4.4) as JSON-LD: `prov:wasRevisionOf` between versions, `prov:wasAttributedTo` for each sign-off, and `prov:wasInvalidatedBy`
    for a sign-off whose version was reopened. Actors appear as their pseudonymous ids only."""
    if ro_crate_version not in CONTEXTS:
        raise ValueError("EX-03: unsupported RO-Crate version")
    graph: list[dict[str, Any]] = [
        {
            "@id": "ro-crate-metadata.json",
            "@type": "CreativeWork",
            "about": {"@id": "./"},
            "conformsTo": {"@id": f"https://w3id.org/ro/crate/{ro_crate_version}"},
        },
        {
            "@id": "./",
            "@type": "Dataset",
            "name": "Review record",
            "description": RUO_NOTICE,
            "hasPart": [{"@id": f"#version-{v.version_id}"} for v in versions],
        },
    ]
    reopened = {e.version_id: e for e in events if e.from_state == "LOCKED" and e.to_state == "DRAFT"}
    for version in versions:
        node: dict[str, Any] = {
            "@id": f"#version-{version.version_id}",
            "@type": "Dataset",
            "name": f"Version {version.version_id}",
            "version": version.content_sha256,
        }
        if version.parent_id:
            node["prov:wasRevisionOf"] = {"@id": f"#version-{version.parent_id}"}
        graph.append(node)
    agents = set()
    for index, event in enumerate(e for e in events if e.to_state in ("ENDORSED", "LOCKED")):
        sign = {
            "@id": f"#signoff-{event.version_id}-{event.to_state.lower()}-{index}",
            "@type": "Entity",
            "name": f"{event.to_state} {event.version_id}",
            "prov:wasAttributedTo": {"@id": f"#agent-{event.actor}"},
            "dateCreated": event.at,
        }
        child = next((e for e in reopened.values() if any(v.version_id == e.version_id and v.parent_id == event.version_id for v in versions)), None)
        if child is not None:
            sign["prov:wasInvalidatedBy"] = {"@id": f"#reopen-{child.version_id}"}
        agents.add(event.actor)
        graph.append(sign)
    graph += [{"@id": f"#agent-{actor}", "@type": "prov:Agent", "name": actor} for actor in sorted(agents)]
    graph += [{"@id": f"#reopen-{e.version_id}", "@type": "prov:Activity", "name": f"reopen to {e.version_id}", "endTime": e.at} for e in reopened.values()]
    return {"@context": [CONTEXTS[ro_crate_version], {"prov": "http://www.w3.org/ns/prov#"}], "@graph": graph}
