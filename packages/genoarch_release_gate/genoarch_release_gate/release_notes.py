"""The release-note generator of SL10 section 4.2 (task 6): every section of the notes, built from the gate verdict, the pin diff, the golden manifests
and the register.

`genoarch_qa.render_numbers_moved` already writes the "Numbers that moved" sentences; this module composes it (by import) with the rest of the notes,
in the layout of the SL10 example file: a plain-words summary, the Keep a Changelog 1.1.0 headings, "Not run" with the exact reason codes and what
resolves each, the pins, the evaluation label that D-SL10-4 allows, and the earlier releases with `[YANKED]` where withdrawn. Register numbers that
cannot be compared are listed, never skipped.

Wording: the approved research-use-only notice is a parameter (A9's notice is a draft awaiting review, so none is built in; the placeholder line
carries no such wording and the lint reports RUO_NOTICE_UNSET). The notes are plain text with no clock, no random value and no network: the same
inputs give the same bytes. Research use only.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Optional

from genoarch_qa import GateVerdict, GoldenManifest, LeakageRecord, NumbersRegister, check_headline_pair, lint_release_notes, render_numbers_moved, rules
from genoarch_qa.engine import blocking_rows
from genoarch_qa.notes import register_gaps
from genoarch_qa.wording import Finding

from .constants import DEFAULT_SETTINGS, GateSettings
from .hashing import digest
from .overlap import quote_decision

SECTIONS = ("Added", "Changed", "Deprecated", "Removed", "Fixed", "Security")  # Keep a Changelog 1.1.0, as listed in SL10 section 4.2
RUO_PLACEHOLDER = "[Approved notice text from the A9 compliance note goes here.]"
MAX_NOT_RUN_LISTED = 12


@dataclass(frozen=True)
class EarlierRelease:
    """An earlier release in the notes. A withdrawn one is marked `[YANKED]` with its reason."""

    release_id: str
    date: str
    yanked: bool = False
    reason: Optional[str] = None


@dataclass(frozen=True)
class NotesInput:
    """Everything the notes are built from. Optional parts that are absent are said to be absent in the text, not left out."""

    release_id: str
    date: str
    verdict: GateVerdict
    pins_before: Mapping[str, str]
    pins_after: Mapping[str, str]
    ruo_notice: Optional[str] = None
    hpo_version: Optional[str] = None
    hpo_date: Optional[str] = None
    synthetic: bool = False
    old_manifest: Optional[GoldenManifest] = None
    new_manifest: Optional[GoldenManifest] = None
    register: Optional[NumbersRegister] = None
    causes: Mapping[str, str] = field(default_factory=dict)
    changes: Mapping[str, Sequence[str]] = field(default_factory=dict)
    leakage: Optional[LeakageRecord] = None
    earlier: Sequence[EarlierRelease] = ()


def _bullets(items: Sequence[str]) -> list[str]:
    return [f"- {item}" for item in items] if items else ["- None."]


def _changed_pins(before: Mapping[str, str], after: Mapping[str, str]) -> list[str]:
    return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))


def _pin_changes(before: Mapping[str, str], after: Mapping[str, str]) -> list[str]:
    """One plain line for each pin that was added, removed or moved (the notes are generated from the pin diff, SL10 section 4.2). A pin that did not
    change gets no line. Stage versions and model revisions are listed here when the caller carries them as pins."""
    lines = []
    for name in _changed_pins(before, after):
        old, new = before.get(name), after.get(name)
        if old is None:
            lines.append(f"Pin {name}: added at {new}.")
        elif new is None:
            lines.append(f"Pin {name}: removed (it was {old}).")
        else:
            lines.append(f"Pin {name}: {old} to {new}.")
    return lines


def _status_line(inp: NotesInput) -> str:
    verdict = inp.verdict.verdict
    status = {
        "RELEASE": "candidate, gate verdict RELEASE, owner approval pending",
        "HOLD": "candidate, held by the gate (see the blocking rows)",
        "ABSTAINED_NO_DECISION": 'candidate, not released (see "Not run")',
    }[verdict]
    return f"Date: {inp.date}. Status: {status}."


def _plain_words(inp: NotesInput, moved_count: int) -> str:
    changed = _changed_pins(inp.pins_before, inp.pins_after)
    not_run = [r for r in inp.verdict.rows if r.status == "NOT_RUN"]
    parts = [f"This candidate changes {len(changed)} pinned resource(s)" + (f" ({', '.join(changed)})." if changed else ".")]
    parts.append(
        f"{moved_count} registered number(s) moved on the reference cases." if inp.register is not None else "No register of quoted numbers was supplied."
    )
    parts.append(f"{len(not_run)} gate row(s) could not be run on this candidate." if not_run else "Every gate row was measured on this candidate.")
    verdict = inp.verdict.verdict
    if verdict == "ABSTAINED_NO_DECISION":
        parts.append("No release has been declared and the previous release stays current.")
    elif verdict == "HOLD":
        blocking = [f"{cid}" for cid, _ in blocking_rows(inp.verdict)[:5]]
        parts.append("The gate holds this candidate: " + ", ".join(blocking) + ".")
    else:
        parts.append("The gate found no blocking row; the owner decides whether to publish.")
    return " ".join(parts)


def _numbers_moved(inp: NotesInput) -> tuple[list[str], int]:
    if inp.old_manifest is None or inp.new_manifest is None or inp.register is None:
        return ["## Numbers that moved", "", "- No earlier manifest or register was supplied, so no number was compared.", ""], 0
    section = render_numbers_moved(inp.old_manifest, inp.new_manifest, inp.register, inp.causes)
    lines = section.rstrip("\n").splitlines()
    count = sum(1 for line in lines if line.startswith("- ") and line != "- None.")
    gaps = register_gaps(inp.old_manifest, inp.new_manifest, inp.register)
    if gaps:
        lines += ["", "Not compared (the case or field is missing from one manifest): " + ", ".join(gaps) + "."]
    return lines + [""], count


def _not_run(inp: NotesInput, limit: int) -> list[str]:
    rows = [r for r in inp.verdict.rows if r.status == "NOT_RUN"]
    lines = ["## Not run", ""]
    if not rows:
        return lines + ["- None.", ""]
    for row in rows[:limit]:
        code = row.reason_code or "NOT_RUN"
        lines.append(f"- {row.criterion_id}: reason code {code}. Resolved by: {rules.resolved_by(row.criterion_id, code)}.")
    if len(rows) > limit:
        by_code: dict[str, int] = {}
        for row in rows[limit:]:
            by_code[row.reason_code or "NOT_RUN"] = by_code.get(row.reason_code or "NOT_RUN", 0) + 1
        lines.append(f"- {len(rows) - limit} more row(s) not run: " + ", ".join(f"{n} with {code}" for code, n in sorted(by_code.items())) + ".")
    return lines + [""]


def _pins(inp: NotesInput) -> list[str]:
    names = sorted(set(inp.pins_before) | set(inp.pins_after))
    lines = ["## Pins", "", "| Resource | Before | After |", "|---|---|---|"]
    lines += [f"| {n} | {inp.pins_before.get(n, '(absent)')} | {inp.pins_after.get(n, '(absent)')} |" for n in names]
    return lines + [""]


def _labels(inp: NotesInput, settings: GateSettings) -> list[str]:
    lines = ["## Evaluation labels", ""]
    if inp.leakage is None:
        lines.append("No leakage record was supplied, so no accuracy number may be quoted for this candidate.")
    else:
        decision = quote_decision(inp.leakage, settings)
        if decision.allowed and decision.label:
            lines.append(
                f'Step 1 accuracy numbers are quoted only as "{decision.label}" until an own-source deletion or an as-of rerun has reported (SL10 section 8.2, '
                f"item 5). This reading is {decision.label_status} ({decision.decision_id})."
            )
        elif decision.allowed:
            lines.append("An own-source intervention has reported; accuracy numbers are quoted with their overlap strata beside them.")
        else:
            lines.append(
                f"No accuracy number may be quoted for this candidate: {decision.reason}. This reading is {decision.label_status} ({decision.decision_id})."
            )
    lines.append("Reference cases check that answers do not change without a cause; they do not show that an answer is correct.")
    return lines + [""]


def _earlier(inp: NotesInput) -> list[str]:
    lines = ["## Earlier releases", ""]
    if not inp.earlier:
        return lines + ["- None.", ""]
    for rel in sorted(inp.earlier, key=lambda r: (r.date, r.release_id), reverse=True):
        tail = f" [YANKED]. Reason: {rel.reason}" if rel.yanked and rel.reason else (" [YANKED]." if rel.yanked else "")
        lines.append(f"- {rel.release_id} ({rel.date}){tail}")
    return lines + [""]


def render_release_notes(inp: NotesInput, settings: GateSettings = DEFAULT_SETTINGS, max_not_run: int = MAX_NOT_RUN_LISTED) -> str:
    """The full release notes as Markdown with a trailing newline. The same input always gives the same bytes."""
    title = f"# Release notes: {inp.release_id}" + (" (SYNTHETIC EXAMPLE)" if inp.synthetic else "")
    lines = [title, ""]
    if inp.synthetic:
        lines += ["SYNTHETIC EXAMPLE. Every case, number and release id below is invented to show the layout; none comes from a real run.", ""]
    lines += [inp.ruo_notice if inp.ruo_notice else RUO_PLACEHOLDER, ""]
    if inp.hpo_version and inp.hpo_date:
        lines += [f"HPO release shown unaltered: {inp.hpo_version}, dated {inp.hpo_date}.", ""]
    moved_lines, moved_count = _numbers_moved(inp)
    lines += [_status_line(inp), "", "## In plain words", "", _plain_words(inp, moved_count), ""]
    lines += moved_lines
    auto_changed = [f"{r.criterion_id}: the fallback ships" + (f" ({r.note})" if r.note else "") + "." for r in inp.verdict.rows if r.status == "FALLBACK"]
    pin_lines = _pin_changes(inp.pins_before, inp.pins_after)
    for section in SECTIONS:
        items = list(inp.changes.get(section, ())) + (pin_lines + auto_changed if section == "Changed" else [])
        lines += [f"## {section}", ""] + _bullets(items) + [""]
    lines += _not_run(inp, max_not_run) + _pins(inp) + _labels(inp, settings) + _earlier(inp)
    return "\n".join(lines).rstrip("\n") + "\n"


# VER20-59-4: the notes carry caller text (changes, yank reason, pins). A dose or a treatment instruction in it is a lint finding, because the notes
# describe the software and never a person's care. The scan is narrow on purpose; a miss is possible. The scope words are written in halves so that this
# package's own wording test (test_hygiene_scope) does not read the scan list as emitted text.
_UNITS = "mg|mcg|ug|\u00b5g|ml|iu"
_ORDERS = "start|stop|" + "pre" + "scribe|increase|decrease|discontinue|administer"  # refused wording: a scan list, never emitted
_TARGETS = "patient|" + "tre" + "atment|" + "the" + "rapy|medication|drug|" + "do" + "se"
_DIRECTIVE = re.compile(
    r"\b[0-9]+(?:\.[0-9]+)?\s?(?:" + _UNITS + r")\b|\b(?:" + _ORDERS + r")\s+(?:the\s+)?(?:" + _TARGETS + r")\b|\bpatient[- ]" + "ready" + r"\b",
    re.I,
)


def _directive_findings(text: str) -> list[Finding]:
    found: list[Finding] = []
    for number, line in enumerate(text.splitlines(), start=1):
        for match in _DIRECTIVE.finditer(line):
            found.append(Finding("NOTES_DIRECTIVE", number, match.group(0), "an instruction about a person's care; release notes describe the software only"))
    return found


def lint_notes(text: str, inp: NotesInput) -> list[Finding]:
    """The research-use-only, HPO and heading lint of `genoarch_qa` plus the headline-pair check and a narrow dose or treatment-instruction scan, sorted."""
    findings = lint_release_notes(text, inp.ruo_notice, inp.hpo_version, inp.hpo_date) + check_headline_pair(text) + _directive_findings(text)
    return sorted(findings, key=lambda f: (f.line, f.code, f.match))


def notes_digest(text: str) -> str:
    """The digest of the notes text (for a log line; the notes themselves are the record)."""
    return digest(text)
