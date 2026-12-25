"""The composed status (S17 section 4.2, rule `monotone_downgrade_v1`, G01-063 and G01-064).

S05's gate sets the ceiling: `answered`; `candidate` if the gate withheld for `below_threshold` or `calibration_void` with a carry-forward list; otherwise
`abstained`. For an answered gate, S06 `implausible` for the top gene, or S07 `contradicted` or `discordant` for the top candidate, lowers the status
to `candidate`; nothing raises it. S17 never re-evaluates S05's gate with S07's posterior. The status carries no number and claims no guarantee.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .constants import DOWNGRADE_S06, DOWNGRADE_S07, RULE_ID
from .inputs import Views
from .model import S05Hypothesis
from .templates import TemplateSet

STATUS_RANK = {"abstained": 0, "candidate": 1, "answered": 2}


@dataclass(frozen=True)
class Composition:
    """The result of the rule: a status and why."""

    status: str
    answer_withheld: bool
    reason: Optional[str]
    downgraded_by: Optional[tuple[str, str]]
    carry_forward: tuple[int, ...]
    supports: tuple[tuple[str, str], ...]
    caveats: tuple[tuple[str, str], ...]


def s06_view(views: Views, gene: str) -> str:
    """S06's verdict for a gene, or `skipped` when S06 did not succeed or says nothing about the gene."""
    if views.by["S06"].status != "SUCCEEDED":
        return "skipped"
    for item in views.s06.verdicts:
        if item.gene == gene:
            return item.verdict
    return "skipped"


def s07_view(views: Views, rank: int) -> Optional[str]:
    """S07's label for the candidate linked to an S05 rank, or None when S07 did not run or has no such candidate."""
    if views.by["S07"].status not in ("SUCCEEDED", "ABSTAINED"):
        return None
    for cand in views.s07.candidates:
        if cand.rank == rank:
            return cand.label
    return None


def top_hypothesis(views: Views) -> Optional[S05Hypothesis]:
    """The S05 hypothesis with the lowest rank, or None."""
    return min(views.s05.hypotheses, key=lambda h: h.rank) if views.s05.hypotheses else None


def compose_verdict(views: Views) -> Composition:
    """Monotone downgrade. S06 and S07 can lower the status that S05's gate allows; nothing raises it. No number is produced."""
    gate = views.s05.gate
    if gate is None:
        return Composition("abstained", True, "upstream_not_run", None, (), (), ())
    carry = tuple(views.s05.carry_forward)
    why = gate.withheld_because
    if gate.answered:
        status = "answered"
    elif carry and why in ("below_threshold", "calibration_void"):
        status = "candidate"
    else:
        status = "abstained"
    down: Optional[tuple[str, str]] = None
    supports: list[tuple[str, str]] = []
    caveats: list[tuple[str, str]] = []
    top = top_hypothesis(views)
    if gate.answered and top is not None:
        v6, l7 = s06_view(views, top.gene_symbol), s07_view(views, top.rank)
        if v6 in DOWNGRADE_S06:
            down = ("S06", v6)
        elif l7 in DOWNGRADE_S07:
            down = ("S07", l7 or "")
        if down:
            status = "candidate"
        for stage, label, good, soft in (
            ("S06", v6, {"plausible"}, {"unassessable", "skipped"}),
            ("S07", l7, {"corroborated"}, {"uninformative", "weakly_against", None}),
        ):
            if label in good:
                supports.append((stage, label or ""))
            elif label in soft:
                caveats.append((stage, label if label else "not_available"))
            elif down is None or down[0] != stage:
                caveats.append((stage, label or "not_available"))
    return Composition(status, status != "answered", why, down, carry, tuple(supports), tuple(caveats))


def _num(value: float) -> str:
    return f"{value:g}"


def verdict_message(views: Views, comp: Composition, templates: TemplateSet) -> str:
    """The exact message of S17 section 5, filled by rule from the S05 record."""
    gate = views.s05.gate
    next_evidence = "; ".join(str(x["detail"]) for x in views.s05.next_evidence if isinstance(x.get("detail"), str)) or "none listed"
    if gate is None:
        return templates.render("verdict.upstream_not_run", next_evidence=next_evidence)
    top = top_hypothesis(views)
    slots = {
        "gene": top.gene_symbol if top else "none",
        "disease": top.disease_id if top else "none",
        "p1": _num(gate.confidence),
        "tau": _num(gate.threshold),
        "alpha": _num(gate.target_risk),
    }
    if comp.downgraded_by:
        return templates.render("verdict.downgrade", gene=slots["gene"], disease=slots["disease"], stage=comp.downgraded_by[0], label=comp.downgraded_by[1])
    if comp.status == "answered":
        return templates.render("verdict.answered", **slots)
    if comp.reason == "nota_leads":
        return templates.render("verdict.nota", next_evidence=next_evidence)
    return templates.render("verdict.withheld", next_evidence=next_evidence, **slots)


__all__ = ["RULE_ID", "STATUS_RANK", "Composition", "compose_verdict", "s06_view", "s07_view", "top_hypothesis", "verdict_message"]
