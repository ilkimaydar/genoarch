"""The audit trail of the casebook: one provenance event per lookup, render, ledger append and refusal, and the checks that replay it.

The trail is written through any `genoarch_dag.EventSink`, for example `genoarch_prov.ProvenanceLog.append`, so it inherits the hash chain
of `genoarch_prov` (spec section 4.8 asks for a chain like SF2's audit log, and SX3-02 for audit actions for render, append and lookup).
Events hold registered tokens, counts and hashes only: no text, no gene, no case reference, no feature (spec section 5: "rule id, stage, ids; no
text"). The event kinds are the closed list of `genoarch_prov` (UNVERIFIED mapping, no spec names the kind of a lookup or a refusal event):
lookup and ledger append are `stage_succeeded` or `stage_abstained`, render is `report_emitted` or `stage_abstained`, a refusal is `stage_denied`.
"""

from __future__ import annotations

from typing import Any, Callable, Mapping, Optional, Sequence

from genoarch_dag import EventSink
from genoarch_prov import verify_events

from ._version import __version__
from .common import HASH_PREFIX, is_token

AUDIT_ACTIONS = ("lookup", "render", "append", "refusal")  # spec SX3-02 names render, append and lookup; the examples add refusal
STAGE_LOOKUP = "case_lookup"
STAGE_RENDER = "limits_view"
STAGE_LEDGER = "hypothesis_ledger"


def _bare(digest: Optional[str]) -> Optional[str]:
    """`sha256:<hex>` to the bare hex that provenance events carry."""
    if digest is None:
        return None
    return digest[len(HASH_PREFIX) :] if digest.startswith(HASH_PREFIX) else digest


class AuditTrail:
    """Writes the audit events of one run. The clock is injected (a function returning `YYYY-MM-DDTHH:MM:SSZ`); nothing reads the system time."""

    def __init__(self, sink: EventSink, *, run_id: str, clock: Callable[[], str], review_after_refusals: Optional[int] = None) -> None:
        if review_after_refusals is not None and (isinstance(review_after_refusals, bool) or review_after_refusals < 1):
            raise ValueError("review_after_refusals is None or a positive integer")
        self._sink, self._run_id, self._clock = sink, run_id, clock
        self._review_after = review_after_refusals
        self._refusals = 0

    @property
    def refusals(self) -> int:
        """Number of refusal events written by this trail."""
        return self._refusals

    @property
    def review_required(self) -> bool:
        """True once the refusals reach the configured threshold (spec section 5: review after repeated refusals, V04 SG-3).

        The threshold is a parameter because the number in V04 SG-3 was not read (UNVERIFIED); with no threshold this is always False.
        """
        return self._review_after is not None and self._refusals >= self._review_after

    def _emit(self, kind: str, stage: str, detail: Mapping[str, Any], *, output_hash: Optional[str] = None, params_hash: Optional[str] = None) -> Any:
        return self._sink(
            kind,
            run_id=self._run_id,
            at=self._clock(),
            stage=stage,
            activity=f"stage:{stage}@{__version__}",
            params_hash=_bare(params_hash),
            output_hash=_bare(output_hash),
            detail=dict(detail),
        )

    def lookup(self, output: Mapping[str, Any], *, params_hash: Optional[str] = None) -> Any:
        """Record one 5c lookup: its status, the reason when it abstained, the number of rows and the output hash (no row content)."""
        abstention = output.get("abstention")
        detail: dict[str, Any] = {
            "action": "lookup",
            "status": output["status"],
            "rows": len(output.get("rows", [])),
            "pins": [pin["release_id"] for pin in output.get("pins", [])],
        }
        if abstention:
            detail["reason"] = abstention["reason"]
        kind = "stage_abstained" if abstention else "stage_succeeded"
        return self._emit(kind, STAGE_LOOKUP, detail, output_hash=output["output_hash"], params_hash=params_hash)

    def render(self, output: Mapping[str, Any], *, params_hash: Optional[str] = None) -> Any:
        """Record one 17f render: status, reason, the hash of the page text and the draft and blocked flags (no page text)."""
        view = output.get("view") or {}
        abstention = output.get("abstention")
        detail: dict[str, Any] = {
            "action": "render",
            "status": output["status"],
            "text_sha256": view.get("text_sha256"),
            "release_blocked": bool(view.get("release_blocked", False)),
        }
        if abstention:
            detail["reason"] = abstention["reason"]
        kind = "stage_abstained" if abstention else "report_emitted"
        return self._emit(kind, STAGE_RENDER, detail, output_hash=output["output_hash"], params_hash=params_hash)

    def append(self, entry: Mapping[str, Any]) -> Any:
        """Record one ledger append by its position, kind, id and chain hash (no key, no date, no case reference)."""
        detail = {"action": "append", "entry_kind": entry["kind"], "entry_id": entry["entry_id"], "seq": entry["seq"], "entry_hash": entry["entry_hash"]}
        return self._emit("stage_succeeded", STAGE_LEDGER, detail)

    def refusal(self, event: Mapping[str, Any], *, stage: Optional[str] = None) -> Any:
        """Record one refusal event `{action, stage, rule_id, ids}` of registered tokens; the tokens are checked and nothing else is kept."""
        tokens = [str(event["stage"]), str(event["rule_id"])] + [str(item) for item in event["ids"]]
        if event.get("action") != "refusal" or not all(is_token(token) for token in tokens):
            raise ValueError("a refusal event holds the action refusal and registered tokens only")
        self._refusals += 1
        detail = {"action": "refusal", "stage": event["stage"], "rule_id": event["rule_id"], "ids": list(event["ids"])}
        return self._emit("stage_denied", stage or _stage_for(str(event["stage"])), detail)


def _stage_for(spec_stage: str) -> str:
    """The provenance stage name of a refusal: the limits view for S17 events, the case lookup for S05, the ledger for S08."""
    return {"S17": STAGE_RENDER, "S05": STAGE_LOOKUP, "S08": STAGE_LEDGER}.get(spec_stage, STAGE_LEDGER)


def trail_issues(events: Sequence[Mapping[str, Any]], *, ledger_entries: Optional[Sequence[Mapping[str, Any]]] = None) -> list[str]:
    """Check a recorded trail: the provenance chain verifies, every action is registered, and (with the ledger) the append events equal the entries.

    Returns plain strings (empty when everything holds). With `ledger_entries` the append events must list exactly the entries, in order, with
    the same sequence number and chain hash: an entry with no event, an event with no entry and a changed entry all show up.
    """
    issues: list[str] = []
    report = verify_events(list(events))
    if not report.ok:
        issues.append("the provenance chain does not verify")
        return issues
    appended = []
    for event in events:
        action = (event.get("detail") or {}).get("action")
        if action not in AUDIT_ACTIONS:
            issues.append(f"event {event['seq']} has an unregistered action")
        elif action == "append":
            appended.append(event["detail"])
    if ledger_entries is not None:
        if len(appended) != len(ledger_entries):
            issues.append(f"{len(appended)} append events for {len(ledger_entries)} ledger entries")
        for number, (detail, entry) in enumerate(zip(appended, ledger_entries), 1):
            if (detail["seq"], detail["entry_hash"], detail["entry_id"]) != (entry["seq"], entry["entry_hash"], entry["entry_id"]):
                issues.append(f"append event {number} does not match ledger entry {entry['seq']}")
    return issues


def event_matches_output(event: Mapping[str, Any], output: Mapping[str, Any]) -> bool:
    """True when a lookup or render event carries the output hash of `output` (the replay check: recompute the output, compare the hash)."""
    return event.get("output_hash") == _bare(output.get("output_hash"))
