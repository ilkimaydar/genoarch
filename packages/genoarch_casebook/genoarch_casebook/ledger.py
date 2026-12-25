"""The hypothesis ledger (8i): an append-only, hash-chained record of dated hypotheses and what later became of them (spec sections 2, 4.8, 6, 7).

* Entries are appended and never edited or deleted. A correction is a new entry whose `supersedes` names the old one; the old entry stays in
  the chain, and the effective view leaves it out.
* A hypothesis is recorded from a stored dossier: `dossier_sha256` must be a known dossier hash, otherwise the record is refused with the
  abstention `dossier_unverified` and nothing is written. The identifier of a hypothesis is the SHA-256 of its five public key fields.
* An outcome counts toward the summary only when its event date is after the hypothesis as-of date. Earlier events stay apart. A registry
  suggestion (candidate) is never scored; it reaches the counts only through an outcome that a person confirms.
* A consent withdrawal is a tombstone entry that supersedes the hypothesis entry. The tombstone keeps no key or hash and carries a purge
  receipt. Physical erasure of the superseded entry is NOT built here (SX3-21, owner decision D6): the old entry stays in the chain.
* A chain that does not verify makes the ledger read-only (spec section 7). An event dated after the recording date is refused.

Rule ids `L-01` to `L-13` are this package's own (the spec names the rules, not their ids; UNVERIFIED as identifiers).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional, Sequence

from genoarch_schema import canonical_json
from pydantic import ValidationError

from .abstain import SX3Abstention, make_abstention
from .audit import AuditTrail
from .common import Pin, StrictModel, is_hash, output_hash_of
from .entries import GENESIS, entry_to_body, parse_entry, seal
from .errors import ChainBroken, LedgerRefused, RuleViolation
from .vocab import ZERO_HASH


@dataclass(frozen=True)
class ChainIssue:
    """One problem found while verifying a chain."""

    code: str
    seq: int
    message: str


@dataclass(frozen=True)
class LedgerAnchor:
    """The entry count and the head hash, to be kept where the writer cannot edit them (the way `genoarch_prov.Anchor` is used)."""

    count: int
    head_hash: str


def verify_chain(entries: Sequence[Mapping[str, Any]], *, anchor: Optional[LedgerAnchor] = None) -> list[ChainIssue]:
    """Re-derive every link and hash. One edited entry gives one `HASH_MISMATCH`; a removed or inserted entry gives `BAD_SEQ` and `PREV_HASH_MISMATCH`.

    Editing the last entry and re-hashing it, or cutting entries from the tail, cannot be seen from the chain alone: pass the `anchor` taken earlier.
    """
    from .entries import compute_entry_hash

    issues: list[ChainIssue] = []
    prev = ZERO_HASH
    for index, entry in enumerate(entries, 1):
        if entry.get("seq") != index:
            issues.append(ChainIssue("BAD_SEQ", index, "the sequence number is not the next integer"))
        if entry.get("prev_hash") != prev:
            issues.append(ChainIssue("PREV_HASH_MISMATCH", index, "prev_hash is not the hash of the entry before"))
        if entry.get("entry_hash") != compute_entry_hash(str(entry.get("prev_hash")), entry):
            issues.append(ChainIssue("HASH_MISMATCH", index, "entry_hash does not match the entry"))
        stored = entry.get("entry_hash")
        prev = stored if isinstance(stored, str) else prev
    if anchor is not None:
        head = entries[-1].get("entry_hash") if entries else ZERO_HASH
        if len(entries) != anchor.count or head != anchor.head_hash:
            issues.append(ChainIssue("ANCHOR_MISMATCH", len(entries), "the count or the head hash differs from the anchor"))
    return issues


class _State:
    """The semantic rules of the ledger, applied entry by entry. Appending and replaying use the same code, so a stored ledger is re-judged
    by the rules it would have had to meet when each entry was written."""

    def __init__(self, known_dossiers: Optional[frozenset[str]]) -> None:
        self.known_dossiers = known_dossiers
        self.by_id: dict[str, dict[str, Any]] = {}
        self.superseded: set[str] = set()
        self.active: dict[str, dict[str, Any]] = {}  # hypothesis_hash -> effective active hypothesis entry
        self.tombstoned: set[str] = set()  # hypothesis hashes whose hypothesis was withdrawn
        self.candidates: dict[str, dict[str, Any]] = {}  # candidate_id -> effective candidate entry
        self.last_recorded_at: Optional[str] = None

    def _supersedes(self, entry: Mapping[str, Any], subject_field: str) -> Optional[dict[str, Any]]:
        target_id = entry.get("supersedes")
        if target_id is None:
            return None
        prior = self.by_id.get(target_id)
        if prior is None or prior["kind"] != entry["kind"]:
            raise LedgerRefused("L-06", "supersedes names no earlier entry of the same kind", "supersedes")
        if prior[subject_field] != entry[subject_field]:
            raise LedgerRefused("L-06", "supersedes names an entry of another hypothesis or case", "supersedes")
        if target_id in self.superseded:
            raise LedgerRefused("L-06", "that entry is already superseded", "supersedes")
        return prior

    def apply(self, entry: dict[str, Any]) -> None:
        """Check `entry` against the state and fold it in. Raises `LedgerRefused` (a `RuleViolation`) and leaves the state unchanged on a refusal."""
        if entry["entry_id"] in self.by_id:
            raise LedgerRefused("L-02", "entry_id is already used", "entry_id")
        if self.last_recorded_at is not None and entry["recorded_at"] < self.last_recorded_at:
            raise LedgerRefused("L-05", "recorded_at is earlier than the entry before (my pick, UNVERIFIED)", "recorded_at")
        kind = entry["kind"]
        if kind == "hypothesis":
            self._check_hypothesis(entry)
        elif kind == "outcome":
            self._check_outcome(entry)
        else:
            self._check_candidate(entry)
        # all checks passed: fold in
        self.by_id[entry["entry_id"]] = entry
        if entry.get("supersedes"):
            self.superseded.add(entry["supersedes"])
        self.last_recorded_at = entry["recorded_at"]
        if kind == "hypothesis":
            self._fold_hypothesis(entry)
        elif kind == "candidate":
            self.candidates[entry["candidate_id"]] = entry

    def _check_hypothesis(self, entry: Mapping[str, Any]) -> None:
        prior = self._supersedes(entry, "case_ref")
        if entry["state"] == "active":
            if self.known_dossiers is not None and entry["dossier_sha256"] not in self.known_dossiers:
                raise LedgerRefused("L-14", "the dossier hash is not a stored dossier", "dossier_sha256")
            current = self.active.get(entry["hypothesis_hash"])
            if current is not None and (prior is None or current["entry_id"] != prior["entry_id"]):
                raise LedgerRefused("L-10", "an active hypothesis with this key is already recorded", "hypothesis_hash")
            if entry["hypothesis_hash"] in self.tombstoned:
                raise LedgerRefused("L-09", "this hypothesis was withdrawn and cannot be recorded again", "hypothesis_hash")
        else:
            if prior is None or prior["state"] != "active":
                raise LedgerRefused("L-06", "a tombstone supersedes an active hypothesis entry", "supersedes")
            if entry["receipt"]["prior_entry_hash"] != prior["entry_hash"]:
                raise LedgerRefused("L-15", "the receipt does not name the hash of the entry it replaces", "receipt.prior_entry_hash")

    def _fold_hypothesis(self, entry: dict[str, Any]) -> None:
        prior_id = entry.get("supersedes")
        if prior_id is not None:
            prior = self.by_id[prior_id]
            if prior["state"] == "active":
                self.active.pop(prior["hypothesis_hash"], None)
                if entry["state"] == "tombstoned":
                    self.tombstoned.add(prior["hypothesis_hash"])
        if entry["state"] == "active":
            self.active[entry["hypothesis_hash"]] = entry

    def _check_outcome(self, entry: Mapping[str, Any]) -> None:
        hypothesis = self.active.get(entry["hypothesis_hash"])
        if hypothesis is None:
            code = "L-09" if entry["hypothesis_hash"] in self.tombstoned else "L-03"
            raise LedgerRefused(code, "no active hypothesis has this hash", "hypothesis_hash")
        if entry["event_date"] > entry["recorded_at"]:
            raise LedgerRefused("L-04", "the event is dated after the day it is recorded", "event_date")
        self._supersedes(entry, "hypothesis_hash")
        if entry["entered_by"] == "person_confirmed":
            candidate = self.candidates.get(entry["candidate_id"])
            if candidate is None or candidate["state"] != "accepted" or candidate["hypothesis_hash"] != entry["hypothesis_hash"]:
                raise LedgerRefused("L-07", "a person-confirmed outcome needs an accepted candidate of the same hypothesis", "candidate_id")
            if candidate["source"] != entry["source"]:
                raise LedgerRefused("L-13", "the confirmed outcome names another source than its candidate (my pick, UNVERIFIED)", "source")

    def _check_candidate(self, entry: Mapping[str, Any]) -> None:
        if entry["hypothesis_hash"] not in self.active:
            code = "L-09" if entry["hypothesis_hash"] in self.tombstoned else "L-03"
            raise LedgerRefused(code, "no active hypothesis has this hash", "hypothesis_hash")
        if entry["observed_on"] > entry["recorded_at"]:
            raise LedgerRefused("L-04", "the status was observed after the day it is recorded", "observed_on")
        prior = self._supersedes(entry, "hypothesis_hash")
        current = self.candidates.get(entry["candidate_id"])
        if current is None:
            if prior is not None or entry["state"] != "suggested":
                raise LedgerRefused("L-12", "a candidate starts as a suggestion", "state")
        else:
            if prior is None or prior["entry_id"] != current["entry_id"] or current["state"] != "suggested" or entry["state"] == "suggested":
                raise LedgerRefused("L-12", "only a suggestion can be accepted or dismissed, by superseding it", "state")


@dataclass(frozen=True)
class RecordResult:
    """The result of recording a hypothesis: the stored entry, or the refusal envelope (never both)."""

    entry: Optional[dict[str, Any]]
    refusal: Optional[dict[str, Any]]

    @property
    def ok(self) -> bool:
        return self.entry is not None


class LedgerRefusalOutput(StrictModel):
    """The S8i envelope of a refused record: status ABSTAINED, the abstention, no entry, pins, as-of date and output hash."""

    status: str
    abstention: SX3Abstention
    entry: None = None
    pins: list[Pin]
    knowledge_asof: str
    output_hash: str


class Ledger:
    """An append-only ledger held in memory and, when a path is given, in a JSON-lines file (one canonical-JSON entry per line, appended only).

    `known_dossiers` is the set of stored dossier hashes a hypothesis may point to; `None` switches the check off (a replay without the store).
    """

    def __init__(
        self,
        known_dossiers: Optional[Iterable[str]] = None,
        *,
        ledger_pin: Pin,
        path: Optional[Path] = None,
        audit: Optional[AuditTrail] = None,
        entries: Sequence[Mapping[str, Any]] = (),
    ) -> None:
        known = frozenset(known_dossiers) if known_dossiers is not None else None
        if known is not None and not all(is_hash(item) for item in known):
            raise RuleViolation("L-16", "a known dossier hash is sha256: and 64 lower-case hex characters", "known_dossiers")
        self._known = known
        self._pin = ledger_pin
        self._path = Path(path) if path is not None else None
        self._audit = audit
        self._state = _State(known)
        self._entries: list[dict[str, Any]] = []
        existing = list(entries)
        if self._path is not None and self._path.exists() and self._path.stat().st_size > 0:
            if existing:
                raise ValueError("give entries or an existing path, not both")
            existing = [json.loads(line) for line in self._path.read_text(encoding="utf-8").splitlines()]
        issues = verify_chain(existing)
        if issues:
            raise ChainBroken(f"the chain does not verify: {issues[0].code} at entry {issues[0].seq}")
        for raw in existing:
            self._load(raw)

    def _load(self, raw: Mapping[str, Any]) -> None:
        try:
            entry = entry_to_body(parse_entry(raw))
        except (ValidationError, RuleViolation) as exc:
            raise ChainBroken("a stored entry does not meet its model") from exc
        if entry != dict(raw):
            raise ChainBroken("a stored entry is not in its normal form")
        self._state.apply(entry)
        self._entries.append(entry)

    # ------------------------------------------------------------------ reading
    @property
    def entries(self) -> tuple[dict[str, Any], ...]:
        """Every entry in order (copies are not made; do not edit them: the chain would break)."""
        return tuple(self._entries)

    @property
    def head_hash(self) -> str:
        """Hash of the last entry, or the zero hash of an empty ledger."""
        return self._entries[-1]["entry_hash"] if self._entries else GENESIS

    def __len__(self) -> int:
        return len(self._entries)

    def anchor(self) -> LedgerAnchor:
        """The count and head hash to keep outside the writer's reach."""
        return LedgerAnchor(len(self._entries), self.head_hash)

    def verify(self, anchor: Optional[LedgerAnchor] = None) -> list[ChainIssue]:
        """Verify the chain of the entries held now."""
        return verify_chain(self._entries, anchor=anchor)

    def effective(self) -> list[dict[str, Any]]:
        """The entries that no later entry supersedes, in order."""
        return effective_entries(self._entries)

    # ------------------------------------------------------------------ writing
    def _append(self, fields: Mapping[str, Any]) -> dict[str, Any]:
        if self.verify():
            raise ChainBroken("the ledger is read-only: its chain does not verify")
        entry = seal(self.head_hash, len(self._entries) + 1, fields)
        self._state.apply(entry)
        if self._path is not None:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(canonical_json(entry) + "\n")
        self._entries.append(entry)
        if self._audit is not None:
            self._audit.append(entry)
        return entry

    def record_hypothesis(
        self,
        *,
        entry_id: str,
        case_ref: str,
        dossier_sha256: str,
        key_parts: Mapping[str, str],
        asof: str,
        tier: str,
        recorded_at: str,
        supersedes: Optional[str] = None,
    ) -> RecordResult:
        """Record a hypothesis from a dossier. An unknown dossier hash gives the refusal envelope `dossier_unverified` and writes nothing."""
        if self._known is not None and dossier_sha256 not in self._known:
            return RecordResult(None, self._refusal("dossier_unverified", recorded_at))
        from .entries import KeyParts

        parts = KeyParts.model_validate(dict(key_parts))
        fields: dict[str, Any] = {
            "entry_id": entry_id,
            "kind": "hypothesis",
            "state": "active",
            "case_ref": case_ref,
            "dossier_sha256": dossier_sha256,
            "key_parts": parts.model_dump(),
            "hypothesis_hash": parts.digest(),
            "asof": asof,
            "tier": tier,
            "recorded_at": recorded_at,
        }
        if supersedes is not None:
            fields["supersedes"] = supersedes
        return RecordResult(self._append(fields), None)

    def record_outcome(
        self,
        *,
        entry_id: str,
        hypothesis_hash: str,
        outcome_kind: str,
        result: Optional[str],
        source: Mapping[str, str],
        event_date: str,
        recorded_at: str,
        entered_by: str = "person",
        note_code: str = "none",
        candidate_id: Optional[str] = None,
        supersedes: Optional[str] = None,
    ) -> dict[str, Any]:
        """Record what happened to a hypothesis. The event date must not be after `recorded_at`; a correction names the entry it supersedes."""
        fields: dict[str, Any] = {
            "entry_id": entry_id,
            "kind": "outcome",
            "hypothesis_hash": hypothesis_hash,
            "outcome_kind": outcome_kind,
            "result": result,
            "source": dict(source),
            "event_date": event_date,
            "recorded_at": recorded_at,
            "entered_by": entered_by,
            "note_code": note_code,
        }
        if candidate_id is not None:
            fields["candidate_id"] = candidate_id
        if supersedes is not None:
            fields["supersedes"] = supersedes
        return self._append(fields)

    def record_candidate(
        self,
        *,
        entry_id: str,
        candidate_id: str,
        hypothesis_hash: str,
        source: Mapping[str, str],
        observed_status: str,
        observed_on: str,
        state: str,
        recorded_at: str,
        supersedes: Optional[str] = None,
    ) -> dict[str, Any]:
        """Record a registry suggestion (state `suggested`), or its acceptance or dismissal by a person (a new entry that supersedes the suggestion)."""
        fields: dict[str, Any] = {
            "entry_id": entry_id,
            "kind": "candidate",
            "candidate_id": candidate_id,
            "hypothesis_hash": hypothesis_hash,
            "source": dict(source),
            "observed_status": observed_status,
            "observed_on": observed_on,
            "state": state,
            "auto_scored": False,
            "recorded_at": recorded_at,
        }
        if supersedes is not None:
            fields["supersedes"] = supersedes
        return self._append(fields)

    def tombstone(self, *, hypothesis_hash: str, entry_id: str, purge_receipt_id: str, recorded_at: str) -> dict[str, Any]:
        """Withdraw a hypothesis (consent withdrawal, SX3-21): append a tombstone that supersedes it, keeps no key or hash and carries a receipt.

        The superseded entry is not erased; erasing it is the owner's decision D6 and is not built here.
        """
        active = self._state.active.get(hypothesis_hash)
        if active is None:
            raise LedgerRefused("L-03", "no active hypothesis has this hash", "hypothesis_hash")
        fields = {
            "entry_id": entry_id,
            "kind": "hypothesis",
            "state": "tombstoned",
            "case_ref": active["case_ref"],
            "recorded_at": recorded_at,
            "recorded_month": recorded_at[:7],
            "receipt": {"purge_receipt_id": purge_receipt_id, "prior_entry_hash": active["entry_hash"]},
            "supersedes": active["entry_id"],
        }
        return self._append(fields)

    def _refusal(self, reason: str, asof: str) -> dict[str, Any]:
        body = {
            "status": "ABSTAINED",
            "abstention": make_abstention(reason, {}).model_dump(mode="json"),
            "entry": None,
            "pins": [self._pin.model_dump(mode="json")],
            "knowledge_asof": asof,
        }
        body["output_hash"] = output_hash_of(body)
        return LedgerRefusalOutput.model_validate(body).model_dump(mode="json")

    # ------------------------------------------------------------------ views
    def active_hypothesis(self, hypothesis_hash: str) -> Optional[dict[str, Any]]:
        """The effective active hypothesis entry with this hash, or None (unknown, superseded or withdrawn)."""
        return self._state.active.get(hypothesis_hash)

    def candidate(self, candidate_id: str) -> Optional[dict[str, Any]]:
        """The effective entry of a candidate (its latest state), or None."""
        return self._state.candidates.get(candidate_id)

    def timeline(self, hypothesis_hash: str) -> dict[str, Any]:
        """The steps of one hypothesis in order: recorded, each outcome and each correction, with the superseded ones kept and flagged."""
        return timeline_of(self._entries, hypothesis_hash)


def effective_entries(entries: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The entries that no other entry supersedes."""
    superseded = {entry["supersedes"] for entry in entries if entry.get("supersedes")}
    return [dict(entry) for entry in entries if entry["entry_id"] not in superseded]


def timeline_of(entries: Sequence[Mapping[str, Any]], hypothesis_hash: str) -> dict[str, Any]:
    """The per-hypothesis timeline (SX3-18): `recorded`, `outcome` and `corrected_outcome` steps, superseded steps kept and flagged.

    Steps are dated by `recorded_at`. A hypothesis that was withdrawn has no steps (its tombstone keeps no key).
    """
    superseded = {entry["supersedes"] for entry in entries if entry.get("supersedes")}
    steps: list[dict[str, Any]] = []
    for entry in entries:
        if entry["kind"] == "hypothesis" and entry.get("hypothesis_hash") == hypothesis_hash:
            steps.append({"state": "recorded", "entry_id": entry["entry_id"], "date": entry["recorded_at"], "superseded": entry["entry_id"] in superseded})
        elif entry["kind"] == "outcome" and entry["hypothesis_hash"] == hypothesis_hash:
            steps.append(
                {
                    "state": "corrected_outcome" if entry.get("supersedes") else "outcome",
                    "entry_id": entry["entry_id"],
                    "date": entry["recorded_at"],
                    "result": entry["result"],
                    "superseded": entry["entry_id"] in superseded,
                }
            )
    return {"hypothesis_hash": hypothesis_hash, "steps": steps}
