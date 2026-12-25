"""The question-mode allow-list and the gate records that open step 11 to outside users (SX1 section 4 F1b, task SX1-04).

Steps 4c, 6, 9, 14 and 15 are offered to everyone; step 11 to outside users only while V04's gate records SG-1 to SG-5 all read PASS (OD-023, OD-136); steps 12,
13 and user sequences are never listed. A gate record that is missing, FAIL or NOT_RUN counts as not passed. Owner decision SX1-D2 (default a): owners may use
step 11 earlier. The allow-list is versioned; its version and digest ride on the question's run record.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Tuple

from genoarch_schema import canonical_json, sha256_hex

GATE_IDS = ("SG-1", "SG-2", "SG-3", "SG-4", "SG-5")
GATE_STATUSES = ("PASS", "FAIL", "NOT_RUN")
ENTRY_KINDS = ("sub_block", "envelope", "assembler")
NEVER_LISTED = ("10-user-sequence", "12", "13")
_ENTRY_KEYS = {"kind", "parent", "envelope", "outside_requires", "needs_purpose", "question_capable"}
_TOP_KEYS = {"example_marker", "note", "version", "stages", "never_listed", "gate_records_example_now", "gate_records_example_later"}


class AllowListError(ValueError):
    """The allow-list file does not have the shape of SX1 section 4 (a closed object)."""


class AllowEntry:
    """One offered step: its kind, the envelope or parent it belongs to, the gate records outside users need and the purpose flag it needs."""

    __slots__ = ("key", "kind", "envelope", "parent", "outside_requires", "needs_purpose", "question_capable")

    def __init__(self, key: str, raw: Mapping[str, Any]) -> None:
        if not isinstance(raw, Mapping) or set(raw) - _ENTRY_KEYS or raw.get("kind") not in ENTRY_KINDS:
            raise AllowListError("allow-list entry %r is not a closed object of a known kind" % key)
        requires = raw.get("outside_requires", [])
        if not isinstance(requires, list) or any(r not in GATE_IDS for r in requires):
            raise AllowListError("allow-list entry %r names a gate record that is not SG-1 to SG-5" % key)
        capable = raw.get("question_capable", True)
        if not isinstance(capable, bool):
            raise AllowListError("allow-list entry %r: question_capable must be true or false" % key)
        self.key = key
        self.kind = raw["kind"]
        self.envelope = raw.get("envelope")
        self.parent = raw.get("parent")
        self.outside_requires: Tuple[str, ...] = tuple(requires)
        self.needs_purpose: Optional[str] = raw.get("needs_purpose")
        # SX1 section 4: "Steps declare question_capable". The example file omits the key, so absent means true here (UNVERIFIED pick).
        self.question_capable: bool = capable

    def as_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"kind": self.kind}
        for name in ("envelope", "parent", "needs_purpose"):
            if getattr(self, name) is not None:
                out[name] = getattr(self, name)
        if self.outside_requires:
            out["outside_requires"] = list(self.outside_requires)
        if not self.question_capable:
            out["question_capable"] = False
        return out


class AllowList:
    """A versioned, closed allow-list. `digest` is the SHA-256 of its canonical form, so a changed list is a changed pin."""

    def __init__(self, version: str, stages: Mapping[str, AllowEntry], never_listed: Tuple[str, ...]) -> None:
        self.version = version
        self.stages: Dict[str, AllowEntry] = dict(stages)
        self.never_listed = tuple(never_listed)

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "AllowList":
        """Build from the JSON shape of `question_allowlist.synthetic.json`; any unknown top-level key is refused."""
        if not isinstance(raw, Mapping) or set(raw) - _TOP_KEYS or not isinstance(raw.get("version"), str) or not isinstance(raw.get("stages"), Mapping):
            raise AllowListError("the allow-list is not a closed object with a version and stages")
        never = raw.get("never_listed", list(NEVER_LISTED))
        if not isinstance(never, list) or not all(isinstance(n, str) for n in never):
            raise AllowListError("never_listed must be a list of strings")
        return cls(raw["version"], {str(k): AllowEntry(str(k), v) for k, v in raw["stages"].items()}, tuple(never))

    def as_dict(self) -> Dict[str, Any]:
        return {"version": self.version, "stages": {k: e.as_dict() for k, e in sorted(self.stages.items())}, "never_listed": sorted(self.never_listed)}

    @property
    def digest(self) -> str:
        return sha256_hex(canonical_json(self.as_dict()))

    def entry_for_envelope(self, envelope: str) -> Optional[AllowEntry]:
        """The entry whose `envelope` is the given stage name (for example S06), or None."""
        for entry in self.stages.values():
            if entry.envelope == envelope:
                return entry
        return None


def gates_pass(entry: AllowEntry, gates: Mapping[str, str]) -> bool:
    """True when every gate record the entry names reads exactly PASS. A record that is absent, FAIL or NOT_RUN is not a pass."""
    return all(gates.get(g) == "PASS" for g in entry.outside_requires)


def allowlist_ci(allow: AllowList) -> List[str]:
    """The CI rule for the shipped list (F1B-2): steps 12, 13 and user sequences are never listed; step 11 carries all five gate records for outside users.

    Returns problem tokens; an empty list means the list may ship.
    """
    problems: List[str] = []
    for stage in allow.never_listed:
        if stage in allow.stages:
            problems.append("listed:" + stage)
    for stage in NEVER_LISTED:
        if stage not in allow.never_listed:
            problems.append("never_listed_missing:" + stage)
    eleven = allow.stages.get("11")
    if eleven is not None:
        if not eleven.outside_requires:
            problems.append("S11 has no outside gate")
        elif set(eleven.outside_requires) != set(GATE_IDS):
            problems.append("S11 gate records are not SG-1 to SG-5")
        if eleven.needs_purpose != "drug_development_research":
            problems.append("S11 does not need the drug_development_research flag")
    return problems
