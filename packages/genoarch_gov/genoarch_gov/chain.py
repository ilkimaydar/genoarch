"""Append-only governance log: a hash chain over the versions of each case's governance record (SF1 section 4 "Audit"; the SF2 hash-chain pattern).

Each record carries `audit.prev_hash` (the previous version's `entry_hash`; none for version 1) and `audit.entry_hash` (the SHA-256 of the
canonical record without that field). `verify_chain` walks one chain and reports every break it can see; `GovernanceLog` keeps many chains and
refuses an append that does not follow the head; `dumps_jsonl` / `loads_jsonl` and the file helpers move a log to and from JSON lines. It is a pure
library: no database, no clock beyond an injected `now`, no network.

What a chain proves and what it does not, stated plainly:

* Editing a record without re-sealing it, reordering, duplicating, or removing a record from the head or the middle is detected.
* Editing a record and recomputing its hash breaks the next record's `prev_hash`, unless the edit is made to the last record. A hash chain is not a
  MAC: anyone who can write the file can recompute every hash after the point they edited. Real tamper evidence needs the head hash kept elsewhere.
* Removing records from the tail leaves a valid shorter chain. Only an `Anchor` (governance id, length and head hash recorded outside the log, for
  example in a daily anchor row, SF2 decision D-SF2-3) can reveal it. `verify_chain(..., anchor=...)` checks one.
"""
from __future__ import annotations

import copy
import json
import os
import tempfile
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Optional, Union

from genoarch_schema.canonical import canonical_json
from genoarch_schema.governance import GovernanceRecord

from .amendment import check_amendment
from .clock import aware_utc
from .contracts import Decision
from .loader import load_record, record_data

_TIME = "%Y-%m-%dT%H:%M:%SZ"
_ZERO_HASH = "0" * 64

# Kinds of problem a chain report can carry (closed set; tests assert it).
PROBLEM_KINDS: tuple[str, ...] = (
    "not_a_chain", "record_rejected", "bad_start", "version_gap", "bad_link", "id_changed", "time_goes_back", "duplicate",
    "truncated", "anchor_mismatch", "case_in_use",
)


def seal(body: Mapping[str, Any]) -> dict[str, Any]:
    """A copy of a record body whose `audit.entry_hash` is computed from the rest. The body must otherwise be a valid record; this only hashes.

    It does not sign, attest or approve anything: it is the function a record writer calls after a human-reviewed change has been put into the body.
    """
    data = copy.deepcopy(dict(body))
    audit = dict(data.get("audit") or {})
    audit["entry_hash"] = _ZERO_HASH
    data["audit"] = audit
    record = GovernanceRecord.model_validate(data)
    audit["entry_hash"] = record.compute_entry_hash()
    return data


@dataclass(frozen=True)
class ChainProblem:
    """One break found in a chain: the position (0-based) in the list given, a kind from PROBLEM_KINDS, and a short fixed-text message."""

    index: int
    kind: str
    message: str
    code: Optional[str] = None  # the GOV_* code of a rejected record, when there is one

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, "index": self.index, "kind": self.kind, "message": self.message}


@dataclass(frozen=True)
class ChainReport:
    ok: bool
    length: int
    head_hash: Optional[str]
    problems: tuple[ChainProblem, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {"head_hash": self.head_hash, "length": self.length, "ok": self.ok, "problems": [p.as_dict() for p in self.problems]}


@dataclass(frozen=True)
class Anchor:
    """Where a chain stood when it was last recorded outside the log: how many versions it had and the hash of the last one."""

    governance_id: str
    length: int
    head_hash: str

    def __post_init__(self) -> None:
        if not (isinstance(self.governance_id, str) and isinstance(self.head_hash, str) and isinstance(self.length, int)) or isinstance(self.length, bool):
            raise TypeError("an anchor needs a governance id, a length and a head hash")
        if self.length < 1:
            raise ValueError("an anchor covers at least one version")

    def as_dict(self) -> dict[str, Any]:
        return {"governance_id": self.governance_id, "head_hash": self.head_hash, "length": self.length}


def anchor_of(records: Iterable[Any]) -> Anchor:
    """The anchor of a chain as it stands. Raises ValueError when the chain is empty or does not verify."""
    items = list(records)
    report = verify_chain(items)
    if not report.ok or not report.length or report.head_hash is None:
        raise ValueError("only a chain that verifies can be anchored")
    last, _ = load_record(items[-1])
    if last is None:
        raise ValueError("only a chain that verifies can be anchored")
    return Anchor(last.governance_id, report.length, report.head_hash)


def _stored_hash(raw: Any) -> Optional[str]:
    try:
        value = raw.audit.entry_hash if isinstance(raw, GovernanceRecord) else raw["audit"]["entry_hash"]
    except Exception:  # noqa: BLE001 - anything unreadable has no usable stored hash
        return None
    return value if isinstance(value, str) else None


def _items(records: Any) -> Optional[list[Any]]:
    if isinstance(records, (Mapping, str, bytes, GovernanceRecord)):
        return None
    try:
        return list(records)
    except TypeError:
        return None


def verify_chain(records: Iterable[Any], *, anchor: Optional[Anchor] = None) -> ChainReport:
    """Verify one case's chain of versions, oldest first. Never raises for bad data: every break is a `ChainProblem`.

    Checks per record: it loads and its hash matches (the gate's loader); version 1 has no `prev_hash` and each later version is the previous plus
    one with `prev_hash` equal to the previous `entry_hash`; the case and governance ids do not change; `created_at` does not go back; no entry
    hash repeats. With an anchor: the chain is not shorter than the anchor and the entry at the anchored length has the anchored hash.
    """
    items = _items(records)
    if items is None:
        return ChainReport(False, 0, None, (ChainProblem(0, "not_a_chain", "the chain must be a list of records"),))
    problems: list[ChainProblem] = []
    loaded: list[Optional[GovernanceRecord]] = []
    for index, raw in enumerate(items):
        record, rejection = load_record(raw)
        loaded.append(record)
        if record is None and rejection is not None:
            problems.append(ChainProblem(index, "record_rejected", rejection.reason, rejection.code.value))
    first: Optional[GovernanceRecord] = None
    previous_hash: Optional[str] = None
    previous_time: Optional[str] = None
    seen: set[str] = set()
    for index, record in enumerate(loaded):
        stored = _stored_hash(items[index])
        if record is None:
            previous_hash = stored
            continue
        if first is None:
            first = record
        if index == 0:
            if record.record_version != 1 or record.audit.prev_hash is not None:
                problems.append(ChainProblem(0, "bad_start", "the chain does not start at version 1 with no predecessor"))
        else:
            if record.record_version != index + 1:
                problems.append(ChainProblem(index, "version_gap", "the version number does not follow the previous entry"))
            if previous_hash is None or record.audit.prev_hash != previous_hash:
                problems.append(ChainProblem(index, "bad_link", "prev_hash does not match the previous entry hash"))
        if record.governance_id != first.governance_id or record.case_id != first.case_id:
            problems.append(ChainProblem(index, "id_changed", "the case or governance id differs from the first entry"))
        if previous_time is not None and record.created_at < previous_time:
            problems.append(ChainProblem(index, "time_goes_back", "created_at is earlier than the previous entry"))
        if record.audit.entry_hash in seen:
            problems.append(ChainProblem(index, "duplicate", "this entry hash already appears earlier in the chain"))
        seen.add(record.audit.entry_hash)
        previous_hash, previous_time = record.audit.entry_hash, record.created_at
    head = loaded[-1].audit.entry_hash if loaded and loaded[-1] is not None else None
    if anchor is not None:
        if first is not None and anchor.governance_id != first.governance_id:
            problems.append(ChainProblem(0, "anchor_mismatch", "the anchor belongs to a different governance id"))
        elif len(items) < anchor.length:
            problems.append(ChainProblem(max(len(items) - 1, 0), "truncated", "the chain is shorter than its anchor: entries were removed from the end"))
        else:
            at_anchor = loaded[anchor.length - 1]
            if at_anchor is None or at_anchor.audit.entry_hash != anchor.head_hash:
                problems.append(ChainProblem(anchor.length - 1, "anchor_mismatch", "the entry at the anchored length does not have the anchored hash"))
    return ChainReport(not problems, len(items), head, tuple(problems))


class ChainBroken(ValueError):
    """Raised when a log or file does not verify. `.report` holds the per-chain reports."""

    def __init__(self, message: str, reports: Mapping[str, ChainReport]) -> None:
        super().__init__(message)
        self.reports = dict(reports)


class LogRefused(ValueError):
    """Raised by `GovernanceLog.append` when a record may not be appended. `.kind` is a PROBLEM_KINDS value or "amendment_denied"."""

    def __init__(self, kind: str, reason: str, decision: Optional[Decision] = None) -> None:
        super().__init__(f"{kind}: {reason}")
        self.kind = kind
        self.reason = reason
        self.decision = decision


class GovernanceLog:
    """Many chains, one per governance id, in append order. Records are verified on the way in and the log only grows."""

    def __init__(self) -> None:
        self._records: list[GovernanceRecord] = []
        self._chains: dict[str, list[GovernanceRecord]] = {}
        self._case_owner: dict[str, str] = {}

    @classmethod
    def from_records(cls, records: Iterable[Any], *, anchors: Iterable[Anchor] = ()) -> "GovernanceLog":
        """Build a log from stored records (file order). Raises `ChainBroken` unless every chain verifies, and the anchors given hold."""
        items = _items(records)
        if items is None:
            raise ChainBroken("the log must be a list of records", {})
        grouped: dict[str, list[Any]] = {}
        accepted: list[GovernanceRecord] = []
        unreadable: list[int] = []
        for index, raw in enumerate(items):
            record, _ = load_record(raw)
            if record is None:
                unreadable.append(index)
                continue
            accepted.append(record)
            grouped.setdefault(record.governance_id, []).append(raw)
        reports: dict[str, ChainReport] = {}
        by_id = {anchor.governance_id: anchor for anchor in anchors}
        for governance_id, chain in grouped.items():
            reports[governance_id] = verify_chain(chain, anchor=by_id.get(governance_id))
        for governance_id in sorted(set(by_id) - set(grouped)):
            reports[governance_id] = ChainReport(False, 0, None, (ChainProblem(0, "truncated", "an anchored chain has no entries in the log"),))
        if unreadable:
            reports["<unreadable>"] = ChainReport(
                False, len(unreadable), None, tuple(ChainProblem(i, "record_rejected", "an entry does not load or does not match its hash") for i in unreadable)
            )
        if any(not report.ok for report in reports.values()):
            raise ChainBroken("the log does not verify", reports)
        log = cls()
        for record in accepted:
            owner = log._case_owner.get(record.case_id)
            if owner is not None and owner != record.governance_id:
                problem = ChainProblem(0, "case_in_use", "a case has one chain")
                raise ChainBroken("a case has two chains", {record.governance_id: ChainReport(False, 0, None, (problem,))})
            log._remember(record)
        return log

    def _remember(self, record: GovernanceRecord) -> None:
        self._records.append(record)
        self._chains.setdefault(record.governance_id, []).append(record)
        self._case_owner[record.case_id] = record.governance_id

    def append(self, record: Any, *, now: Optional[datetime] = None) -> GovernanceRecord:
        """Append the next version. Raises `LogRefused` unless the record loads, follows the head of its chain (or starts one), and the amendment rule
        passes (widening needs a newer attestation, SF1 section 4). Returns the loaded record."""
        loaded, rejection = load_record(record)
        if loaded is None:
            raise LogRefused("record_rejected", rejection.reason if rejection else "the record does not load")
        chain = self._chains.get(loaded.governance_id)
        if chain is None:
            if loaded.record_version != 1 or loaded.audit.prev_hash is not None:
                raise LogRefused("bad_start", "a new chain starts at version 1 with no predecessor")
            if loaded.case_id in self._case_owner:
                raise LogRefused("case_in_use", "this case already has a chain under another governance id")
            self._remember(loaded)
            return loaded
        head = chain[-1]
        if loaded.case_id != head.case_id:
            raise LogRefused("id_changed", "the case id differs from the chain")
        if loaded.record_version != head.record_version + 1:
            raise LogRefused("version_gap", "the version number does not follow the head")
        if loaded.audit.prev_hash != head.audit.entry_hash:
            raise LogRefused("bad_link", "prev_hash does not match the head entry hash")
        if loaded.created_at < head.created_at:
            raise LogRefused("time_goes_back", "created_at is earlier than the head")
        decision = check_amendment(head, loaded, now=now)
        if not decision.allowed:
            raise LogRefused("amendment_denied", decision.reason, decision)
        self._remember(loaded)
        return loaded

    def __len__(self) -> int:
        return len(self._records)

    def records(self) -> tuple[GovernanceRecord, ...]:
        return tuple(self._records)

    def governance_ids(self) -> tuple[str, ...]:
        return tuple(self._chains)

    def chain(self, governance_id: str) -> tuple[GovernanceRecord, ...]:
        return tuple(self._chains.get(governance_id, ()))

    def head(self, governance_id: str) -> Optional[GovernanceRecord]:
        chain = self._chains.get(governance_id)
        return chain[-1] if chain else None

    def in_force_at(self, governance_id: str, moment: datetime) -> Optional[GovernanceRecord]:
        """The version in force at `moment`: the newest version created at or before it, or None."""
        text = aware_utc(moment).strftime(_TIME)
        found: Optional[GovernanceRecord] = None
        for record in self._chains.get(governance_id, ()):
            if record.created_at <= text:
                found = record
        return found

    def anchor(self, governance_id: str) -> Anchor:
        chain = self._chains.get(governance_id)
        if not chain:
            raise KeyError("no chain for this governance id")
        return Anchor(governance_id, len(chain), chain[-1].audit.entry_hash)

    def verify(self, *, anchors: Iterable[Anchor] = ()) -> dict[str, ChainReport]:
        by_id = {anchor.governance_id: anchor for anchor in anchors}
        return {gid: verify_chain(chain, anchor=by_id.get(gid)) for gid, chain in self._chains.items()}

    def dumps(self) -> str:
        return dumps_jsonl(self._records)


# ---- JSON lines ---------------------------------------------------------------------------------------------------------------

class JsonlError(ValueError):
    """A JSON-lines log that cannot be read; `.line` is the 1-based line number."""

    def __init__(self, line: int, reason: str) -> None:
        super().__init__(f"line {line}: {reason}")
        self.line = line
        self.reason = reason


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _no_constants(name: str) -> Any:
    raise ValueError("non-finite number")


def dumps_jsonl(records: Iterable[Any]) -> str:
    """One canonical JSON object per line, each line ending in a newline. Deterministic: the same records give the same bytes."""
    lines: list[str] = []
    for record in records:
        data = record_data(record) if isinstance(record, GovernanceRecord) else dict(record)
        lines.append(canonical_json(data) + "\n")
    return "".join(lines)


def loads_jsonl(text: str) -> list[dict[str, Any]]:
    """Parse a JSON-lines log into dictionaries. Rejects blank lines, lines that are not objects, duplicate keys and NaN or Infinity."""
    if not isinstance(text, str):
        raise TypeError("the log text must be a string")
    if text == "":
        return []
    if not text.endswith("\n"):
        raise JsonlError(text.count("\n") + 1, "the last line has no newline (a partial write?)")
    records: list[dict[str, Any]] = []
    for number, line in enumerate(text[:-1].split("\n"), start=1):
        if not line.strip():
            raise JsonlError(number, "blank line")
        try:
            value = json.loads(line, object_pairs_hook=_no_duplicates, parse_constant=_no_constants)
        except ValueError as exc:
            raise JsonlError(number, "not valid JSON (" + type(exc).__name__ + ")") from None
        if not isinstance(value, dict):
            raise JsonlError(number, "a log line must be a JSON object")
        records.append(value)
    return records


def read_log(path: Union[str, Path]) -> GovernanceLog:
    """Read and verify a JSON-lines governance log. Raises `JsonlError`, or `ChainBroken` when a chain does not verify."""
    with open(path, encoding="utf-8", newline="") as handle:
        text = handle.read()
    return GovernanceLog.from_records(loads_jsonl(text))


def write_log(path: Union[str, Path], log: GovernanceLog, *, overwrite: bool = False) -> None:
    """Write a whole log. Refuses to replace an existing file unless `overwrite` is true; the write goes through a temporary file in the same folder."""
    target = Path(path)
    if target.exists() and not overwrite:
        raise FileExistsError("the log file already exists; the log is append-only, use append_record")
    reports = log.verify()
    if any(not report.ok for report in reports.values()):
        raise ChainBroken("the log does not verify", reports)
    handle, temp_name = tempfile.mkstemp(dir=str(target.parent), prefix=".gov_log_", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(log.dumps())
        os.replace(temp_name, target)
    except BaseException:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
        raise


def append_record(path: Union[str, Path], record: Any, *, now: Optional[datetime] = None) -> GovernanceRecord:
    """Verify the file's log, append one record to it, and add one line to the file. A single writer is assumed: there is no locking here."""
    target = Path(path)
    log = read_log(target) if target.exists() else GovernanceLog()
    loaded = log.append(record, now=now)
    with open(target, "a", encoding="utf-8", newline="\n") as stream:
        stream.write(dumps_jsonl([loaded]))
    return loaded
