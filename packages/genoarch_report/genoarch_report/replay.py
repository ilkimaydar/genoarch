"""Replay of the composed status over a set of cases (S17 task 14; section 8 metrics 6 and 7, the checks inside `verify_report`, and the counts behind metric 9).

`replay(cases)` assembles every case twice and reports, per case and in total: whether it built, whether the two assemblies give one content hash (metric 6),
whether the composed status never exceeds the status that S05's gate alone allows (metric 7; the ceiling is written here from the raw input, never taken from
the composer) and whether the stored report verifies against its input. A case may name the gene that a later reading found (`solved`); the totals then count
the answered reports whose top hypothesis is that gene and those whose is not. These are counts, not an error rate: S17 section 8 asks for an interval without
a threshold for metric 9, and which interval is the owner's choice (UNVERIFIED), so none is computed. The harness holds no solved cases: it runs on whatever
cases the caller passes, and a result says nothing about real reports unless the cases are real. No clock, network or random value.
"""

from __future__ import annotations

import copy
from dataclasses import asdict, dataclass
from typing import Any, Callable, Mapping, Optional

from .assemble import assemble_or_refuse
from .errors import Refusal
from .model import Report
from .verify import verify_report

STATUS_ORDER = ("abstained", "candidate", "answered")  # lowest first (S17 section 4.2)
Assembler = Callable[[Any], "tuple[Optional[Report], list[Refusal]]"]


@dataclass(frozen=True)
class CaseOutcome:
    """What one replayed case showed. A refused case has only its codes."""

    case_id: str
    built: bool
    refusal_codes: tuple[str, ...]
    status: Optional[str]
    ceiling: Optional[str]
    deterministic: Optional[bool]
    monotone: Optional[bool]
    verified: Optional[bool]
    solved_match: Optional[bool]


def _s05(raw: Mapping[str, Any]) -> Mapping[str, Any]:
    found = next((e for e in raw.get("envelopes", []) if isinstance(e, Mapping) and e.get("stage") == "S05"), {})
    payload = found.get("payload") if isinstance(found, Mapping) else None
    return payload if isinstance(payload, Mapping) else {}


def ceiling_of(raw: Mapping[str, Any]) -> str:
    """The status S05's gate alone allows (S17 section 4.2), read from the raw input without the composer."""
    payload = _s05(raw)
    gate = payload.get("gate")
    if not isinstance(gate, Mapping):
        return "abstained"
    if gate.get("answered") is True:
        return "answered"
    return "candidate" if gate.get("withheld_because") in ("below_threshold", "calibration_void") and payload.get("carry_forward") else "abstained"


def top_gene_of(raw: Mapping[str, Any]) -> Optional[str]:
    """The gene of the lowest-ranked S05 hypothesis in the raw input, or None."""
    ranked = [h for h in _s05(raw).get("hypotheses", []) if isinstance(h, Mapping) and isinstance(h.get("rank"), int)]
    return min(ranked, key=lambda h: h["rank"]).get("gene_symbol") if ranked else None


def replay_case(case_id: str, raw: Mapping[str, Any], solved_gene: Optional[str] = None, *, assemble: Assembler = assemble_or_refuse) -> CaseOutcome:
    """Assemble one case twice and check it. `assemble` can be replaced to show that a check can fail."""
    first, refusals = assemble(copy.deepcopy(raw))
    if first is None:
        return CaseOutcome(case_id, False, tuple(sorted({r.code for r in refusals})), None, None, None, None, None, None)
    second, _ = assemble(copy.deepcopy(raw))
    status, ceiling = first.verdict.status, ceiling_of(raw)
    match = (top_gene_of(raw) == solved_gene) if status == "answered" and solved_gene is not None else None
    return CaseOutcome(
        case_id,
        True,
        (),
        status,
        ceiling,
        second is not None and second.header.content_sha256 == first.header.content_sha256,
        STATUS_ORDER.index(status) <= STATUS_ORDER.index(ceiling),
        verify_report(first.model_dump(mode="json"), raw) == [],
        match,
    )


def replay(cases: Mapping[str, Mapping[str, Any]], solved: Optional[Mapping[str, str]] = None, *, assemble: Assembler = assemble_or_refuse) -> dict[str, Any]:
    """Replay every case (in case-id order) and return the counts and the per-case outcomes as plain data."""
    outcomes = [replay_case(case_id, cases[case_id], (solved or {}).get(case_id), assemble=assemble) for case_id in sorted(cases)]
    built = [o for o in outcomes if o.built]
    answered = [o for o in built if o.status == "answered"]
    return {
        "n_cases": len(outcomes),
        "built": len(built),
        "refused": len(outcomes) - len(built),
        "deterministic": sum(1 for o in built if o.deterministic),
        "monotone": sum(1 for o in built if o.monotone),
        "verified": sum(1 for o in built if o.verified),
        "status_counts": {status: sum(1 for o in built if o.status == status) for status in STATUS_ORDER},
        "answered": {
            "n": len(answered),
            "top_gene_is_solved_gene": sum(1 for o in answered if o.solved_match is True),
            "top_gene_differs": sum(1 for o in answered if o.solved_match is False),
            "no_solved_gene": sum(1 for o in answered if o.solved_match is None),
        },
        "cases": [{**asdict(o), "refusal_codes": list(o.refusal_codes)} for o in outcomes],
        "note": "Counts over the cases given, not an error rate: no interval and no threshold. Research use only.",
    }
