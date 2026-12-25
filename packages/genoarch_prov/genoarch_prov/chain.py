"""Append-only JSONL provenance log with a hash chain, and a verifier.

Each event is one canonical-JSON line. Every event stores ``prev_hash`` (the hash of the event before it, or
``GENESIS_HASH`` for the first) and ``hash`` (SHA-256 of the event without its own ``hash`` field). The verifier
re-derives every hash and link, so an edit, an insertion, a deletion, a reorder or a duplicate breaks the chain at a
named line. A chain alone cannot see a cut at the tail or a full rewrite by someone who recomputes every hash: for that
publish ``ProvenanceLog.anchor()`` somewhere the writer cannot edit and pass it to ``verify_chain(..., anchor=...)``
(A10 section 3.3 makes the log the system of record; ENG01 section 10 lists a daily public anchor).

Event kinds follow A10 section 3.3 (``prov_kind``) plus the SF6 additions for blocked, cancelled and preempted stages.
The log never reads a clock: the caller passes ``at`` (an injected clock in the runner), so output is byte-stable.
"""
from __future__ import annotations

import json
import re
from collections.abc import Mapping as AbcMapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, NamedTuple, Sequence

from .canonical import MAX_DEPTH, canonical_json, exceeds_depth, is_hex64, parse_utc_timestamp, sha256_hex
from .errors import ProvError, looks_sensitive, redact

GENESIS_HASH = "0" * 64

# A10 section 3.3 prov_kind, in the order A10 lists them.
A10_EVENT_KINDS: tuple[str, ...] = (
    "run_started", "stage_started", "stage_succeeded", "stage_abstained", "stage_failed", "stage_skipped", "stage_denied",
    "resource_called", "cache_hit", "model_invoked", "credits_reserved", "credits_settled", "credits_refunded", "report_emitted",
)
# SF6 section 2 and 4.1 statuses and failure handling that A10's list lacks.
SF6_EVENT_KINDS: tuple[str, ...] = (
    "stage_blocked", "stage_attempt_failed", "stage_preempted", "stage_cancelling", "stage_cancelled", "run_cancel_requested", "run_finished",
)
EVENT_KINDS: tuple[str, ...] = A10_EVENT_KINDS + SF6_EVENT_KINDS

EVENT_FIELDS: tuple[str, ...] = (
    "seq", "kind", "run_id", "at", "stage", "activity", "agent", "used", "generated", "params_hash", "output_hash", "duration_ms", "detail",
    "prev_hash", "hash",
)

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")
_STAGE = re.compile(r"[a-z][a-z0-9_]{0,62}")


class EventRejected(ProvError):
    """An event was refused before it was written (unknown kind, bad field, sensitive string)."""


class ChainCorruptError(ProvError):
    """The log on disk failed verification, so nothing may be appended to it."""

    def __init__(self, report: "ChainReport") -> None:
        codes = sorted({p.code for p in report.problems})
        super().__init__(f"provenance log failed verification: {', '.join(codes)}")
        self.report = report


class Anchor(NamedTuple):
    """Event count and head hash, to be published outside the writer's reach."""

    count: int
    head_hash: str


@dataclass(frozen=True)
class ChainProblem:
    """One verification finding."""

    code: str
    line_no: int
    seq: int | None
    message: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "message", redact(self.message))

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "line_no": self.line_no, "seq": self.seq, "message": self.message}


@dataclass(frozen=True)
class ChainReport:
    """Result of verifying a log."""

    ok: bool
    count: int
    head_hash: str
    problems: tuple[ChainProblem, ...]
    anchor_checked: bool

    def codes(self) -> list[str]:
        """Sorted distinct problem codes."""
        return sorted({p.code for p in self.problems})

    def to_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "count": self.count, "head_hash": self.head_hash, "anchor_checked": self.anchor_checked,
                "problems": [p.to_dict() for p in self.problems]}


def event_hash(event_without_hash: Mapping[str, Any]) -> str:
    """Hash of an event dictionary that does not contain the ``hash`` field."""
    return sha256_hex(dict(event_without_hash))


def sensitive_paths(value: Any, path: str = "$") -> list[str]:
    """Paths of strings in ``value`` that look like an email address or a well-known credential (a heuristic backstop, not de-identification)."""
    found: list[str] = []
    if isinstance(value, str):
        if looks_sensitive(value):
            found.append(path)
    elif isinstance(value, (list, tuple)):
        for i, item in enumerate(value):
            found.extend(sensitive_paths(item, f"{path}[{i}]"))
    elif isinstance(value, AbcMapping):
        for key, item in value.items():
            key_hits = sensitive_paths(key, f"{path}.<key>")
            found.extend(key_hits)
            found.extend(sensitive_paths(item, f"{path}.{'<key>' if key_hits else key}"))
    return found


def _scan_sensitive(value: Any, path: str) -> None:
    """Refuse an event field that holds a string which looks like an email address or a credential."""
    hits = sensitive_paths(value, path)
    if hits:
        raise EventRejected(f"value at {hits[0]} looks like an email address or a credential")


def _hash_or_none(name: str, value: Any) -> None:
    if value is not None and not is_hex64(value):
        raise EventRejected(f"{name} must be a 64-character lower-case hex digest or None")


def _build_event(seq: int, prev_hash: str, kind: str, run_id: str, at: str, stage: str | None, activity: str | None, agent: Mapping[str, Any] | None,
                 used: Sequence[Any] | None, generated: Sequence[Any] | None, params_hash: str | None, output_hash: str | None,
                 duration_ms: int | None, detail: Mapping[str, Any] | None) -> dict[str, Any]:
    """Validate the fields and return the event dictionary including its hash."""
    if kind not in EVENT_KINDS:
        raise EventRejected(f"unknown event kind {kind!r}")
    if not isinstance(run_id, str) or not _ID.fullmatch(run_id):
        raise EventRejected("run_id must match ^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
    if parse_utc_timestamp(at) is None:
        raise EventRejected("at must be a real ISO-8601 UTC time ending in Z, for example 2026-12-23T10:00:00.000Z")
    if stage is not None and (not isinstance(stage, str) or not _STAGE.fullmatch(stage)):
        raise EventRejected("stage must match ^[a-z][a-z0-9_]{0,62}$")
    _hash_or_none("params_hash", params_hash)
    _hash_or_none("output_hash", output_hash)
    if activity is not None and not isinstance(activity, str):
        raise EventRejected("activity must be a string or None")
    for name, mapping in (("agent", agent), ("detail", detail)):
        if mapping is not None and not isinstance(mapping, AbcMapping):
            raise EventRejected(f"{name} must be a mapping or None")
    for name, items in (("used", used), ("generated", generated)):
        if items is not None and not isinstance(items, (list, tuple)):
            raise EventRejected(f"{name} must be a list or None")
    if duration_ms is not None and (isinstance(duration_ms, bool) or not isinstance(duration_ms, int) or duration_ms < 0):
        raise EventRejected("duration_ms must be a non-negative integer or None")
    event: dict[str, Any] = {
        "seq": seq, "kind": kind, "run_id": run_id, "at": at, "stage": stage, "activity": activity,
        "agent": dict(agent) if agent is not None else None,
        "used": list(used) if used is not None else [], "generated": list(generated) if generated is not None else [],
        "params_hash": params_hash, "output_hash": output_hash, "duration_ms": duration_ms,
        "detail": dict(detail) if detail is not None else {}, "prev_hash": prev_hash,
    }
    for name in ("activity", "agent", "used", "generated", "detail"):
        if exceeds_depth(event[name]):
            raise EventRejected(f"{name} is nested deeper than {MAX_DEPTH} levels")
        _scan_sensitive(event[name], name)
    try:
        event["hash"] = event_hash(event)
    except (TypeError, ValueError) as exc:
        raise EventRejected(f"event is not canonical-JSON serialisable: {exc}") from exc
    return event


def _parse_lines(lines: Iterable[str]) -> list[tuple[int, Any, str | None, str]]:
    """Return (line_no, parsed object, parse error, raw line) for every non-terminator line."""
    out: list[tuple[int, Any, str | None, str]] = []
    for line_no, raw in enumerate(lines, start=1):
        text = raw.rstrip("\r\n")
        if not text.strip():
            out.append((line_no, None, "blank line", text))
            continue
        try:
            out.append((line_no, json.loads(text), None, text))
        except ValueError as exc:
            out.append((line_no, None, f"not valid JSON: {exc}", text))
        except RecursionError:
            out.append((line_no, None, "not valid JSON: nested too deeply", text))
    return out


def _verify_parsed(items: list[tuple[int, Any, str | None, str]], anchor: Anchor | None, kinds: Sequence[str], check_canonical: bool) -> ChainReport:
    problems: list[ChainProblem] = []
    expected_prev = GENESIS_HASH
    expected_seq = 1
    count = 0
    head = GENESIS_HASH
    for line_no, obj, error, raw in items:
        if error is not None:
            code = "BLANK_LINE" if error == "blank line" else "MALFORMED_LINE"
            problems.append(ChainProblem(code, line_no, None, error))
            continue
        if not isinstance(obj, dict):
            problems.append(ChainProblem("NOT_AN_OBJECT", line_no, None, "line is JSON but not an object"))
            continue
        seq = obj.get("seq") if isinstance(obj.get("seq"), int) and not isinstance(obj.get("seq"), bool) else None
        missing = [f for f in EVENT_FIELDS if f not in obj]
        extra = sorted(set(obj) - set(EVENT_FIELDS))
        if missing:
            problems.append(ChainProblem("MISSING_FIELD", line_no, seq, f"missing {', '.join(missing)}"))
        if extra:
            problems.append(ChainProblem("UNKNOWN_FIELD", line_no, seq, f"unexpected {', '.join(extra)}"))
        if missing:
            continue
        count += 1
        if obj["kind"] not in kinds:
            problems.append(ChainProblem("UNKNOWN_KIND", line_no, seq, f"kind {obj['kind']!r} is not a known event kind"))
        stored_hash, stored_prev = obj["hash"], obj["prev_hash"]
        if not is_hex64(stored_hash) or not is_hex64(stored_prev):
            problems.append(ChainProblem("BAD_HASH_FORMAT", line_no, seq, "hash and prev_hash must be 64-character lower-case hex"))
        else:
            try:
                recomputed = event_hash({k: v for k, v in obj.items() if k != "hash"})
            except (TypeError, ValueError) as exc:
                recomputed = None
                problems.append(ChainProblem("HASH_MISMATCH", line_no, seq, f"event cannot be re-hashed: {exc}"))
            if recomputed is not None and recomputed != stored_hash:
                problems.append(ChainProblem("HASH_MISMATCH", line_no, seq, "event content does not match its stored hash (edited)"))
            if stored_prev != expected_prev:
                problems.append(ChainProblem("PREV_HASH_MISMATCH", line_no, seq,
                                             "prev_hash does not match the previous event (inserted, deleted or reordered)"))
            expected_prev = stored_hash
            head = stored_hash
        if seq is None:
            problems.append(ChainProblem("BAD_SEQ", line_no, None, "seq is not an integer"))
        else:
            if seq != expected_seq:
                problems.append(ChainProblem("BAD_SEQ", line_no, seq, f"expected seq {expected_seq}, found {seq}"))
            expected_seq = seq + 1
        if check_canonical:
            try:
                if canonical_json(obj) != raw:
                    problems.append(ChainProblem("NON_CANONICAL_LINE", line_no, seq, "line is not the canonical serialisation of its own content"))
            except (TypeError, ValueError):
                problems.append(ChainProblem("NON_CANONICAL_LINE", line_no, seq, "line cannot be canonicalised"))
    if anchor is not None:
        anchor_head = anchor.head_hash
        if count != anchor.count or head != anchor_head:
            problems.append(ChainProblem(
                "ANCHOR_MISMATCH", 0, None,
                f"log has {count} events with head {head[:12]}, the anchor says {anchor.count} with head {anchor_head[:12]} (cut or rewritten)"))
    return ChainReport(not problems, count, head, tuple(problems), anchor is not None)


def verify_chain(source: str | Path | Iterable[str], *, anchor: Anchor | None = None, kinds: Sequence[str] = EVENT_KINDS) -> ChainReport:
    """Verify a log given as a file path or as an iterable of lines; pass an anchor to also catch tail cuts and full rewrites."""
    if isinstance(source, (str, Path)):
        data = Path(source).read_bytes()
        lines: list[str] = []
        for chunk in data.splitlines():
            try:
                lines.append(chunk.decode("utf-8"))
            except UnicodeDecodeError:
                lines.append("\x00not-utf-8")
    else:
        lines = list(source)
    return _verify_parsed(_parse_lines(lines), anchor, kinds, True)


def verify_events(events: Sequence[Mapping[str, Any]], *, anchor: Anchor | None = None, kinds: Sequence[str] = EVENT_KINDS) -> ChainReport:
    """Verify events that were already parsed (the lines are rebuilt in canonical form, so only content and links are checked)."""
    items: list[tuple[int, Any, str | None, str]] = []
    for line_no, event in enumerate(events, start=1):
        try:
            items.append((line_no, dict(event), None, canonical_json(dict(event))))
        except (TypeError, ValueError) as exc:
            items.append((line_no, None, f"event is not canonical-JSON serialisable: {exc}", ""))
    return _verify_parsed(items, anchor, kinds, False)


def read_events(path: str | Path) -> list[dict[str, Any]]:
    """Parse the log without verifying it; use ``load_verified`` when the chain matters."""
    out: list[dict[str, Any]] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


def load_verified(path: str | Path, *, anchor: Anchor | None = None) -> list[dict[str, Any]]:
    """Return the events after verifying the chain (and the anchor when given); raise ChainCorruptError otherwise."""
    report = verify_chain(path, anchor=anchor)
    if not report.ok:
        raise ChainCorruptError(report)
    return read_events(path)


class ProvenanceLog:
    """Append-only JSONL log with a hash chain. One writer at a time; the file is verified when it is opened."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._count = 0
        self._head = GENESIS_HASH
        if self.path.exists() and self.path.stat().st_size > 0:
            report = verify_chain(self.path)
            if not report.ok:
                raise ChainCorruptError(report)
            self._count, self._head = report.count, report.head_hash

    @property
    def count(self) -> int:
        """Number of events in the log."""
        return self._count

    @property
    def head_hash(self) -> str:
        """Hash of the last event, or GENESIS_HASH for an empty log."""
        return self._head

    def anchor(self) -> Anchor:
        """The current count and head, to publish outside the writer's reach."""
        return Anchor(self._count, self._head)

    def append(self, kind: str, *, run_id: str, at: str, stage: str | None = None, activity: str | None = None,
               agent: Mapping[str, Any] | None = None, used: Sequence[Any] | None = None, generated: Sequence[Any] | None = None,
               params_hash: str | None = None, output_hash: str | None = None, duration_ms: int | None = None,
               detail: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Validate, hash-chain and write one event; return it. Nothing is written when validation fails. Missing parent directories are created."""
        event = _build_event(self._count + 1, self._head, kind, run_id, at, stage, activity, agent, used, generated, params_hash, output_hash,
                             duration_ms, detail)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(canonical_json(event) + "\n")
        self._count += 1
        self._head = event["hash"]
        return event

    def events(self) -> list[dict[str, Any]]:
        """All events currently on disk (parsed, not re-verified)."""
        return read_events(self.path) if self.path.exists() else []
