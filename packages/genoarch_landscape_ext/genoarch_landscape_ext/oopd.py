"""FDA orphan-designation snapshot (task B4, spec sections 3, 4.4, 6 and 7): read an export, hash it, queue unmappable text, apply a reviewer's decisions.

LICENCE flag: the terms of the list are unread (class D until they are read), so this module reads bytes that a person supplies and never fetches anything.
Decision D-S21-4 (OD-087) is built under its recommended default `manual_export` (label DEFAULT_ASSUMED, see `defaults`): a scripted fetch is refused.

UNVERIFIED: the columns, the date columns and the update frequency of the real export (spec section 3 says they are not visible). `ExportContract` holds a
stand-in layout; the SYNTHETIC example file is shaped to it. The text of a designation is free text from a third party: it is normalised and looked up,
never echoed into a sentence of this package. The mapping to a disease is by exact synonym only (spec 4.4); the reviewed step of spec 4.4 is a human act,
and `apply_reviews` only records and applies what a reviewer decided."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Mapping, Optional, Sequence

from genoarch_landscape.dated import parse_iso_date
from genoarch_landscape.matching import QueueItem, map_text, normalise_text
from genoarch_landscape.models import DiseaseRef
from genoarch_landscape.sources import SourceError

from .defaults import Settings
from .files import Choice, newest_valid, sha256_hex

MAX_EXPORT_BYTES = 32 * 1024 * 1024  # a named limit (my pick); the size of the real export is UNVERIFIED (spec section 9)
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_ROLE = re.compile(r"^[a-z][a-z_ ]{1,39}$")


class ExportError(ValueError):
    """The export does not fit the contract. `code` is a closed word; the message never repeats the offending text."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class ExportContract:
    """Column layout of the export. UNVERIFIED against the real list (spec section 3); changing the real layout changes only this object."""

    contract_id: str = "SYNTHETIC-OOPD-STAND-IN-V1"
    columns: tuple[str, ...] = ("row_id", "designation_text", "designated_on", "approved_on")
    delimiter: str = "\t"


@dataclass(frozen=True)
class OopdSnapshot:
    """A dated, hashed export (spec 4.4: date and hash). `digest` is the SHA-256 of the exact bytes that were read."""

    exported: str
    digest: str
    contract_id: str
    rows: tuple[dict[str, Any], ...]

    def exported_on(self) -> date:
        return parse_iso_date(self.exported)

    def to_replay(self, synonyms: Mapping[str, Sequence[str]]) -> dict[str, Any]:
        """The `oopd` block that `ReplaySources` and the engine read (`sha256` is the engine's field name)."""
        return {
            "exported": self.exported,
            "sha256": self.digest,
            "synonyms": {k: list(v) for k, v in sorted(synonyms.items())},
            "rows": [dict(r) for r in self.rows],
        }


def parse_export(body: bytes, exported: str, contract: ExportContract = ExportContract()) -> OopdSnapshot:
    """Parse an export that a person took on the day `exported`. Drift (other columns, a bad row, a bad date) raises `ExportError` with a closed code."""
    parse_iso_date(exported)
    if len(body) > MAX_EXPORT_BYTES:
        raise ExportError("too_large")
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        raise ExportError("not_utf8") from None
    if _CONTROL.search(text.replace("\t", " ").replace("\r", "")):
        raise ExportError("control_character")
    lines = [line for line in text.replace("\r\n", "\n").split("\n") if line != ""]
    if not lines or tuple(lines[0].split(contract.delimiter)) != contract.columns:
        raise ExportError("columns_changed")
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for line in lines[1:]:
        fields = line.split(contract.delimiter)
        if len(fields) != len(contract.columns):
            raise ExportError("bad_row_width")
        row_id, designation, designated, approved = (f.strip() for f in fields)
        if not row_id or not designation or row_id in seen:
            raise ExportError("bad_row")
        seen.add(row_id)
        try:
            parse_iso_date(designated)
            if approved:
                parse_iso_date(approved)
        except ValueError:
            raise ExportError("bad_date") from None
        rows.append({"row_id": row_id, "text": designation, "designated": designated, "approved": approved or None})
    if not rows:
        raise ExportError("no_rows")
    return OopdSnapshot(exported, sha256_hex(body), contract.contract_id, tuple(rows))


def review_queue(snapshot: OopdSnapshot, synonyms: Mapping[str, Sequence[str]]) -> tuple[QueueItem, ...]:
    """Rows whose text maps to no identifier or to several, in row order. They wait for a person; nothing is guessed (spec 4.4 and 7)."""
    table = {k: tuple(v) for k, v in synonyms.items()}
    queue = []
    for row in snapshot.rows:
        identifier, reason = map_text(row["text"], table)
        if identifier is None:
            queue.append(QueueItem(row["row_id"], normalise_text(row["text"]), reason or "unmapped_text"))
    return tuple(queue)


def queue_tsv(queue: Sequence[QueueItem]) -> str:
    """The queue as a tab-separated text for a reviewer (LF line ends, no trailing spaces). The normalised text is the reviewer's work item."""
    lines = ["row_id\tnormalised_text\treason"] + [f"{q.row_id}\t{q.normalised_text}\t{q.reason}" for q in queue]
    return "\n".join(lines) + "\n"


@dataclass(frozen=True)
class ReviewDecision:
    """A reviewer's mapping of one normalised text to one disease identifier. `reviewer_role` is a role word, never a name."""

    normalised_text: str
    disease_id: str
    reviewer_role: str
    decided_on: str


@dataclass(frozen=True)
class ReviewOutcome:
    synonyms: dict[str, tuple[str, ...]]
    applied: tuple[str, ...]  # normalised texts that were added
    refused: tuple[tuple[str, str], ...]  # (normalised text, closed reason)


def apply_reviews(synonyms: Mapping[str, Sequence[str]], decisions: Sequence[ReviewDecision]) -> ReviewOutcome:
    """Add reviewed mappings to the exact-synonym table.

    A decision is refused when its text is not already normalised, its identifier or role or date is malformed, or the text already maps to an identifier
    (the exact synonym table wins over a review, spec 4.4) or was decided twice with different identifiers. A complication text is not silently mapped to
    its underlying disease: a reviewer maps it to the complication's own identifier, which the engine then reports as M3 (never counted)."""
    table = {k: tuple(v) for k, v in synonyms.items()}
    applied: dict[str, str] = {}
    conflicted: set[str] = set()
    refused: list[tuple[str, str]] = []
    for d in decisions:
        text = d.normalised_text
        if text != normalise_text(text) or not text:
            refused.append((text, "text_not_normalised"))
            continue
        try:
            disease = DiseaseRef.model_validate({"id": d.disease_id}).id
            parse_iso_date(d.decided_on)
        except ValueError:
            refused.append((text, "bad_decision"))
            continue
        if not _ROLE.match(d.reviewer_role):
            refused.append((text, "bad_role"))
            continue
        if text in conflicted:
            refused.append((text, "conflicting_decisions"))
        elif text in applied:
            if applied[text] != disease:  # two reviewers disagree: neither mapping stands
                conflicted.add(text)
                del applied[text]
                table.pop(text, None)
                refused.append((text, "conflicting_decisions"))
        elif table.get(text):
            refused.append((text, "already_mapped"))
        else:
            applied[text] = disease
            table[text] = (disease,)
    return ReviewOutcome(dict(sorted(table.items())), tuple(applied), tuple(refused))


@dataclass(frozen=True)
class Acquisition:
    """What D-S21-4 allows. `status` is a component status; `body` is set only when a person supplied the bytes."""

    status: str
    mode: str
    body: Optional[bytes]
    note: str


def acquire(settings: Settings, supplied: Optional[bytes]) -> Acquisition:
    """Obtain the export under the setting `oopd_acquisition` (D-S21-4, DEFAULT_ASSUMED `manual_export`).

    * `manual_export`: only bytes that a person supplies are used; with none the component is not assessed.
    * `ask_fda`: the same, once a human act has produced a file; with none it waits.
    * `scripted_after_terms_read`: refused with NOT_ASSESSED_LICENCE, because the terms are unread and no scripted fetch exists in this package.
    """
    mode = settings.oopd_acquisition
    if mode == "scripted_after_terms_read":
        return Acquisition("NOT_ASSESSED_LICENCE", mode, None, "terms unread; no scripted fetch is built")
    if supplied is None:
        return Acquisition("NOT_ASSESSED_ERROR", mode, None, "no export supplied yet")
    return Acquisition("ASSESSED", mode, supplied, "export supplied by a person")


def select_snapshot(files: Sequence[tuple[str, bytes]], today: date, contract: ExportContract = ExportContract()) -> Choice[OopdSnapshot]:
    """The newest export that passes the contract, with its age on `today`; a drifted newest export falls back to the last good one (spec section 7).

    Each item is (export date, bytes). Raises `SourceError("NOT_ASSESSED_ERROR")` when none passes.
    """
    entries: list[tuple[str, Optional[OopdSnapshot]]] = []
    for exported, body in files:
        try:
            snap: Optional[OopdSnapshot] = parse_export(body, exported, contract)
        except ExportError:
            snap = None
        entries.append((exported, snap))
    choice = newest_valid(entries, lambda e: e[1] is not None, lambda e: parse_iso_date(e[0]), today)
    if choice is None or choice.item[1] is None:
        raise SourceError("NOT_ASSESSED_ERROR", "no designation export passes the contract")
    return Choice(choice.item[1], choice.position, choice.fell_back, choice.age_days)
