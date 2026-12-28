"""F6d, the local audit chain (SX2 section 4, F6d item 2; task SX2-13).

An offline run keeps its own hash-chained audit rows: what was refused at start, every outbound attempt (guard, destination class, kind; never an
address), and every export. A row is `{seq, action, outcome, detail, prev_hash, row_hash}`; `row_hash` is the SHA-256 of the previous row's hash written
as text, followed by the canonical JSON of the row without its own `row_hash`. That is the construction of the SX2 reference model, and the rows of the
SX2 example file `f6d_local_profile.synthetic.json` verify under it (a test checks this byte for byte).

What the chain shows and does not show: editing, deleting, inserting or reordering a row breaks it at the first row that no longer fits. A forger who can
rewrite the whole file can recompute every hash, and cutting rows from the end is invisible unless the verifier holds an `Anchor` (row count and head
hash) that was taken earlier and kept somewhere the writer cannot edit. Nothing here signs, timestamps or locks anything.

Detail values are short tokens only; the registered detail keys per action are closed (`local.start`: `code`, `network`; `egress.attempt`: `guard`,
`dest_class`, `kind`; `local.export`: `files`, `level`). The row has no time field: the chain orders rows, it does not date them.
"""
import hashlib
import re
from dataclasses import dataclass, field
from typing import Any, Dict, FrozenSet, List, Mapping, Optional, Sequence, Tuple

from genoarch_schema import canonical_json

from .audit import OUTCOMES, TOKEN

GENESIS_HASH = "0" * 64
_WORD = re.compile(r"^[a-z][a-z0-9_]{0,31}$")  # `guard`, `dest_class` and `kind` are lower-case words, so an address or a name cannot be written into them
CLASS_WORD_KEYS = frozenset({"guard", "dest_class", "kind"})
LOCAL_ACTIONS: Dict[str, FrozenSet[str]] = {
    "local.start": frozenset({"code", "network"}),
    "egress.attempt": frozenset({"guard", "dest_class", "kind"}),
    "local.export": frozenset({"files", "level"}),
}


@dataclass(frozen=True)
class Anchor:
    """Row count and head hash taken at one time. Keep it where the writer cannot edit it."""

    count: int
    head_hash: str


@dataclass(frozen=True)
class ChainResult:
    """Outcome of verifying a chain: `ok`, and when not ok the `seq` of the first bad row and a code (`NOT_A_LIST` when the input is not a list of rows,
    `BAD_ROW` when a row is not a mapping). `checked` is the number of rows that were read and verified: an `ok` result with `checked` 0 is an empty chain,
    which has nothing to check, not a chain that was verified (VER15-14). It is information and does not take part in equality."""

    ok: bool
    bad_seq: Optional[int] = None
    code: Optional[str] = None
    checked: int = field(default=0, compare=False)

    @property
    def nothing_checked(self) -> bool:
        """True when no row was read, so an `ok` says nothing about any row."""
        return self.checked == 0


def row_hash(previous: str, body: Mapping[str, Any]) -> str:
    """Hash of one row: SHA-256 over the previous hash (text) and the canonical JSON of the row without `row_hash`."""
    payload = previous + canonical_json({k: v for k, v in body.items() if k != "row_hash"})
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def verify_chain(rows: Sequence[Mapping[str, Any]], anchor: Optional[Anchor] = None) -> ChainResult:
    """Check numbering, links and hashes from the first row; with an `anchor`, also that the chain still has that many rows with that head hash.

    An input that is not a list or tuple (a mapping, a string, None) is refused as `NOT_A_LIST` and a row that is not a mapping as `BAD_ROW`; an empty list
    verifies with `checked == 0` (a fresh chain has no row)."""
    if not isinstance(rows, (list, tuple)):
        return ChainResult(False, None, "NOT_A_LIST")
    previous = GENESIS_HASH
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, Mapping):
            return ChainResult(False, index, "BAD_ROW")
        if row.get("seq") != index:
            return ChainResult(False, index, "BAD_SEQ")
        if row.get("prev_hash") != previous:
            return ChainResult(False, index, "PREV_HASH_MISMATCH")
        if row.get("row_hash") != row_hash(previous, row):
            return ChainResult(False, index, "ROW_HASH_MISMATCH")
        previous = row["row_hash"]
    if anchor is not None:
        if len(rows) < anchor.count:
            return ChainResult(False, len(rows) + 1, "TRUNCATED")
        if anchor.count and rows[anchor.count - 1]["row_hash"] != anchor.head_hash:
            return ChainResult(False, anchor.count, "ANCHOR_MISMATCH")
    return ChainResult(True, checked=len(rows))


class LocalAuditChain:
    """An append-only chain of local audit rows kept in memory; the caller decides where it is stored."""

    def __init__(self) -> None:
        self._rows: List[Dict[str, Any]] = []

    @property
    def rows(self) -> Tuple[Dict[str, Any], ...]:
        """The rows so far, as plain dictionaries."""
        return tuple(dict(row) for row in self._rows)

    @property
    def head_hash(self) -> str:
        """Hash of the last row, or the genesis hash when the chain is empty."""
        return self._rows[-1]["row_hash"] if self._rows else GENESIS_HASH

    def anchor(self) -> Anchor:
        """Row count and head hash now."""
        return Anchor(len(self._rows), self.head_hash)

    def append(self, action: str, outcome: str, **detail: str) -> Dict[str, Any]:
        """Add one row. An unknown action, an unregistered detail key, a value that is not a short token or an unknown outcome raises ValueError."""
        if action not in LOCAL_ACTIONS:
            raise ValueError("unregistered local action")
        if outcome not in OUTCOMES:
            raise ValueError("unknown outcome")
        for key, value in detail.items():
            if key not in LOCAL_ACTIONS[action]:
                raise ValueError(f"detail key {key} is not registered for {action}")
            if not isinstance(value, str) or not TOKEN.match(value):
                raise ValueError(f"detail value for {key} is not a short token")
            if key in CLASS_WORD_KEYS and not _WORD.match(value):
                raise ValueError(f"detail value for {key} is a short lower-case word, never an address")
        body: Dict[str, Any] = {"action": action, "detail": dict(detail), "outcome": outcome, "prev_hash": self.head_hash, "seq": len(self._rows) + 1}
        body["row_hash"] = row_hash(body["prev_hash"], body)
        self._rows.append(body)
        return dict(body)

    def verify(self, anchor: Optional[Anchor] = None) -> ChainResult:
        """Verify this chain (optionally against an earlier anchor)."""
        return verify_chain(self._rows, anchor)
