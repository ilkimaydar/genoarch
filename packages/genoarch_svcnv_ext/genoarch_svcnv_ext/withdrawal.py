"""Consent-withdrawal tombstone and retention class (SX3-21; OWNER decision SX3-D6, built under its default (a), DEFAULT_ASSUMED).

Spec: SX3 §4.8 ("a consent withdrawal (F1c) tombstones the entry: keys and hashes go, a purge receipt stays") and the conflicts table (SF2 retention
keeps case content 30 days; SB7
moves 8f rows to C4 with `case_ref` deleted at purge, "with a purge receipt so the chain still verifies"). SX3-D6: (a) tombstone keeping month and
outcome class, (b) delete all,
(c) keep; default (a), "counsel to confirm".

`genoarch_casebook.Ledger` is append-only and keeps every superseded entry. So a withdrawal here is two separate things: `apply_withdrawal` appends
the tombstones through the ledger (the
chain still verifies) and `retained_view` builds what a purge job would keep per D6: no key, hash, source, result or `case_ref`. Erasing the
superseded entries from storage is NOT done
here: that is the owner's and counsel's step, and a stored copy of the chain keeps the old entries until it happens. The retention periods other than
30 days are UNVERIFIED.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Optional

from genoarch_casebook import Ledger
from genoarch_schema import sha256_hex

from .decisions import DEFAULT_SETTINGS, DecisionSettings

RETENTION_CLASSES: dict[str, dict[str, Any]] = {
    "C2": {"keeps": "case content", "days": 30, "source": "SF2 retention, as the SX3 conflicts table quotes it"},
    "C4": {
        "keeps": "ledger rows with the case reference deleted at purge",
        "days": None,
        "source": "SB7 D5, as the SX3 conflicts table quotes it; the period is UNVERIFIED",
    },
}
ENTRY_RETENTION = "C4"  # PICK (UNVERIFIED): every ledger row kind is held under the SB7 class once its case is withdrawn
ACTIONS = ("tombstone", "strip_keys", "keep_class_only", "drop", "keep")
WITHDRAWAL_CODES = ("CASE_REF_INVALID", "ENTRIES_INVALID", "ENTRY_INVALID")  # closed list of refusals (VER23-022)
_ENTRY_KEYS = {  # the keys `withdrawal_plan` reads, by entry kind (the three kinds of the ledger)
    "hypothesis": ("entry_id", "case_ref", "state"),
    "outcome": ("entry_id", "hypothesis_hash"),
    "candidate": ("entry_id", "hypothesis_hash"),
}


class WithdrawalError(ValueError):
    """A withdrawal input is not usable. `code` is one of `WITHDRAWAL_CODES`; the message names a rule, a position or a key, never a value."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _check_case_ref(case_ref: Any) -> None:
    """A withdrawal needs a case reference: a text that is not empty."""
    if not isinstance(case_ref, str) or not case_ref.strip():
        raise WithdrawalError("CASE_REF_INVALID", "the case reference is a text that is not empty")


def _check_entries(entries: Any) -> None:
    """The entries are a list of objects, each with a known kind and the keys that kind needs (the ledger's own entries always are)."""
    if isinstance(entries, (str, bytes)) or not isinstance(entries, Sequence):
        raise WithdrawalError("ENTRIES_INVALID", "the entries are a list of ledger entries")
    for position, entry in enumerate(entries):
        kind = entry.get("kind") if isinstance(entry, Mapping) else None
        if not isinstance(kind, str) or kind not in _ENTRY_KEYS:
            raise WithdrawalError("ENTRY_INVALID", f"entry {position} is not an object with a kind of hypothesis, outcome or candidate")
        for key in _ENTRY_KEYS[kind]:
            if key not in entry:
                raise WithdrawalError("ENTRY_INVALID", f"entry {position} lacks the key {key}")


def _case_hashes(entries: Sequence[Mapping[str, Any]], case_ref: str) -> set[str]:
    """Hypothesis hashes of every active entry of this case, superseded ones included (a tombstone has no hash left, so it adds none)."""
    return {e["hypothesis_hash"] for e in entries if e["kind"] == "hypothesis" and e["case_ref"] == case_ref and e.get("hypothesis_hash")}


def withdrawal_plan(entries: Sequence[Mapping[str, Any]], case_ref: str, settings: DecisionSettings = DEFAULT_SETTINGS) -> dict[str, Any]:
    """What a withdrawal does to each entry of the case under `settings.withdrawal`. Reads the entries; changes nothing.

    Raises `WithdrawalError` (a code of `WITHDRAWAL_CODES`) for an empty case reference or an entry that lacks a kind or a key it needs.
    """
    _check_case_ref(case_ref)
    _check_entries(entries)
    hashes = _case_hashes(entries, case_ref)
    superseded = {e["supersedes"] for e in entries if e.get("supersedes")}
    mode = settings.withdrawal
    actions = []
    for entry in entries:
        if entry["kind"] == "hypothesis" and entry["case_ref"] == case_ref:
            kind_action = "tombstone" if entry["state"] == "active" and entry["entry_id"] not in superseded else "strip_keys"
        elif entry["kind"] == "outcome" and entry["hypothesis_hash"] in hashes:
            kind_action = "keep_class_only"
        elif entry["kind"] == "candidate" and entry["hypothesis_hash"] in hashes:
            kind_action = "drop"
        else:
            continue
        action = {"tombstone_keep_month_and_outcome_class": kind_action, "delete_all": "drop" if kind_action != "tombstone" else "tombstone", "keep": "keep"}[
            mode
        ]
        actions.append({"entry_id": entry["entry_id"], "kind": entry["kind"], "action": action})
    counts: dict[str, int] = {}
    for item in actions:
        counts[item["action"]] = counts.get(item["action"], 0) + 1
    return {
        "case_ref": case_ref,
        "mode": mode,
        "retention_class": ENTRY_RETENTION,
        "retention": RETENTION_CLASSES[ENTRY_RETENTION],
        "actions": actions,
        "counts": dict(sorted(counts.items())),
        "default_assumed": settings.stamp("SX3-D6"),
    }


def apply_withdrawal(
    ledger: Ledger, case_ref: str, *, receipt_prefix: str, recorded_at: str, entry_prefix: str = "tomb", settings: DecisionSettings = DEFAULT_SETTINGS
) -> list[dict[str, Any]]:
    """Append a tombstone for every active hypothesis of the case. Under `keep` nothing is appended. The chain still verifies afterwards.

    Receipt ids are `pr_<receipt_prefix>_<n>` and entry ids `<entry_prefix>_<n>`, numbered in order of the hypotheses' sequence numbers.
    """
    _check_case_ref(case_ref)
    if settings.withdrawal == "keep":
        return []
    active = [e for e in ledger.effective() if e["kind"] == "hypothesis" and e["state"] == "active" and e["case_ref"] == case_ref]
    out = []
    for number, entry in enumerate(sorted(active, key=lambda e: e["seq"]), 1):
        out.append(
            ledger.tombstone(
                hypothesis_hash=entry["hypothesis_hash"],
                entry_id=f"{entry_prefix}_{number}",
                purge_receipt_id=f"pr_{receipt_prefix}_{number}",
                recorded_at=recorded_at,
            )
        )
    return out


def retained_view(
    entries: Sequence[Mapping[str, Any]], case_ref: str, settings: DecisionSettings = DEFAULT_SETTINGS, *, plan: Optional[dict[str, Any]] = None
) -> dict[str, Any]:
    """What a purge job keeps of the case's entries under D6: a list of stubs and a digest. Entries of other cases are returned unchanged and are not
    listed here."""
    _check_case_ref(case_ref)
    _check_entries(entries)
    plan = plan or withdrawal_plan(entries, case_ref, settings)
    action_of = {item["entry_id"]: item["action"] for item in plan["actions"]}
    kept: list[dict[str, Any]] = []
    receipts = []
    for entry in entries:
        action = action_of.get(entry["entry_id"])
        if action is None:
            continue
        if entry["kind"] == "hypothesis" and entry["state"] == "tombstoned":
            receipts.append(dict(entry["receipt"]))
        if action == "keep":
            kept.append(dict(entry))
        elif action in ("tombstone", "strip_keys") and entry["kind"] == "hypothesis":
            month = entry.get("recorded_month") or entry["recorded_at"][:7]
            kept.append(
                {
                    "entry_id": entry["entry_id"],
                    "kind": "hypothesis",
                    "state": "tombstoned",
                    "case_ref": None,
                    "recorded_month": month,
                    "retention_class": ENTRY_RETENTION,
                }
            )
        elif action == "keep_class_only":
            kept.append(
                {
                    "entry_id": entry["entry_id"],
                    "kind": "outcome",
                    "outcome_kind": entry["outcome_kind"],
                    "event_month": entry["event_date"][:7],
                    "retention_class": ENTRY_RETENTION,
                }
            )
    if settings.withdrawal == "delete_all":
        kept = []
    view = {
        "case_ref": None if settings.withdrawal != "keep" else case_ref,
        "stubs": kept,
        "purge_receipts": sorted(receipts, key=lambda r: r["purge_receipt_id"]),
        "mode": settings.withdrawal,
    }
    view["view_digest"] = sha256_hex(view)
    view["default_assumed"] = settings.stamp("SX3-D6")
    return view
