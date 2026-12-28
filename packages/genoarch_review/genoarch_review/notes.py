"""Notes on evidence items (SL08 4.2, backlog task 6): coded, anchored to an `item_key`, append-only, screened before they are saved.

* A note is anchored to the stable `item_key` and remembers the `item_hash` it saw, so a later version can say "evidence changed since this note".
* Text is stored only after the injected screen has passed it (`genoarch_review.screen.screen_from_assess` wraps SF3 `assess`); with no screen, a note
  with a body is refused and only a tag can be saved (fail closed).
* Notes and decisions never feed computed stages: this module reads versions and writes only note records.
* `needs_followup` tags leave as `L4HumanGap` rows: human-asserted, uncalibrated, with no text (L4 is not a package yet: integration shim).
* Status is the one thing that changes (open to resolved); it changes by appending a status event, so the history stays append-only.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from pydantic import ValidationError

from .audit import AuditChain
from .models import DossierVersion, Note, NoteTag
from .permissions import allowed
from .review import Outcome
from .screen import NoteScreen

__all__ = ["L4HumanGap", "NoteBook", "NoteStatusEvent"]


@dataclass(frozen=True)
class NoteStatusEvent:
    note_id: str
    status: str
    actor: str
    at: str


@dataclass(frozen=True)
class L4HumanGap:
    """What L4 receives for a `needs_followup` tag (integration shim): a human assertion, never a computed or calibrated value, and no note text."""

    case_id: str
    item_key: str
    evidence_type: Optional[str]
    note_id: str
    asserted_by: str = "human"
    calibrated: bool = False


class NoteBook:
    """All notes of a workspace, append-only. `screen` is the SF3 hook (see the module docstring)."""

    def __init__(self, *, screen: Optional[NoteScreen] = None, audit: Optional[AuditChain] = None) -> None:
        self._screen = screen
        self._audit = audit
        self._notes: dict[str, Note] = {}
        self._order: list[str] = []
        self._status: list[NoteStatusEvent] = []

    def add(
        self,
        *,
        note_id: str,
        version: DossierVersion,
        item_key: str,
        motivation: str,
        scope: str,
        author: str,
        role: str,
        at: str,
        body: Optional[str] = None,
        tag: Optional[dict[str, Any]] = None,
        reason_code: Optional[str] = None,
        parent_id: Optional[str] = None,
    ) -> Outcome:
        """Create one note on an item of `version`. Returns an `Outcome` whose `record` is the stored `Note`."""
        if not allowed("notes_read_write", role):
            return Outcome(False, "ROLE_NOT_ALLOWED", "This role may not write notes on this case.")
        if note_id in self._notes:
            return Outcome(False, "ILLEGAL_TRANSITION", "A note with this id exists; notes are never overwritten.")
        hashes = {e.item_key: e.item_hash for e in version.manifest}
        if item_key not in hashes:
            return Outcome(False, "UNKNOWN_ITEM", "The item is not in this version.")
        stored_body = None
        if body is not None:
            if self._screen is None:
                return Outcome(False, "NOTE_SCREEN_MISSING", "No text screen is configured, so a note with text is not saved.")
            screened = self._screen(body)
            if not screened.ok:
                return Outcome(False, "NOTE_SCREEN_ABSTAINED", "The text screen did not pass this note, so it stays on your device.")
            stored_body = screened.text
        try:
            note = Note(
                note_id=note_id,
                case_id=version.case_id,
                item_key=item_key,
                item_hash_at_note=hashes[item_key],
                motivation=motivation,
                scope=scope,
                body=stored_body,
                tag=NoteTag(**tag) if tag is not None else None,
                reason_code=reason_code,
                parent_id=parent_id,
                author=author,
                at=at,
            )
        except ValidationError as error:
            first = error.errors(include_input=False)[0]
            return Outcome(False, "BAD_NOTE", "The note is not valid: " + str(first.get("msg", "invalid"))[:120])
        if parent_id is not None and parent_id not in self._notes:
            return Outcome(False, "NOTE_NOT_FOUND", "The parent note does not exist.")
        self._notes[note_id] = note
        self._order.append(note_id)
        if self._audit is not None:
            self._audit.append(
                "note.create", actor=author, case_id=note.case_id, at=at, version_id=version.version_id, detail={"note_id": note_id, "scope": scope}
            )
        return Outcome(True, "OK", "Note saved.", record=note)

    def resolve(self, note_id: str, *, actor: str, role: str, at: str) -> Outcome:
        """Mark a note resolved (resolution is an action, not evidence). The status history keeps the earlier status."""
        if note_id not in self._notes:
            return Outcome(False, "NOTE_NOT_FOUND", "No such note.")
        if not allowed("notes_read_write", role):
            return Outcome(False, "ROLE_NOT_ALLOWED", "This role may not change notes on this case.")
        note = self._notes[note_id]
        if note.scope == "private" and note.author != actor:
            return Outcome(False, "ROLE_NOT_ALLOWED", "A private note is the author's alone.")
        if self.status(note_id) == "resolved":
            return Outcome(False, "ILLEGAL_TRANSITION", "The note is already resolved.")
        self._status.append(NoteStatusEvent(note_id, "resolved", actor, at))
        if self._audit is not None:
            self._audit.append("note.resolve", actor=actor, case_id=note.case_id, at=at, detail={"note_id": note_id})
        return Outcome(True, "OK", "Note resolved.")

    def status(self, note_id: str) -> str:
        states = [event.status for event in self._status if event.note_id == note_id]
        return states[-1] if states else self._notes[note_id].status

    def status_history(self, note_id: str) -> tuple[NoteStatusEvent, ...]:
        return tuple(event for event in self._status if event.note_id == note_id)

    def visible_to(self, case_id: str, *, viewer: str, role: str) -> tuple[Note, ...]:
        """The notes this viewer may read: case notes for roles that read notes, private notes only for their author. Readers and auditors see none."""
        if not allowed("notes_read_write", role):
            return ()
        return tuple(n for n in (self._notes[i] for i in self._order) if n.case_id == case_id and (n.scope == "case" or n.author == viewer))

    def followups_for_l4(self, case_id: str) -> tuple[L4HumanGap, ...]:
        """The `needs_followup` tags of a case as human-asserted gaps for L4 (case-scope notes only; a private note stays private)."""
        return tuple(
            L4HumanGap(case_id=n.case_id, note_id=n.note_id, evidence_type=n.tag.evidence_type if n.tag else None, item_key=n.item_key)
            for n in (self._notes[i] for i in self._order)
            if n.case_id == case_id and n.scope == "case" and n.tag is not None and n.tag.kind == "needs_followup"
        )
