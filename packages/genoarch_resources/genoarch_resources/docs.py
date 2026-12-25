"""Generate ``docs/LICENCE_REGISTER.md`` from a register, and check that the committed copy is current.

The output is a pure function of the register: rows in natural id order, no timestamps, no host or path names, so the same
register files always give the same bytes. The check (``check_licence_register``) is the guard A10 section 7.4 calls
``test_licence_register_matches_docs`` and ENG01 calls ENG-005: it fails when the document and the register files drift apart.
"""

import difflib
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from .conflicts import natural_key
from .enums import LicenceClass, OwnerActionKind, Status
from .models import Resource
from .register import Register

MARKER = (
    "<!-- GENERATED FILE: do not edit by hand. Regenerate with `python -m genoarch_resources gen-docs`; "
    "`python -m genoarch_resources check` fails when this file is out of date. -->"
)
LICENCE_TEXT_LIMIT = 160
NOT_RECORDED = "not recorded"


def _cell(text: Optional[str], limit: Optional[int] = None) -> str:
    """One Markdown table cell: whitespace collapsed, pipes escaped, optionally shortened."""
    flat = " ".join((text or "").split())
    if limit is not None and len(flat) > limit:
        flat = flat[: limit - 3].rstrip() + "..."
    return flat.replace("|", "\\|")


def count_rows(count: int) -> str:
    """``1 row`` or ``3 rows``."""
    return f"{count} row" if count == 1 else f"{count} rows"


def _link(url: Optional[str]) -> str:
    return f"<{url}>" if url else NOT_RECORDED


def md_table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> List[str]:
    """Lines of a Markdown table."""
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return lines


def text_table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> List[str]:
    """Lines of a plain-text table with columns padded to the widest cell."""
    widths = [len(h) for h in headers]
    for row in rows:
        for i, value in enumerate(row):
            widths[i] = max(widths[i], len(value))

    def line(values: Sequence[str]) -> str:
        return "  ".join(value.ljust(widths[i]) for i, value in enumerate(values)).rstrip()

    return [line(headers), "  ".join("-" * w for w in widths)] + [line(row) for row in rows]


def class_label(resource: Resource) -> str:
    """``OPEN_CC_BY (B)``: the register class with the A10 platform letter."""
    return f"{resource.licence_class} ({resource.platform_class})"


def status_label(resource: Resource) -> str:
    """The status; CANDIDATE rows are marked UNVERIFIED because their terms were not read from the provider."""
    return f"**UNVERIFIED** ({resource.status})" if resource.status is Status.CANDIDATE else str(resource.status)


def class_counts_by_source(register: Register) -> Tuple[List[str], List[List[str]]]:
    """Headers and rows of the licence-class table: one column per source file and a total."""
    files: List[str] = []
    for resource in register:
        name = resource.source_file or "(no file)"
        if name not in files:
            files.append(name)
    files.sort(key=natural_key)
    counts: Dict[Tuple[LicenceClass, str], int] = {}
    for resource in register:
        key = (resource.licence_class, resource.source_file or "(no file)")
        counts[key] = counts.get(key, 0) + 1
    headers = ["Licence class", "Platform class"] + files + ["All"]
    rows: List[List[str]] = []
    for member in LicenceClass:
        per_file = [counts.get((member, name), 0) for name in files]
        rows.append([str(member), member.platform_class] + [str(n) for n in per_file] + [str(sum(per_file))])
    rows.append(["Total", ""] + [str(sum(1 for r in register if (r.source_file or "(no file)") == name)) for name in files] + [str(len(register))])
    return headers, rows


def render_licence_register(register: Register) -> str:
    """The full Markdown document for ``register``."""
    out: List[str] = [MARKER, "", "# Licence register", ""]
    out.append(
        "This file lists every resource row of the register files named under Sources: licence class, cost, commercial-use status, status, "
        "the evidence URL and the date the terms were read. It is information for the project owner, not legal advice, and everything "
        "here is for research use only."
    )
    out.append("")
    out.append(
        "Platform class letters (A10 section 4.1, SF5 section 4.2): A public domain, B attribution, C share-alike, D restricted, "
        "U unresolved, which fails closed. Rows whose status is CANDIDATE are marked **UNVERIFIED**: their terms were not read from the "
        f"provider's own page, so nothing may rely on them yet. Licence text longer than {LICENCE_TEXT_LIMIT} characters is shortened here; "
        "the register file holds the full text."
    )
    out.append("")

    out += ["## Sources", ""]
    sources = sorted(register.sources, key=lambda s: natural_key(s.file))
    out += md_table(["File", "Layout", "Rows", "SHA-256"], [[_cell(s.file), s.dialect, str(s.rows), f"`{s.sha256}`"] for s in sources])
    out.append("")

    out += ["## Summary", "", f"Rows in total: {len(register)}.", ""]
    headers, rows = class_counts_by_source(register)
    out += md_table(headers, [[_cell(c) for c in row] for row in rows])
    out.append("")
    statuses = register.counts_by_status()
    kinds = register.counts_by_kind()
    out += md_table(["Status", "Rows"], [[name, str(n)] for name, n in statuses.items()])
    out.append("")
    out += md_table(["Kind", "Rows"], [[name, str(n)] for name, n in kinds.items()])
    out.append("")

    unverified = [r for r in register if r.status is Status.CANDIDATE]
    out += ["## Rows marked UNVERIFIED", ""]
    if unverified:
        out.append(f"Rows with status CANDIDATE: {len(unverified)}.")
        out.append("")
        out += md_table(["Id", "Resource", "Licence class", "Evidence URL"], [[r.id, _cell(r.name), class_label(r), _link(r.evidence_url)] for r in unverified])
    else:
        out.append("None.")
    out.append("")

    actions = register.owner_actions()
    out += ["## Owner actions", ""]
    out.append("Rows that wait for a person. This package lists them; it never accepts terms, applies for access or contacts anyone.")
    out.append("")
    if actions:
        decide = sum(1 for a in actions if a.kind is OwnerActionKind.DECIDE_OR_AGREE)
        out.append(
            f"Rows waiting for a person: {len(actions)}. By action: {OwnerActionKind.DECIDE_OR_AGREE} {decide}; "
            f"{OwnerActionKind.READ_AND_RECORD_TERMS} {len(actions) - decide}."
        )
        out.append("")
        out += md_table(
            ["Id", "Resource", "Action", "Licence class", "Read first"],
            [[a.resource_id, _cell(a.name), str(a.kind), str(a.licence_class), _link(a.evidence_url or a.landing_url)] for a in actions],
        )
    else:
        out.append("None.")
    out.append("")

    out += ["## Register", ""]
    out += md_table(
        ["Id", "Resource", "Kind", "Class", "Cost", "Commercial", "Status", "Verified on", "Evidence URL", "Licence as recorded"],
        [
            [
                r.id,
                _cell(r.name),
                str(r.kind),
                class_label(r),
                str(r.cost),
                str(r.commercial_use),
                status_label(r),
                r.verified_on.isoformat() if r.verified_on else NOT_RECORDED,
                _link(r.evidence_url),
                _cell(r.licence, LICENCE_TEXT_LIMIT),
            ]
            for r in register
        ],
    )
    out.append("")

    rules = sorted(register.rules, key=lambda rule: natural_key(rule.rule_id))
    out += ["## Conflict rules", ""]
    out.append(
        "Curated rules used by `Register.licence_conflicts`. Each restates a condition from the register row it names; "
        "checks derived from the fields of every row (licence class, commercial use, status, kind) apply in addition."
    )
    out.append("")
    if rules:
        out += md_table(
            ["Rule", "Source row", "Applies to", "Severity", "Code", "Message"],
            [
                [
                    r.rule_id,
                    r.source_row,
                    ", ".join(sorted(str(u) for u in r.intended_uses)) or "ANY",
                    str(r.severity),
                    r.code,
                    _cell(r.message),
                ]
                for r in rules
            ],
        )
    else:
        out.append("None.")
    inactive = len(register.inactive_rules)
    if inactive:
        out += ["", f"Inactive rules (their source row is not in these register files): {inactive}."]
    out.append("")
    return "\n".join(out)


def write_licence_register(register: Register, path: Path) -> None:
    """Write the document to ``path`` with LF line endings, creating the folder if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(render_licence_register(register))


def check_licence_register(register: Register, path: Path, *, context_lines: int = 40) -> Tuple[bool, str]:
    """Compare the committed document with a fresh one. Returns ``(ok, message)``; the message holds a short diff when they differ."""
    if not path.is_file():
        return False, f"{path} does not exist; run `python -m genoarch_resources gen-docs`"
    committed = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    fresh = render_licence_register(register)
    if committed == fresh:
        return True, f"{path} is current ({count_rows(len(register))})"
    diff = list(difflib.unified_diff(committed.splitlines(), fresh.splitlines(), fromfile="committed", tofile="generated", lineterm="", n=1))
    shown = diff[:context_lines]
    more = len(diff) - len(shown)
    if more > 0:
        shown.append(f"... {more} more diff lines")
    return False, f"{path} is out of date; run `python -m genoarch_resources gen-docs`\n" + "\n".join(shown)
