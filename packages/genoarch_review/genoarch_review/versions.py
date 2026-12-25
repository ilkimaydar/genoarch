"""Version store, diff between two runs, and carry-over (SL08 backlog tasks 4 and 5; sections 4.2, 4.3 and 6).

* `VersionStore` keeps immutable versions and, once per distinct `item_hash`, the evidence blob they point to (blobs are deduplicated).
* `diff_versions` lists `{item_key, change, from_hash, to_hash}` for added, removed and changed items, with an unchanged count, sorted and hashed; the
  hash covers the entries and the count only, so the same change always has the same hash. `apply_diff` turns the old manifest into the new one.
* The cause of a change is S08's `delta`: it is passed through and displayed, never recomputed here, and it is outside the diff hash.
* `carry_notes` and `carry_decisions` follow 4.3: notes carry (flagged when the evidence changed, listed as orphaned when the anchor is gone),
  decisions carry flagged `stale` when their items changed, sign-offs never carry (a carried decision has no second read).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any, Literal, Optional

from genoarch_prov import parse_utc_timestamp
from genoarch_schema import canonical_json, sha256_hex
from pydantic import model_validator

from .models import Decision, DossierVersion, Hex64, Id, ManifestEntry, Note, S15Dossier, S15Item, _Model, build_version

__all__ = [
    "CarriedDecision",
    "CarriedNote",
    "DiffEntry",
    "NOTE_EVIDENCE_CHANGED",
    "VersionDiff",
    "VersionStore",
    "apply_diff",
    "carry_decisions",
    "carry_notes",
    "describe_diff",
    "diff_versions",
    "verify_diff",
]

NOTE_EVIDENCE_CHANGED = "evidence changed since this note"  # SL08 2.5 and 4.2


class VersionStore:
    """Append-only store of dossier versions of any number of cases. It never changes a stored version or blob."""

    def __init__(self) -> None:
        self._versions: dict[str, DossierVersion] = {}
        self._order: list[str] = []
        self._blobs: dict[str, S15Item] = {}

    def add(self, dossier: S15Dossier, *, origin: str = "run", parent_id: Optional[str] = None, version_id: Optional[str] = None) -> DossierVersion:
        """Store the dossier as the next version of its case and return the immutable version record."""
        count = sum(1 for key in self._order if self._versions[key].case_id == dossier.case_id)
        new_id = version_id or f"{dossier.case_id}.v{count + 1}"
        if new_id in self._versions:
            raise ValueError("ST-01: a version with this id exists")
        if parent_id is not None:
            parent = self._versions.get(parent_id)
            if parent is None or parent.case_id != dossier.case_id:
                raise ValueError("ST-02: the parent is a stored version of the same case")
        version = build_version(dossier, version_id=new_id, parent_id=parent_id, origin=origin)
        for item in dossier.items:
            self._blobs.setdefault(item.digest(), item)
        self._versions[new_id] = version
        self._order.append(new_id)
        return version

    def get(self, version_id: str) -> DossierVersion:
        return self._versions[version_id]

    def items(self, version_id: str) -> tuple[S15Item, ...]:
        """The evidence items of one version, in manifest order (by item key)."""
        return tuple(self._blobs[entry.item_hash] for entry in self._versions[version_id].manifest)

    def versions(self, case_id: str) -> tuple[DossierVersion, ...]:
        """The versions of a case in the order they were added."""
        return tuple(self._versions[key] for key in self._order if self._versions[key].case_id == case_id)

    def latest(self, case_id: str) -> Optional[DossierVersion]:
        found = self.versions(case_id)
        return found[-1] if found else None

    def blob_count(self) -> int:
        """Number of distinct stored item blobs (an unchanged item is stored once however many versions list it)."""
        return len(self._blobs)

    def record_as_of(self, case_id: str, at: str) -> tuple[DossierVersion, ...]:
        """Record-as-of T (SL08 4.3): the versions of the case assembled at or before `at`, from our own history."""
        limit = parse_utc_timestamp(at)
        if limit is None:
            raise ValueError("`at` is a real UTC time")
        return tuple(v for v in self.versions(case_id) if (parse_utc_timestamp(v.assembled_at) or ()) <= limit)

    def versions_known_by(self, case_id: str, knowledge_date: str) -> tuple[DossierVersion, ...]:
        """The stored versions whose own knowledge date is on or before `knowledge_date` (YYYY-MM-DD).

        This is a filter over stored versions. It is not the knowledge-as-of replay of SL08 4.3 and A10 task 36, which re-runs the pipeline with pins up
        to the date and is not built here.
        """
        return tuple(v for v in self.versions(case_id) if v.knowledge_asof is not None and v.knowledge_asof <= knowledge_date)


# ------------------------------------------------------------------------------------------------------------------------------- diff


class DiffEntry(_Model):
    item_key: Hex64
    change: Literal["added", "removed", "changed"]
    from_hash: Optional[Hex64] = None
    to_hash: Optional[Hex64] = None

    @model_validator(mode="after")
    def _rules(self) -> "DiffEntry":
        expected = {"added": (False, True), "removed": (True, False), "changed": (True, True)}[self.change]
        if (self.from_hash is not None, self.to_hash is not None) != expected:
            raise ValueError("DF-01: added has a to-hash only, removed a from-hash only, changed both")
        if self.change == "changed" and self.from_hash == self.to_hash:
            raise ValueError("DF-02: a changed item has two different hashes")
        return self


class VersionDiff(_Model):
    from_version: Id
    to_version: Id
    entries: tuple[DiffEntry, ...]
    unchanged: int
    diff_sha256: Hex64
    cause: Optional[dict[str, Any]] = None  # S08 `delta`, displayed as given and outside the hash


def _diff_hash(entries: Sequence[DiffEntry], unchanged: int) -> str:
    return sha256_hex({"entries": [entry.model_dump(mode="json") for entry in entries], "unchanged": unchanged})


def diff_versions(old: DossierVersion, new: DossierVersion, *, cause: Optional[dict[str, Any]] = None) -> VersionDiff:
    """The diff between two versions of the same case. The result does not depend on the order the manifests were built in."""
    if old.case_id != new.case_id:
        raise ValueError("DF-03: a diff compares two versions of one case")
    before = {e.item_key: e.item_hash for e in old.manifest}
    after = {e.item_key: e.item_hash for e in new.manifest}
    entries: list[DiffEntry] = []
    unchanged = 0
    for key in sorted(set(before) | set(after)):
        if key not in before:
            entries.append(DiffEntry(item_key=key, change="added", to_hash=after[key]))
        elif key not in after:
            entries.append(DiffEntry(item_key=key, change="removed", from_hash=before[key]))
        elif before[key] != after[key]:
            entries.append(DiffEntry(item_key=key, change="changed", from_hash=before[key], to_hash=after[key]))
        else:
            unchanged += 1
    if cause is not None:
        canonical_json(cause)
    return VersionDiff(
        from_version=old.version_id,
        to_version=new.version_id,
        entries=tuple(entries),
        unchanged=unchanged,
        diff_sha256=_diff_hash(entries, unchanged),
        cause=cause,
    )


def verify_diff(diff: VersionDiff) -> bool:
    """True when the stored hash is the hash of the entries and the unchanged count."""
    return diff.diff_sha256 == _diff_hash(diff.entries, diff.unchanged)


def apply_diff(manifest: Iterable[ManifestEntry], diff: VersionDiff) -> tuple[ManifestEntry, ...]:
    """Apply a diff to a manifest and return the new manifest (sorted by key). A diff that does not fit the manifest, or whose hash fails, is refused."""
    if not verify_diff(diff):
        raise ValueError("DF-04: the diff hash does not match its entries")
    current = {e.item_key: e.item_hash for e in manifest}
    old_size = len(current)
    for entry in diff.entries:
        if entry.change == "added":
            if entry.item_key in current:
                raise ValueError("DF-05: an added item is already present")
            current[entry.item_key] = entry.to_hash  # type: ignore[assignment]
        else:
            if current.get(entry.item_key) != entry.from_hash:
                raise ValueError("DF-06: the diff starts from a different manifest")
            if entry.change == "removed":
                del current[entry.item_key]
            else:
                current[entry.item_key] = entry.to_hash  # type: ignore[assignment]
    removed = sum(1 for e in diff.entries if e.change == "removed")
    changed = sum(1 for e in diff.entries if e.change == "changed")
    if old_size - removed - changed != diff.unchanged:
        raise ValueError("DF-07: the unchanged count does not fit the manifest")
    return tuple(ManifestEntry(item_key=key, item_hash=value) for key, value in sorted(current.items()))


def describe_diff(diff: VersionDiff, old_items: Iterable[S15Item], new_items: Iterable[S15Item]) -> list[str]:
    """One plain line per entry for display, from the items on either side; the unchanged count is the last line."""
    names = {item.key(): item for item in old_items}
    names.update({item.key(): item for item in new_items})
    lines = []
    for entry in diff.entries:
        item = names.get(entry.item_key)
        label = f"{item.stage} {item.subject} {item.predicate}" if item is not None else entry.item_key[:12]
        lines.append(f"{entry.change:<7} {label}")
    lines.append(f"unchanged {diff.unchanged}")
    return lines


# ------------------------------------------------------------------------------------------------------------------------- carry-over


class CarriedNote(_Model):
    note_id: Id
    item_key: Hex64
    state: Literal["current", "evidence_changed", "orphaned"]
    display: Optional[str] = None


def carry_notes(notes: Iterable[Note], new_version: DossierVersion) -> tuple[CarriedNote, ...]:
    """Where each note stands on a later version. A note is never dropped: a missing anchor makes it `orphaned`, a changed item hash flags it."""
    now = {e.item_key: e.item_hash for e in new_version.manifest}
    out = []
    for note in notes:
        if note.item_key not in now:
            out.append(CarriedNote(note_id=note.note_id, item_key=note.item_key, state="orphaned", display="the item is not in this version"))
        elif now[note.item_key] != note.item_hash_at_note:
            out.append(CarriedNote(note_id=note.note_id, item_key=note.item_key, state="evidence_changed", display=NOTE_EVIDENCE_CHANGED))
        else:
            out.append(CarriedNote(note_id=note.note_id, item_key=note.item_key, state="current"))
    return tuple(out)


class CarriedDecision(_Model):
    decision: Decision  # re-addressed to the new version, second read cleared
    from_version: Id
    stale: bool


def _subject_items(items: Iterable[S15Item], decision: Decision) -> dict[str, str]:
    """Key and hash of the items that belong to a decision: items whose subject is the gene symbol or the variant key (my reading of SL08 4.3)."""
    names = {decision.subject.gene}
    if decision.subject.variant is not None:
        names.add(decision.subject.variant)
    return {item.key(): item.digest() for item in items if item.subject in names}


def carry_decisions(
    decisions: Iterable[Decision], old_items: Iterable[S15Item], new_items: Iterable[S15Item], *, new_version_id: str
) -> tuple[CarriedDecision, ...]:
    """Carry decisions to a later version. A decision is `stale` when the items about its candidate differ between the two versions.

    A carried decision never keeps its second read: sign-offs do not carry (SL08 4.3).
    """
    old_list, new_list = list(old_items), list(new_items)
    out = []
    for decision in decisions:
        stale = _subject_items(old_list, decision) != _subject_items(new_list, decision)
        moved = decision.model_copy(update={"version_id": new_version_id, "second_read": None})
        out.append(CarriedDecision(decision=moved, from_version=decision.version_id, stale=stale))
    return tuple(out)
