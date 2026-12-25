"""S05 to S08 hand-off (IFC02 adapters AD02, AD04, AD05 and AD08 on this edge; themes TH01, TH11, TH15; rows IF02-009 to IF02-013, IF02-016, IF02-058 to
IF02-062, IF02-065).

S05 lists variants as canonical keys and evidence as `prov_event:N`; S08 takes the A10 text for a variant and `evidence_edge_ids`. The identity of a
candidate stays the
key. The A10 text exists only for single-base substitutions and is display text for the S08 model that still checks that pattern; every other key is held
back and
named in a list, never converted by guessing. S08 copies the cascade status from S05; here it is derived from the gate and compared.

`S08Candidate` is an INTEGRATION SHIM for the S08 candidate as amendment AM02b would write it (keys instead of text, typed provenance sequences); the
package model
`genoarch_routing.contract.Candidate` is the current form and is produced by `to_routing_candidate`.
"""

from __future__ import annotations

from typing import Any, Iterable, Literal, Mapping

from genoarch_reconcile.models_s05 import Hypothesis as S05Hypothesis
from genoarch_routing.contract import Candidate as RoutingCandidate
from pydantic import BaseModel, ConfigDict

from .codes import HandoffRefusal
from .ids import hgvsg_to_key, keys_for_display, variant_id_to_key
from .picks import default_assumed
from .provenance import prov_seq, prov_seqs

Verdict = Literal["plausible", "implausible", "unassessable"]


class S08Candidate(BaseModel):
    """INTEGRATION SHIM: one S08 candidate in the key form of amendment AM02b. The variants are canonical keys; the evidence ids are provenance sequences."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    gene_symbol: str
    variants: tuple[str, ...]
    evidence_ids: tuple[int, ...]
    s06_verdict: Verdict


def _get(obj: Any, name: str) -> Any:
    return obj.get(name) if isinstance(obj, Mapping) else getattr(obj, name, None)


@default_assumed("TH01", "TH11")
def s08_candidates_from_s05(hypotheses: Iterable[S05Hypothesis], s06_verdicts: Iterable[Any]) -> tuple[list[S08Candidate], list[int]]:
    """One S08 candidate per gene of the S05 hypotheses, in rank order, and the ranks left out (a hypothesis with no gene symbol). DEFAULT_ASSUMED TH01, TH11.

    A gene that appears in two hypotheses is one candidate with the union of its variant keys and evidence sequences. The S06 verdict word of the gene is
    required:
    S06 saying nothing about a gene is not the same as S06 being unable to assess it, so a missing verdict is refused.
    """
    verdicts = {_get(v, "gene"): _get(v, "verdict") for v in s06_verdicts}
    order: list[str] = []
    variants: dict[str, set[str]] = {}
    evidence: dict[str, set[int]] = {}
    left: list[int] = []
    for hypothesis in sorted(hypotheses, key=lambda h: h.rank):
        gene = hypothesis.gene_symbol
        if gene is None:
            left.append(hypothesis.rank)
            continue
        if gene not in verdicts:
            raise HandoffRefusal("HR-S08-NO-S06")
        if gene not in variants:
            order.append(gene)
            variants[gene], evidence[gene] = set(), set()
        variants[gene].update(variant_id_to_key(v) for v in hypothesis.variants)
        evidence[gene].update(prov_seqs(hypothesis.evidence_ids))
    candidates = [
        S08Candidate(gene_symbol=g, variants=tuple(sorted(variants[g])), evidence_ids=tuple(sorted(evidence[g])), s06_verdict=verdicts[g]) for g in order
    ]
    return candidates, left


@default_assumed("TH01")
def to_routing_candidate(candidate: S08Candidate) -> tuple[RoutingCandidate, list[dict[str, str]]]:
    """The current `genoarch_routing` candidate (A10 text for the variants, `prov_event:N` strings) and the keys that have no such text. DEFAULT_ASSUMED TH01.

    The held-back keys (`{"key", "code"}`) stay with the caller; they are never turned into text. Level 1 exports carry no variants at all, so a held-back
    key only
    matters at level 2.
    """
    shown, held = keys_for_display(list(candidate.variants))
    built = RoutingCandidate(
        gene_symbol=candidate.gene_symbol,
        variants=shown,
        evidence_edge_ids=[f"prov_event:{n}" for n in candidate.evidence_ids],
        s06_verdict=candidate.s06_verdict,
    )
    return built, held


def from_routing_candidate(candidate: RoutingCandidate, case_build: str) -> S08Candidate:
    """The key form of a `genoarch_routing` candidate (the reverse of `to_routing_candidate` for the keys that were shown). The build is the case's, never
    guessed."""
    keys = tuple(sorted(hgvsg_to_key(text, case_build) for text in candidate.variants))
    return S08Candidate(
        gene_symbol=candidate.gene_symbol,
        variants=keys,
        evidence_ids=tuple(sorted(prov_seq(ref) for ref in candidate.evidence_edge_ids)),
        s06_verdict=candidate.s06_verdict,
    )


__all__ = ["S08Candidate", "from_routing_candidate", "s08_candidates_from_s05", "to_routing_candidate"]
