"""What S04, S05, 9d and S08 read from the 4c resolver (backlog SB3-10, owner decision SB3-D4).

Under the recorded default (DEFAULT_ASSUMED, SB3-D4) Step 4 only flags: the flag is shown beside a variant and never changes points; 9d holds on CONFLICT and
LIMITED_OR_BELOW and gives a notice on UNKNOWN; 4c owns the resolver and 9d owns the gate. Each function here is a read-only view of an `S4cOutput` from
`genoarch_mito_validity`. `crosscheck_9d` feeds the same output to the shipped 9d gate (`genoarch_target`) so a disagreement between the hint and the gate is
a test failure, not a surprise at integration time. Review findings VER12-014 (a headline on a CONFLICT pair) and VER12-018 (an as-of date after the newest
archive) are open; the views below read the state before the headline.
"""

from __future__ import annotations

from typing import Any, Dict, Literal, Optional, Tuple

from genoarch_mito_validity import S4cOutput, dump
from genoarch_mito_validity.validity import GeneOut  # not in the base package's __all__; the type of one gene in S4cOutput.genes
from pydantic import field_validator

from ._base import Strict
from .assumed import DEFAULT_SETTINGS, AssumptionRow, Settings, assumption_rows

HINT_TO_GATE = {"PASS": "pass", "PASS_WITH_NOTICE": "pass_with_notice", "HOLD": "hold"}  # the 9d vocabulary of `genoarch_target.vocab.GATE`
STATE_TO_HINT = {
    "OK": "PASS",
    "UNKNOWN": "PASS_WITH_NOTICE",
    "UNGRADED": "PASS_WITH_NOTICE",
    "CONFLICT": "HOLD",
    "LIMITED_OR_BELOW": "HOLD",
}  # SB3 section 4c, Flag, gate, dosage
NO_HEADLINE_STATES = ("CONFLICT", "UNKNOWN")  # SB3 section 5: no single tier is shown for these two states


class FlagDisplay(Strict):
    """What S04 shows beside a variant of this gene: the worst pair's state, the tier shown (never for CONFLICT or UNKNOWN), the message and the pair count."""

    gene: str
    state: Literal["OK", "CONFLICT", "LIMITED_OR_BELOW", "UNKNOWN", "UNGRADED"]
    headline_shown: Optional[str]
    message: str
    pair_count: int
    worst_pair: Optional[Tuple[str, str]]
    points_changed: Literal[False] = False


def flag_display(gene: GeneOut) -> FlagDisplay:
    """The flag as S04 shows it. The headline is dropped for CONFLICT and UNKNOWN even when the resolver carries one (VER12-014)."""
    flag = gene.s04_flag
    return FlagDisplay(
        gene=gene.hgnc,
        state=flag.state,
        headline_shown=None if flag.state in NO_HEADLINE_STATES else flag.headline,
        message=flag.message,
        pair_count=flag.pair_count,
        worst_pair=flag.worst_pair,
    )


class GateHint(Strict):
    """A hint for 9d. 9d decides the action; a hint is never a verdict about the gene or the disease (SB3-D4)."""

    gene: str
    state: str
    hint: Literal["PASS", "PASS_WITH_NOTICE", "HOLD"]
    decided_by: Literal["9d"] = "9d"
    reason: str
    assumptions: Tuple[AssumptionRow, ...]


def hint_for_state(state: str, settings: Settings = DEFAULT_SETTINGS) -> Tuple[str, str]:
    """(hint, reason) for one state. `flags_only` (the default) is the SB3 section 4c mapping; `hold_on_unknown` also holds UNKNOWN, the stricter reading that
    SB3-D4 advises against because a novel candidate gene has no curation by definition."""
    if settings.gate_mapping == "hold_on_unknown" and state == "UNKNOWN":
        return "HOLD", "state UNKNOWN held under the stricter mapping; SB3-D4 advises against it"
    return STATE_TO_HINT[state], f"state {state}: the mapping of SB3 section 4c"


def gate_hint(gene: GeneOut, settings: Settings = DEFAULT_SETTINGS) -> GateHint:
    """The hint for the gene's worst pair under `settings.gate_mapping`; with the default settings it equals the resolver's own `gate_hint`."""
    hint, reason = hint_for_state(gene.s04_flag.state, settings)
    return GateHint(gene=gene.hgnc, state=gene.s04_flag.state, hint=hint, reason=reason, assumptions=assumption_rows(settings, ["SB3-D4"]))  # type: ignore[arg-type]


class S05Link(Strict):
    """One row for S05's gene-to-disease table: gene, disease and the lowest graded tier. The state is left out on purpose, so a gene is not penalised twice."""

    gene: str
    disease_id: str
    gencc_tier: Optional[str]

    @field_validator("disease_id")
    @classmethod
    def _disease(cls, value: str) -> str:
        if ":" not in value:
            raise ValueError("a disease id is a curie")
        return value


def s05_links(output: S4cOutput) -> Tuple[S05Link, ...]:
    """The reader switch for S05: its GenCC feature reads the 4c headline, so the pin is shared and no second normaliser exists (SB3 conflict 4)."""
    return tuple(S05Link(gene=g.hgnc, disease_id=p.disease_mondo, gencc_tier=p.headline) for g in output.genes for p in g.pairs)


class NoveltyRow(Strict):
    """What S08's novelty test reads: whether the gene has any curated assertion. UNKNOWN is the state a novel candidate gene has, so it never holds."""

    gene: str
    state: str
    curated: bool
    novel_candidate: bool
    message: str


def s08_novelty_rows(output: S4cOutput) -> Tuple[NoveltyRow, ...]:
    """One row per gene, in output order. A gene with no row is a novel candidate here, not a refuted one (SB3 section 4c)."""
    return tuple(
        NoveltyRow(
            gene=g.hgnc,
            state=g.s04_flag.state,
            curated=g.s04_flag.state != "UNKNOWN",
            novel_candidate=g.s04_flag.state == "UNKNOWN",
            message=g.s04_flag.message,
        )
        for g in output.genes
    )


# ----------------------------------------------------------------------------- the shipped 9d gate
def to_9d_input(output: S4cOutput) -> Dict[str, Any]:
    """The 4c output in the words the 9d shim accepts. The one change: the as-of word `current` (no date asked) becomes `exact`, because the 9d shim
    and SB3 section 2
    list `exact`, `approximate` and `refused` only (a spec conflict, listed in the README)."""
    data = dump(output)
    for gene in data["genes"]:
        for pair in gene["pairs"]:
            if pair["asof"] == "current":
                pair["asof"] = "exact"
    return data


class CrossCheck(Strict):
    """The hint of this package next to the gate of the shipped 9d for one gene-disease pair."""

    gene: str
    disease_mondo: str
    hint: str
    gate: str
    agree: bool
    flags: Tuple[str, ...]


def crosscheck_9d(output: S4cOutput, *, gene: str, disease_mondo: str, as_of: str, settings: Settings = DEFAULT_SETTINGS) -> CrossCheck:
    """Run `genoarch_target`'s validity gate on the 4c output and compare it with the hint for the same pair (a pair with no row is UNKNOWN, as 9d
    treats it)."""
    from genoarch_target.models import S4cOutput as TargetS4c
    from genoarch_target.s9d_gate import build_validity_gate

    target = TargetS4c.model_validate(to_9d_input(output))
    result = build_validity_gate(s4c=target, gene_ids=[gene], disease_id=disease_mondo, asof_mode="exact", as_of=as_of)
    record = next((g for g in output.genes if g.hgnc == gene), None)
    pair = next((p for p in (record.pairs if record else ()) if p.disease_mondo == disease_mondo), None)
    hint, _ = hint_for_state(pair.state if pair else "UNKNOWN", settings)
    gate = str(result.block["gate"])
    return CrossCheck(
        gene=gene, disease_mondo=disease_mondo, hint=hint, gate=gate, agree=HINT_TO_GATE[hint] == gate, flags=tuple(str(f) for f in result.block["flags"])
    )
