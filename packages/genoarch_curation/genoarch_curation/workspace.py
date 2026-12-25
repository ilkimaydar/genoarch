"""Sub-step 4g: the curation workspace with an append-only, replayable history (SB4-14, SB4-15, SB4-17, SB4-19 and the data part of SB4-16).

Items from 4b slots, 4d candidates, 4f and 6a drafts, S20 suggestions and manual entry share ONE pending lane, and nothing pending reaches S04. A decision is
one human act on one item (accept, modify, reject, defer, endorse, withdraw) with a reason from a closed list, bound to the hash of the payload the person
saw. The history is a hash-chained list that only grows: this module has no call that edits, removes or reorders an entry, and a file-backed log opens in
append mode only. At a date D an item counts if it was accepted (and, under the `two_person` policy, endorsed) by D, its evidence is dated by D, its payload
is unchanged since the acceptance and it was not withdrawn by D. The replay at D reads only entries made by D, so a later judgement cannot leak into it.

The code never marks an item as asserted: a person-entered or machine-drafted item stays `pending` until a person decides, and `to_s04` carries only items
a person accepted. Case-level sign-off stays in S17's store (decision D-S17-10); this module adds item-level decisions beneath it.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from genoarch_interop import is_canonical_key
from genoarch_prov import GENESIS_HASH, parse_utc_timestamp
from genoarch_schema import canonical_json, sha256_hex

from .lint import detail_tokens_ok, screen_note
from .s04_shim import strength_label
from .shims import TOKEN, ContractError
from .vocab import (
    AUDIT_ACTIONS,
    AUDIT_CLASS,
    DEFAULT_REASON_CODES,
    HUMAN_ACTIONS,
    ITEM_KINDS,
    POLICIES,
    RUO_NOTICE,
    DecisionRefused,
    make_abstention,
    risk_ledger,
)

_REASON_FORM = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")
SYSTEM_ACTORS = ("machine", "system")
# Which human action is allowed in which state (a design pick: the reference script checks only four rules at write time).
ALLOWED_ACTIONS: Mapping[str, Tuple[str, ...]] = {
    "pending": ("accept", "modify", "reject", "defer"),
    "accepted": ("reject", "withdraw"),  # endorse has its own refusal code (NOT_ACCEPTED, ENDORSER_IS_ACCEPTOR)
    "endorsed": ("reject", "withdraw"),
    "rejected": ("accept", "modify", "defer"),
    "withdrawn": ("accept", "modify", "defer"),
    "stale": ("accept", "modify", "reject", "withdraw", "defer"),
}


class LogCorrupt(Exception):
    """A persisted history failed verification. `code` is `BAD_JSON`, `NON_CANONICAL_LINE`, `BAD_SEQ`, `PREV_HASH_MISMATCH` or `HASH_MISMATCH`."""

    def __init__(self, code: str, index: int) -> None:
        super().__init__(f"{code} at entry {index}")
        self.code = code
        self.index = index


def _ts(text: Any, path: str) -> Tuple[int, ...]:
    parsed = parse_utc_timestamp(text) if isinstance(text, str) else None
    if parsed is None:
        raise ContractError("NOT_A_UTC_TIME", path)
    return parsed


# ---- items -------------------------------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Item:
    """One evidence item as one person sees it: a producer's id, its kind and a payload with the fields of the reference fixtures (`variant`, `code`,
    `points`, `evidence_date`, `citation_ref`, optional `cohort_group`). `payload_sha256` is the canonical hash of the payload."""

    item_id: str
    kind: str
    payload: Mapping[str, Any]
    payload_sha256: str

    @property
    def points(self) -> Optional[float]:
        return self.payload.get("points")

    @property
    def dedupe_key(self) -> Tuple[Any, Any, Any]:
        return (self.payload["citation_ref"], self.payload["variant"], self.payload["code"])


def make_item(item_id: str, kind: str, payload: Mapping[str, Any]) -> Item:
    """Validate and build an item. Free text has no slot: every field is a key, a token, a date or a number. Raises `ContractError`."""
    if not isinstance(item_id, str) or not TOKEN.match(item_id):
        raise ContractError("NOT_A_TOKEN", "item_id")
    if kind not in ITEM_KINDS:
        raise ContractError("NOT_IN_LIST", "kind")
    allowed = {"variant", "code", "points", "evidence_date", "citation_ref", "cohort_group"}
    if not isinstance(payload, Mapping) or set(payload) - allowed or not {"variant", "code", "points", "evidence_date", "citation_ref"} <= set(payload):
        raise ContractError("BAD_PAYLOAD_KEYS", "payload")
    if not is_canonical_key(payload["variant"]):
        raise ContractError("NOT_A_VARIANT_KEY", "payload.variant")
    for name in ("code", "citation_ref") + (("cohort_group",) if "cohort_group" in payload else ()):
        if not isinstance(payload[name], str) or not TOKEN.match(payload[name]):
            raise ContractError("NOT_A_TOKEN", "payload." + name)
    pts = payload["points"]
    if pts is not None and (isinstance(pts, bool) or not isinstance(pts, (int, float)) or pts != pts or abs(pts) > 16):
        raise ContractError("NOT_A_NUMBER", "payload.points")
    if not isinstance(payload["evidence_date"], str):
        raise ContractError("NOT_A_DATE", "payload.evidence_date")
    try:
        date.fromisoformat(payload["evidence_date"])
    except ValueError:
        raise ContractError("NOT_A_DATE", "payload.evidence_date") from None
    clean = dict(payload)
    return Item(item_id=item_id, kind=kind, payload=clean, payload_sha256=sha256_hex(clean))


# ---- decisions and the history ----------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Decision:
    """`S4gDecision` of SB4 section 2. `seq` is the log position the writer expects (so a second tab on the same history is refused);
    `modified_points` is used by `modify` only."""

    item_id: str
    seq: int
    actor: str
    at: str
    action: str
    reason_code: Optional[str] = None
    bound_sha256: Optional[str] = None
    modified_points: Optional[float] = None


def entry_hash(entry: Mapping[str, Any]) -> str:
    """The hash of an entry without its `hash` field (this includes `prev_hash`, so the entries form a chain, as in `genoarch_prov`)."""
    return sha256_hex({k: v for k, v in entry.items() if k != "hash"})


def verify_entries(entries: Sequence[Mapping[str, Any]], *, anchor: Optional[Tuple[int, str]] = None) -> List[Dict[str, Any]]:
    """Problems found in a list of entries: `BAD_SEQ`, `PREV_HASH_MISMATCH`, `HASH_MISMATCH`, and with an anchor `(count, head)` also `ANCHOR_MISMATCH`.
    An empty list means the chain holds. A chain proves integrity since the anchor, not truth; cut-off tail entries are seen only with an anchor."""
    problems: List[Dict[str, Any]] = []
    prev = GENESIS_HASH
    for i, e in enumerate(entries):
        if e.get("seq") != i + 1:
            problems.append({"index": i, "code": "BAD_SEQ"})
        if e.get("prev_hash") != prev:
            problems.append({"index": i, "code": "PREV_HASH_MISMATCH"})
        if e.get("hash") != entry_hash(e):
            problems.append({"index": i, "code": "HASH_MISMATCH"})
        prev = e.get("hash", prev)
    if anchor is not None and (len(entries) != anchor[0] or (entries[-1]["hash"] if entries else GENESIS_HASH) != anchor[1]):
        problems.append({"index": len(entries), "code": "ANCHOR_MISMATCH"})
    return problems


class DecisionLog:
    """An append-only history. Entries are plain dictionaries chained by `prev_hash` and `hash`. With a `path` the log is a JSON-lines file opened in append
    mode only; opening an existing file verifies it first. There is no method that edits, removes or reorders an entry."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self._entries: List[Dict[str, Any]] = []
        self._path = Path(path) if path is not None else None
        if self._path is not None and self._path.exists():
            for i, line in enumerate(self._path.read_text(encoding="utf-8").splitlines()):
                try:
                    entry = json.loads(line)
                except ValueError:
                    raise LogCorrupt("BAD_JSON", i) from None
                if not isinstance(entry, dict) or canonical_json(entry) != line:
                    raise LogCorrupt("NON_CANONICAL_LINE", i)
                self._entries.append(entry)
            problems = verify_entries(self._entries)
            if problems:
                raise LogCorrupt(problems[0]["code"], problems[0]["index"])

    @property
    def entries(self) -> Tuple[Dict[str, Any], ...]:
        return tuple(dict(e) for e in self._entries)

    @property
    def next_seq(self) -> int:
        return len(self._entries) + 1

    @property
    def head_hash(self) -> str:
        return self._entries[-1]["hash"] if self._entries else GENESIS_HASH

    @property
    def last_at(self) -> Optional[str]:
        return self._entries[-1]["at"] if self._entries else None

    def anchor(self) -> Tuple[int, str]:
        """(count, head hash): keep it where the writer cannot edit it and pass it to `verify_entries`."""
        return (len(self._entries), self.head_hash)

    def append(self, fields: Mapping[str, Any]) -> Dict[str, Any]:
        """Add one entry (the next seq, the previous hash and the new hash are set here) and return it."""
        entry: Dict[str, Any] = {k: v for k, v in fields.items() if v is not None}
        entry["seq"] = self.next_seq
        entry["prev_hash"] = self.head_hash
        entry["hash"] = entry_hash(entry)
        if self._path is not None:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._path, "a", encoding="utf-8", newline="\n") as handle:
                handle.write(canonical_json(entry) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
        self._entries.append(entry)
        return dict(entry)


# ---- the audit event (SF2 `gov.audit_append`, an integration shim) ------------------------------------------------------------------------------
class MemoryAuditSink:
    """INTEGRATION SHIM for SF2's `gov.audit_append`: keeps the audit events in a list. Replace it with the real sink; a sink that raises makes the decision
    fail (`AUDIT_APPEND_FAILED`) and nothing is stored (SB4 section 7)."""

    def __init__(self) -> None:
        self.events: List[Dict[str, Any]] = []

    def __call__(self, event: Mapping[str, Any]) -> None:
        self.events.append(dict(event))


def audit_event(d: Decision, payload_sha256: str) -> Dict[str, Any]:
    """The `gov.audit_event` of one decision: class `signoff`, short lower-case tokens only, bound to the payload hash (SB4 section 4, 4g; conflict 12)."""
    action = AUDIT_ACTIONS["withdraw"] if d.action == "withdraw" else AUDIT_ACTIONS["decide"]
    detail = {"subject": d.item_id.lower(), "decision": d.action, "reason": (d.reason_code or "none").lower(), "payload_sha256": payload_sha256}
    return {"class": AUDIT_CLASS, "action": action, "detail": detail}


# ---- replay ------------------------------------------------------------------------------------------------------------------------------------
@dataclass
class _Track:
    state: str
    sha: str
    bound: Optional[str] = None
    acceptor: Optional[str] = None
    endorser: Optional[str] = None
    points: Optional[float] = None


def _fold(
    entries: Sequence[Mapping[str, Any]], revisions: Mapping[str, Sequence[Item]], as_of: Optional[Tuple[int, ...]]
) -> Tuple[Dict[str, _Track], List[str]]:
    tracks: Dict[str, _Track] = {}
    problems: List[str] = []
    for e in sorted(entries, key=lambda x: x["seq"]):
        if as_of is not None and _ts(e["at"], "entry.at") > as_of:
            break
        it, action = e["item_id"], e["action"]
        if action == "draft":
            tracks[it] = _Track(state="pending", sha=revisions[it][0].payload_sha256)
            continue
        tr = tracks.get(it)
        if tr is None:
            problems.append("ENTRY_BEFORE_DRAFT:" + it)
            continue
        if action == "payload_changed":
            tr.sha = e["new_sha256"]
            if tr.state in ("accepted", "endorsed") and tr.bound != tr.sha:
                tr.state = "stale"
        elif action in ("accept", "modify"):
            seen = next((r for r in revisions[it] if r.payload_sha256 == e["bound_sha256"]), None)
            if seen is None:
                problems.append("REVISION_MISSING:" + it)
                continue
            tr.state, tr.bound, tr.acceptor, tr.endorser = "accepted", e["bound_sha256"], e["actor"], None
            tr.points = e["modified_points"] if action == "modify" else seen.points
            if tr.bound != tr.sha:
                tr.state = "stale"
        elif action == "endorse" and tr.state == "accepted":
            tr.state, tr.endorser = "endorsed", e["actor"]
        elif action == "reject":
            tr.state = "rejected"
        elif action == "defer":
            tr.state = "pending"
        elif action == "withdraw":
            tr.state = "withdrawn"
    return tracks, problems


def replay_log(entries: Sequence[Mapping[str, Any]], revisions: Mapping[str, Sequence[Item]], as_of: str, policy: str = "single") -> Dict[str, Any]:
    """The state of the workspace at `as_of` (a UTC time), from the entries made by then and nothing later (test D1).

    Returns the counted items and their points, the pending and stale items, flags, the hash of the last entry used and a digest of the whole result.
    `policy` is `single` (accepted or endorsed items count) or `two_person` (only endorsed items count).
    """
    if policy not in POLICIES:
        raise DecisionRefused("POLICY_UNKNOWN")
    cut = _ts(as_of, "as_of")
    used = [e for e in entries if _ts(e["at"], "entry.at") <= cut]
    tracks, problems = _fold(used, revisions, cut)
    want = ("accepted", "endorsed") if policy == "single" else ("endorsed",)
    counted: List[str] = []
    flags: List[str] = list(problems)
    for it in sorted(tracks):
        tr = tracks[it]
        if tr.state not in want:
            continue
        seen = next(r for r in revisions[it] if r.payload_sha256 == tr.bound)
        if date.fromisoformat(seen.payload["evidence_date"]) > date.fromisoformat(as_of[:10]):
            flags.append("DATE_INCONSISTENT:" + it)  # accepted before its own evidence existed: not counted until the date passes
        else:
            counted.append(it)
    result: Dict[str, Any] = {
        "as_of": as_of,
        "policy": policy,
        "counted": counted,
        "counted_detail": [
            {"item_id": i, "bound_sha256": tracks[i].bound, "points": tracks[i].points, "acceptor": tracks[i].acceptor, "endorser": tracks[i].endorser}
            for i in counted
        ],
        "points": sum(tracks[i].points or 0 for i in counted),
        "pending": sorted(i for i, t in tracks.items() if t.state in ("pending", "stale")),
        "stale": sorted(i for i, t in tracks.items() if t.state == "stale"),
        "awaiting_endorsement": sorted(i for i, t in tracks.items() if t.state == "accepted") if policy == "two_person" else [],
        "rejected": sorted(i for i, t in tracks.items() if t.state == "rejected"),
        "withdrawn": sorted(i for i, t in tracks.items() if t.state == "withdrawn"),
        "flags": sorted(flags),
        "entries_used": len(used),
        "head_hash": used[-1]["hash"] if used else GENESIS_HASH,
    }
    result["replay_digest"] = sha256_hex(result)
    return result


# ---- ingestion and the workspace ---------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class IngestResult:
    """What an ingestion did: items added to the pending lane, candidates merged into an existing item with the same citation, variant and criterion,
    and candidates kept apart because the same key carries different points (a person decides)."""

    added: Tuple[str, ...]
    merged: Tuple[Dict[str, Any], ...]
    conflicts: Tuple[Dict[str, Any], ...]


class Workspace:
    """The 4g curation workspace. All times are passed in; nothing here reads a clock."""

    def __init__(
        self,
        *,
        policy: str = "single",
        reasons: Sequence[str] = DEFAULT_REASON_CODES,
        log: Optional[DecisionLog] = None,
        audit_sink: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> None:
        if policy not in POLICIES:
            raise DecisionRefused("POLICY_UNKNOWN")
        if not reasons or any(not isinstance(r, str) or not _REASON_FORM.match(r) for r in reasons):
            raise ContractError("NOT_IN_LIST", "reasons")
        self.policy = policy
        self.reasons = tuple(reasons)
        self.log = log if log is not None else DecisionLog()
        self.audit_sink: Callable[[Dict[str, Any]], None] = audit_sink if audit_sink is not None else MemoryAuditSink()
        self.revisions: Dict[str, List[Item]] = {}
        self.kinds: Dict[str, List[str]] = {}
        self.notes: Dict[int, str] = {}  # SL08 overlay stand-in: notes stay outside the chain; the entry holds only their digest

    # -- reading
    def item(self, item_id: str) -> Item:
        if item_id not in self.revisions:
            raise DecisionRefused("UNKNOWN_ITEM")
        return self.revisions[item_id][-1]

    def state_of(self, item_id: str) -> str:
        self.item(item_id)
        tracks, _ = _fold(self.log.entries, self.revisions, None)
        return tracks[item_id].state if item_id in tracks else "pending"

    # -- ingestion (SB4-17)
    def ingest(self, candidates: Iterable[Tuple[str, str, Mapping[str, Any]]], *, at: str) -> IngestResult:
        """Add `(item_id, kind, payload)` candidates to the pending lane, written as `draft` entries by the actor `machine`.

        A candidate with the same citation, variant and criterion as an existing item is merged into it (its kind is added to that item's kinds) unless its
        points differ, in which case both stay and the pair is reported. An id seen before with an equal payload is a no-op; with another payload it is a
        `ContractError` (use `change_payload`).
        """
        _ts(at, "at")
        added: List[str] = []
        merged: List[Dict[str, Any]] = []
        conflicts: List[Dict[str, Any]] = []
        for item_id, kind, payload in candidates:
            item = make_item(item_id, kind, payload)
            if item_id in self.revisions:
                if self.revisions[item_id][-1].payload_sha256 != item.payload_sha256:
                    raise ContractError("ID_REUSED_WITH_OTHER_PAYLOAD", "item_id")
                continue
            twin = next((r[-1] for r in self.revisions.values() if r[-1].dedupe_key == item.dedupe_key), None)
            if twin is not None and twin.points == item.points:
                self.kinds[twin.item_id] = sorted(set(self.kinds[twin.item_id]) | {kind})
                merged.append({"kept": twin.item_id, "dropped": item_id, "kinds": self.kinds[twin.item_id]})
                continue
            if twin is not None:
                conflicts.append({"item_id": item_id, "same_key_as": twin.item_id})
            self.revisions[item_id] = [item]
            self.kinds[item_id] = [kind]
            self.log.append({"at": at, "actor": "machine", "action": "draft", "item_id": item_id})
            added.append(item_id)
        return IngestResult(tuple(added), tuple(merged), tuple(conflicts))

    def change_payload(self, item_id: str, payload: Mapping[str, Any], *, at: str) -> Dict[str, Any]:
        """Record that an item's payload changed (the system writes it): an accepted item becomes `stale` and must be decided again on the new payload."""
        current = self.item(item_id)
        new = make_item(item_id, current.kind, payload)
        if new.payload_sha256 == current.payload_sha256:
            raise ContractError("PAYLOAD_UNCHANGED", "payload")
        self._check_time(at)
        self.revisions[item_id].append(new)
        return self.log.append({"at": at, "actor": "system", "action": "payload_changed", "item_id": item_id, "new_sha256": new.payload_sha256})

    # -- decisions (SB4-14, SB4-15)
    def _check_time(self, at: str) -> None:
        stamp = _ts(at, "at")
        last = self.log.last_at
        if last is not None and stamp < _ts(last, "entry.at"):
            raise DecisionRefused("CLOCK_SKEW")

    def check(self, d: Decision, note: Optional[str] = None) -> None:
        """Raise `DecisionRefused` with the first rule the decision breaks; return None when it may be written."""
        if d.action not in HUMAN_ACTIONS:
            raise DecisionRefused("UNKNOWN_ACTION")
        if not isinstance(d.actor, str) or not TOKEN.match(d.actor) or d.actor in SYSTEM_ACTORS:
            raise DecisionRefused("HUMAN_SESSION_REQUIRED")
        item = self.item(d.item_id)
        if d.seq != self.log.next_seq:
            raise DecisionRefused("SEQ_CONFLICT")
        self._check_time(d.at)
        if d.action != "defer" and d.reason_code not in self.reasons:
            raise DecisionRefused("REASON_NOT_IN_LIST")
        tracks, _ = _fold(self.log.entries, self.revisions, None)
        track = tracks.get(d.item_id)
        state = track.state if track else "pending"
        if d.action in ("accept", "modify", "endorse") and d.bound_sha256 != item.payload_sha256:
            raise DecisionRefused("STALE_BOUND_HASH")
        if d.action == "endorse":
            if state != "accepted":
                raise DecisionRefused("NOT_ACCEPTED")
            if track is not None and d.actor == track.acceptor:
                raise DecisionRefused("ENDORSER_IS_ACCEPTOR")
        elif d.action not in ALLOWED_ACTIONS[state]:
            raise DecisionRefused("ACTION_NOT_ALLOWED_IN_STATE")
        if d.action in ("accept", "modify") and item.points is None:
            raise DecisionRefused("POINTS_MISSING")
        if d.action == "modify":
            new, old = d.modified_points, item.points
            if new is None or isinstance(new, bool) or not isinstance(new, (int, float)) or new == 0 or new * old <= 0 or abs(new) >= abs(old):
                raise DecisionRefused("RAISE_NOT_ALLOWED")  # reviewers may lower a draft's strength, never raise it (decision SB4-D7 (a))
        if note is not None and screen_note(note) is not None:
            raise DecisionRefused("NOTE_REFUSED", screen_note(note))

    def decide(self, d: Decision, note: Optional[str] = None) -> Dict[str, Any]:
        """Write one decision: check it, send the audit event (a failing sink stores nothing), append the entry and return it.
        The optional note goes to the overlay; the entry keeps only its digest."""
        self.check(d, note)
        item = self.item(d.item_id)
        event = audit_event(d, d.bound_sha256 or item.payload_sha256)
        if not detail_tokens_ok(event["detail"]):
            raise DecisionRefused("REASON_NOT_IN_LIST")
        try:
            self.audit_sink(event)
        except Exception:
            raise DecisionRefused("AUDIT_APPEND_FAILED") from None
        entry = self.log.append(
            {
                "at": d.at,
                "actor": d.actor,
                "action": d.action,
                "item_id": d.item_id,
                "reason_code": d.reason_code,
                "bound_sha256": d.bound_sha256,
                "modified_points": d.modified_points if d.action == "modify" else None,
                "note_digest": sha256_hex(note) if note else None,
            }
        )
        if note:
            self.notes[entry["seq"]] = note
        return entry

    def decide_batch(self, batch: Sequence[Decision], notes: Optional[Sequence[Optional[str]]] = None) -> List[Dict[str, Any]]:
        """Bulk decisions are refused: one human act decides one item (test D3). A batch of one is judged as a single decision."""
        if len(batch) != 1:
            raise DecisionRefused("BULK_DECISION_FORBIDDEN")
        return [self.decide(batch[0], notes[0] if notes else None)]

    # -- outputs
    def replay(self, as_of: str, policy: Optional[str] = None) -> Dict[str, Any]:
        """The replay at `as_of` under the workspace policy (or another one, to compare)."""
        return replay_log(self.log.entries, self.revisions, as_of, policy or self.policy)

    def output(self, as_of: str, policy: Optional[str] = None) -> Dict[str, Any]:
        """`S4gOut` of SB4 section 2: policy, pending items, the replay and the evidence that may reach S04 (accepted items only, origin `curated_draft`)."""
        rep = self.replay(as_of, policy)
        to_s04 = []
        for row in rep["counted_detail"]:
            item = next(r for r in self.revisions[row["item_id"]] if r.payload_sha256 == row["bound_sha256"])
            to_s04.append(
                {
                    "item_id": row["item_id"],
                    "variant": item.payload["variant"],
                    "code": item.payload["code"],
                    "strength": strength_label(row["points"]),
                    "citation": item.payload["citation_ref"],
                    "points": row["points"],
                    "origin": "curated_draft",
                }
            )
        out: Dict[str, Any] = {
            "policy": rep["policy"],
            "pending": rep["pending"],
            "awaiting_endorsement": rep["awaiting_endorsement"],
            "replay": {"as_of": as_of, "counted": rep["counted"], "digest": rep["replay_digest"], "head_hash": rep["head_hash"]},
            "to_s04": to_s04,
            "flags": rep["flags"],
            "stale": rep["stale"],
            "abstentions": [make_abstention("PENDING_NOT_COUNTED", n=len(rep["pending"]))] if rep["pending"] else [],
            "graph_edges": self.reviewed_by_edges(as_of),
            "risk_ledger": risk_ledger("4g"),
            "notice": RUO_NOTICE,
        }
        return out

    def reviewed_by_edges(self, as_of: str) -> List[Dict[str, Any]]:
        """The `reviewed_by` L3 edges of the entries made by `as_of`: one per accept, modify or endorse (the shape of an edge is UNVERIFIED)."""
        cut = _ts(as_of, "as_of")
        return [
            {"type": "reviewed_by", "item_id": e["item_id"], "actor": e["actor"], "at": e["at"], "entry_hash": e["hash"]}
            for e in self.log.entries
            if e["action"] in ("accept", "modify", "endorse") and _ts(e["at"], "entry.at") <= cut
        ]

    def review_view(self, item_id: str) -> Dict[str, Any]:
        """The data a review screen shows (SB4-16, data part only; no interface is built): the evidence first, no action preselected, the closed reasons."""
        item = self.item(item_id)
        state = self.state_of(item_id)
        overlaps = cohort_overlaps([r[-1] for r in self.revisions.values()])
        return {
            "evidence": {"item_id": item_id, "kinds": self.kinds[item_id], "payload": dict(item.payload), "payload_sha256": item.payload_sha256},
            "state": state,
            "preselected_action": None,
            "actions": list(ALLOWED_ACTIONS[state]) + (["endorse"] if state == "accepted" else []),
            "reason_codes": list(self.reasons),
            "cohort_overlaps": [g for g in overlaps if item_id in g],
            "notice": RUO_NOTICE,
        }


def cohort_overlaps(items: Sequence[Item]) -> List[List[str]]:
    """Groups of two or more items that name the same cohort group for the same variant and criterion. They are shown to the reviewer; nothing is rejected
    automatically (a cohort counts once, and a person decides which item stands)."""
    groups: Dict[Tuple[Any, Any, Any], List[str]] = {}
    for item in items:
        group = item.payload.get("cohort_group")
        if group is not None:
            groups.setdefault((item.payload["variant"], item.payload["code"], group), []).append(item.item_id)
    return sorted(sorted(ids) for ids in groups.values() if len(ids) > 1)
