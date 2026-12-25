"""17a investigator review: the platform records a person's decision and never makes one (S17 section 4.4, G03-045).

A record is live only if it came from a human session, names a person, carries the current wording hash, uses an allowed decision and a coded reason, and its
`evidence_sha256` equals the hash of the evidence view now; a changed pin, call or coverage state makes it stale. A later decision supersedes an earlier one and
history is kept. A withdrawn record leaves the variant `not_reviewed`. With `require_second_reviewer` one reviewer is not enough. Nothing here creates, edits,
defaults or infers a record, and nothing is preselected.
"""

from __future__ import annotations

from typing import Any, Mapping, Optional, Sequence

from .constants import ACMG_CLASSES, DECISIONS_DEFAULT, DECISIONS_EXTRA, FIXED, REASON_CODES
from .errors import Refusal, refusal
from .hashing import sha_obj, sha_text
from .inputs import parse_date
from .model import HgvsCheck, S04Variant, S17Input, SignOff

SIGNOFF_WORDING_SHA = frozenset({sha_text(FIXED["signoff_note"])})


def evidence_view(variant: S04Variant, s04_pins: Sequence[int], coverage_row: Optional[Mapping[str, Any]], checks: Sequence[HgvsCheck]) -> dict[str, Any]:
    """What a reviewer saw about one variant. Its hash is stored in the sign-off; if any part changes later the review is stale."""
    return {
        "call": variant.call.model_dump(mode="json"),
        "points": variant.points.model_dump(mode="json"),
        "evidence": [(x.code, x.status) for x in variant.evidence],
        "hgvs": variant.hgvs.model_dump(mode="json") if variant.hgvs else None,
        "pins": sorted(s04_pins),
        "coverage": dict(coverage_row) if coverage_row else None,
        "hgvs_check": sorted(c.status for c in checks if c.variant_id == variant.id),
    }


def evidence_hash(variant: S04Variant, s04_pins: Sequence[int], coverage_row: Optional[Mapping[str, Any]], checks: Sequence[HgvsCheck]) -> str:
    """The `sha256:` hash of one variant's evidence view."""
    return sha_obj(evidence_view(variant, s04_pins, coverage_row, checks))


def _problems(record: SignOff, inp: S17Input, variant_ids: set[str]) -> list[str]:
    """The reasons a record is not valid (empty when it is)."""
    allowed = set(DECISIONS_DEFAULT) | (set(DECISIONS_EXTRA) if inp.config.allow_causative else set())
    bad: list[str] = []
    if record.actor_type != "human_session":
        bad.append("not recorded in a human session")
    if record.reviewer.kind != "person" or not record.reviewer.account_id:
        bad.append("reviewer is not a named person")
    if record.wording_sha256 not in SIGNOFF_WORDING_SHA:
        bad.append("the reviewer did not see the current fixed wording")
    if record.decision not in allowed:
        bad.append("decision is outside the allowed vocabulary")
    if record.acmg_class not in ACMG_CLASSES:
        bad.append("unknown class value")
    if record.reason_code not in REASON_CODES:
        bad.append("reason is not a coded value")
    decided, assembled = parse_date(record.decided_at), parse_date(inp.assembled_at)
    if decided is None:
        bad.append("decision date is not a date")
    elif assembled is not None and decided > assembled:
        bad.append("decision is dated after assembly")
    if record.case_id != inp.case_id:
        bad.append("record belongs to another case")
    if record.subject.id not in variant_ids:
        bad.append("subject is not a variant in this run")
    return bad


def signoff_states(
    inp: S17Input, variants: Sequence[S04Variant], s04_pins: Sequence[int], coverage: Mapping[str, Mapping[str, Any]]
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], list[Refusal]]:
    """(state per variant id, sign-off log rows, refusals). A record that is not valid refuses the report (`SIGNOFF`): it is never silently dropped."""
    variant_map = {v.id: v for v in variants}
    superseded = {r.supersedes for r in inp.signoffs if r.supersedes}
    states: dict[str, dict[str, Any]] = {v.id: {"state": "not_reviewed"} for v in variants}
    log: list[dict[str, Any]] = []
    refusals: list[Refusal] = []
    candidates: dict[str, list[tuple[str, str, str, SignOff]]] = {}
    for i, record in enumerate(inp.signoffs):
        bad = _problems(record, inp, set(variant_map))
        if bad:
            refusals.append(refusal("SIGNOFF", f"the sign-off record {record.signoff_id} is not valid: {'; '.join(bad)}.", f"signoffs/{i}"))
            continue
        current = evidence_hash(variant_map[record.subject.id], s04_pins, coverage.get(variant_map[record.subject.id].gene), inp.hgvs_checks)
        if record.status == "withdrawn" or record.signoff_id in superseded:
            state = "superseded" if record.signoff_id in superseded else "withdrawn"
        elif current != record.evidence_sha256:
            state = "stale"
        else:
            state = "live"
        log.append(
            {
                "signoff_id": record.signoff_id,
                "subject": {"kind": record.subject.kind, "id": record.subject.id},
                "state": state,
                "decision": record.decision,
                "acmg_class": record.acmg_class,
                "reason_code": record.reason_code,
                "reviewer": {"display_name": record.reviewer.display_name, "account_id": record.reviewer.account_id},
                "decided_at": record.decided_at,
                "supersedes": record.supersedes,
            }
        )
        if state in ("live", "stale"):
            candidates.setdefault(record.subject.id, []).append((record.decided_at, record.signoff_id, state, record))
    log.sort(key=lambda row: row["signoff_id"])
    for vid, rows in candidates.items():
        rows.sort(key=lambda row: (row[0], row[1]))
        _, _, state, record = rows[-1]  # the latest decision that is neither withdrawn nor superseded
        states[vid] = {"state": state, "record": record}
        if state == "live" and inp.config.require_second_reviewer:
            same = {row[3].reviewer.account_id for row in rows if row[2] == "live" and row[3].decision == record.decision}
            if len(same) < 2:
                states[vid] = {"state": "needs_second_review", "record": record}
    return states, log, refusals
