"""SB4-15 leftover: the curation workspace on a real audit chain, the reviewer policy (SB4:D6), the lower-only rule (SB4:D7) and the hand-off to S04.

What the sibling package already does: one human decision per item, bound to a payload hash, in a hash-chained history, with a pluggable audit sink and a
`reviewed_by` edge list. What this module adds:

* `AuditChainSink`: the sink appends one row to the SL08 audit chain (`genoarch_review.AuditChain`, itself an integration shim for `gov.audit_append`).
  The 4g actions are mapped to SL08 audit actions by `SL08_ACTION_OF` (the mapping is this build's pick, UNVERIFIED: SL08 lists no `evidence.*` action).
* `ExtWorkspace`: a workspace that sets the actor, the time and the action on the sink before each decision and keeps the link between a history entry and
  its audit row, so a `reviewed_by` edge can carry both hashes.
* `resolve_policy`: SB4:D6 (default `single_default_two_person_selectable`: single unless the caller selects two_person; option `two_person_always`).
* SB4:D7: the default `lower_only` is the sibling's own rule (a reviewer may lower a draft's points, never raise them). Option
  `raise_within_ruleset_max` is NOT built here: it needs a change to the sibling's check, proposed in PATCH_NOTES.md.
* `s04_items`: the adapter between the 4g rows and the entered-item screen of `genoarch_evidence` (review finding VER12-013): it adds the date and the
  reviewer reference, passes the strength and never the points, and refuses an item whose citation reference has no accepted public form.
"""

from __future__ import annotations

from typing import Any, Mapping, Optional, Sequence

from genoarch_curation import DEFAULT_REASON_CODES, Decision, Workspace
from genoarch_curation.s04_shim import strength_label
from genoarch_evidence.models import CITATION
from genoarch_review import AuditChain

from .settings import DEFAULT_SETTINGS, ExtSettings
from .wording import RUO_NOTICE, abstention

D6 = "SB4:D6"
D7 = "SB4:D7"
# 4g action -> SL08 audit action. A pick of this build (UNVERIFIED): SL08 names `decision.record`, `review.endorse` and `review.withdraw`, and no `evidence.*`.
SL08_ACTION_OF: Mapping[str, str] = {
    "accept": "decision.record",
    "modify": "decision.record",
    "reject": "decision.record",
    "defer": "decision.record",
    "endorse": "review.endorse",
    "withdraw": "review.withdraw",
}


class ReviewRefused(ValueError):
    """A setting or a policy that this workspace refuses. `record` is the abstention (`code`, `message`, `resolves_with`); the message holds no input text."""

    def __init__(self, record: Mapping[str, Any]) -> None:
        super().__init__(record["code"])
        self.record = dict(record)


def resolve_policy(settings: ExtSettings = DEFAULT_SETTINGS, requested: Optional[str] = None) -> str:
    """The reviewer policy of a workspace under SB4:D6 and SB4:D7. Raises `ReviewRefused` for an option that is not built or a policy the setting forbids."""
    if settings.value(D7) != "lower_only":
        raise ReviewRefused(abstention("SETTING_NOT_BUILT", ["owner_decides_option"], decision_id=D7))
    if settings.value(D6) == "two_person_always":
        if requested not in (None, "two_person"):
            raise ReviewRefused(abstention("TWO_PERSON_REQUIRED", ["select_second_reviewer"]))
        return "two_person"
    return requested or "single"


class AuditChainSink:
    """A callable audit sink for the sibling workspace. It needs `set_context` before each call and appends one SL08 row; a refused row raises, and the
    workspace then stores nothing (`AUDIT_APPEND_FAILED`)."""

    def __init__(self, chain: AuditChain, case_id: str, version_id: Optional[str] = None) -> None:
        self.chain = chain
        self.case_id = case_id
        self.version_id = version_id
        self.last_row: Optional[dict[str, Any]] = None
        self._context: Optional[tuple[str, str, str]] = None

    def set_context(self, *, actor: str, at: str, action: str) -> None:
        self._context = (actor, at, action)
        self.last_row = None

    def __call__(self, event: Mapping[str, Any]) -> None:
        if self._context is None:
            raise RuntimeError("no decision context")
        actor, at, action = self._context
        detail = {key: event["detail"][key] for key in ("subject", "decision", "reason", "payload_sha256")}
        self.last_row = self.chain.append(SL08_ACTION_OF[action], actor=actor, case_id=self.case_id, at=at, version_id=self.version_id, detail=detail)


class ExtWorkspace(Workspace):
    """The sibling workspace on an SL08 audit chain, with the reviewer policy of the settings."""

    def __init__(
        self,
        *,
        chain: AuditChain,
        case_id: str,
        version_id: Optional[str] = None,
        settings: ExtSettings = DEFAULT_SETTINGS,
        policy: Optional[str] = None,
        reasons: Sequence[str] = DEFAULT_REASON_CODES,
    ) -> None:
        self.settings = settings
        self.chain = chain
        self.sink = AuditChainSink(chain, case_id, version_id)
        self.links: list[dict[str, Any]] = []
        super().__init__(policy=resolve_policy(settings, policy), reasons=reasons, audit_sink=self.sink)

    def decide(self, d: Decision, note: Optional[str] = None) -> dict[str, Any]:
        """The sibling's `decide` with the sink context set first. The link between the history entry and the audit row is kept."""
        self.sink.set_context(actor=d.actor, at=d.at, action=d.action)
        entry = super().decide(d, note)
        row = self.sink.last_row
        if row is not None:
            self.links.append({"entry_hash": entry["hash"], "audit_hash": row["hash"], "audit_seq": row["seq"]})
        return entry

    def reviewed_by_edges(self, as_of: str) -> list[dict[str, Any]]:
        """The sibling's edges (their shape is UNVERIFIED) plus the audit row hash and sequence of the same decision."""
        by_entry = {link["entry_hash"]: link for link in self.links}
        edges = []
        for edge in super().reviewed_by_edges(as_of):
            link = by_entry.get(edge["entry_hash"])
            edges.append(dict(edge, audit_hash=link["audit_hash"] if link else None, audit_seq=link["audit_seq"] if link else None))
        return edges


def _asserted_by(ws: Workspace, item_id: str, bound: str, as_of: str) -> Optional[str]:
    """The reference of the person whose accepting (or modifying) decision of that payload counts at `as_of`."""
    refs = [
        e["actor"]
        for e in ws.log.entries
        if e["item_id"] == item_id and e["action"] in ("accept", "modify") and e["bound_sha256"] == bound and e["at"][:10] <= as_of[:10]
    ]
    return refs[-1] if refs else None


def s04_items(ws: Workspace, as_of: str, citation_map: Mapping[str, str]) -> dict[str, Any]:
    """Items for the entered-item screen of `genoarch_evidence`, from the items counted by the workspace at `as_of` (review finding VER12-013).

    The sibling's rows lack the date and the reviewer reference and carry a citation reference that is a token, not a DOI or a PubMed identifier. This adapter
    takes the date from the counted payload and the reviewer reference from the accepting decision, and takes the public citation from `citation_map` (a person
    states it; nothing is guessed). It passes the strength and not the points, because the screen refuses points that do not equal one strength level, and it
    lists, instead of passing on, every item whose points match no level or whose citation has no accepted form."""
    items: list[dict[str, Any]] = []
    refused: list[dict[str, Any]] = []
    for row in ws.replay(as_of)["counted_detail"]:
        item_id = row["item_id"]
        revision = next(r for r in ws.revisions[item_id] if r.payload_sha256 == row["bound_sha256"])
        strength = strength_label(row["points"])
        citation = citation_map.get(revision.payload["citation_ref"])
        if strength is None:
            refused.append(dict(abstention("POINTS_NOT_A_STRENGTH", ["pick_strength"], item_id=item_id), item_id=item_id))
        elif not isinstance(citation, str) or not CITATION.match(citation):
            refused.append(dict(abstention("CITATION_NOT_ACCEPTED", ["add_public_citation"], item_id=item_id), item_id=item_id))
        else:
            items.append(
                {
                    "variant": revision.payload["variant"],
                    "code": revision.payload["code"],
                    "strength": strength,
                    "citation": citation,
                    "as_of": revision.payload["evidence_date"],
                    "origin": "curated_draft",
                    "asserted_by_ref": _asserted_by(ws, item_id, row["bound_sha256"], as_of),
                    "item_id": item_id,
                }
            )
    return {"items": items, "refused": refused}


def review_output(ws: ExtWorkspace, as_of: str, citation_map: Mapping[str, str]) -> dict[str, Any]:
    """The sibling's 4g output (its risk-ledger entry stays) with this package's notice, the SB4:D6 and SB4:D7 stamps, the audit chain head and the hand-off
    items for S04."""
    out = dict(ws.output(as_of))
    out["notice"] = RUO_NOTICE
    out["decisions"] = ws.settings.stamps(D6, D7)
    out["audit"] = {"rows": len(ws.chain), "head_hash": ws.chain.head_hash, "links": len(ws.links)}
    out["s04_hand_off"] = s04_items(ws, as_of, citation_map)
    return out
