"""S07 to S17 hand-off: the S05 rank link and the S07 envelope (IFC02 adapters AD04, AD07, AD08, AD10, AD12, AD13; themes TH01, TH10, TH11, TH12, TH15,
TH20, TH21; rows IF02-049, IF02-053, IF02-061, IF02-062).

S17 refuses an S07 candidate that has no rank link to the S05 hypothesis list. The omics candidate holds one variant and no S05 rank, so the link is made
here, one to
one: from an explicit map (the one `candidates_for_s07` returns) when there is one, otherwise from a join on the gene symbol and the variant key that must find
exactly one S05 hypothesis. Anything else raises `HR-RANK-LINK`; no rank is ever guessed from the order of a list.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping, Optional, Sequence

from genoarch_interop import normalise_status
from genoarch_omics.models import Candidate as S07InputCandidate
from genoarch_omics.outputs import S07Output
from genoarch_reconcile.models_s05 import Hypothesis as S05Hypothesis

from .abstentions import convert_abstention
from .codes import HandoffRefusal
from .envelope import make_envelope
from .ids import variant_id_to_key, variant_text_to_key
from .next_evidence import unify_next_evidence
from .picks import DEFAULT_PICKS, Picks, default_assumed
from .pins import s07_pin_ids

LANE_KEYS = ("lane", "outcome", "label", "lr", "calibrated", "power_model", "power_cal_lo", "code", "reason")


def _get(obj: Any, name: str) -> Any:
    return obj.get(name) if isinstance(obj, Mapping) else getattr(obj, name, None)


@default_assumed("TH20")
def rank_link(
    candidates: Iterable[Any],
    hypotheses: Iterable[S05Hypothesis],
    *,
    explicit: Optional[Mapping[str, int]] = None,
    inputs: Iterable[S07InputCandidate] = (),
    case_build: str = "GRCh38",
) -> dict[str, int]:
    """Candidate id to S05 rank, one to one. DEFAULT_ASSUMED TH20 (the S07 candidate carries the S05 rank).

    With `explicit` (candidate id to rank) the link is that map, checked against the hypothesis list: the rank must exist and its gene must be the
    candidate's gene.
    Without it the candidate is joined to the S05 hypotheses on the gene symbol. When `inputs` (the S07 input candidates) is given, the variant of the input
    candidate with the same id adds the variant key to the join; with `inputs` omitted (the default) the join is on the gene symbol alone and the variant is not
    compared (VER18-016). The join must leave exactly one hypothesis. Two candidates on one rank, a repeated candidate id or an unmatched candidate raise
    `HR-RANK-LINK`.
    """
    by_rank = {h.rank: h for h in hypotheses}
    variant_of = {c.id: c.variant for c in inputs}
    links: dict[str, int] = {}
    for candidate in candidates:
        cid, gene = _get(candidate, "id"), _get(candidate, "gene_symbol")
        if cid in links:
            raise HandoffRefusal("HR-RANK-LINK")
        if explicit is not None and cid in explicit:
            rank = explicit[cid]
            if rank not in by_rank or by_rank[rank].gene_symbol != gene:
                raise HandoffRefusal("HR-RANK-LINK")
        else:
            matches = [h for h in by_rank.values() if h.gene_symbol == gene]
            if variant_of.get(cid):
                key = variant_text_to_key(variant_of[cid], case_build)
                matches = [h for h in matches if key in {variant_id_to_key(v) for v in h.variants}]
            if len(matches) != 1:
                raise HandoffRefusal("HR-RANK-LINK")
            rank = matches[0].rank
        links[cid] = rank
    if len(set(links.values())) != len(links):
        raise HandoffRefusal("HR-RANK-LINK")
    return links


@default_assumed("TH10", "TH11", "TH12", "TH15", "TH21")
def s07_envelope(
    output: S07Output,
    links: Mapping[str, int],
    pin_lookup: Mapping[str, int],
    *,
    prov_events: Sequence[Any] = (),
    picks: Picks = DEFAULT_PICKS,
) -> dict[str, Any]:
    """The report envelope of an S07 output. DEFAULT_ASSUMED TH10, TH11, TH12, TH15, TH21.

    Every candidate must have a rank in `links` (`HR-RANK-LINK` otherwise). The stage status comes from the verdict word through the interop table, each
    abstention
    must convert through the per-code table (its original record is kept, so the S07 `code` is not lost) and the S07 pin strings become integer ids through the
    lookup the caller holds. `prov_events` are supplied by the caller; S07 holds none of its own.
    """
    state = normalise_status(output.verdict)
    candidates = []
    for cand in output.candidates:
        if cand.id not in links:
            raise HandoffRefusal("HR-RANK-LINK")
        candidates.append(
            {
                "id": cand.id,
                "rank": links[cand.id],
                "gene_symbol": cand.gene_symbol,
                "label": cand.label,
                "strength": cand.strength,
                "posterior": cand.posterior,
                "prior_rank": cand.prior_rank,
                "posterior_rank": cand.posterior_rank,
                "lanes": [{k: v for k, v in lane.model_dump(mode="json").items() if k in LANE_KEYS} for lane in cand.lanes],
            }
        )
    records = [record.model_dump(mode="json") for record in output.abstentions]
    for record in records:
        convert_abstention(record, "S07", picks)  # raises HR-REASON-UNMAPPED or HR-DETAIL-LONG; the record itself is kept as written
    payload = {
        "verdict": output.verdict,
        "candidates": candidates,
        "next_evidence": [unify_next_evidence(item.model_dump(mode="json", exclude_none=True), "S07") for item in output.next_evidence],
        "nota_prior": output.nota_prior,
        "nota_posterior": output.nota_posterior,
        "k_tests": output.k_tests,
        "calibration_version": output.calibration_version,
    }
    return make_envelope(
        "S07",
        state.status.value,
        payload,
        abstentions=records,
        risk_ledger=output.risk_ledger.model_dump(mode="json"),
        pins=s07_pin_ids(list(output.pins), pin_lookup),
        prov_events=prov_events,
    )


__all__ = ["rank_link", "s07_envelope"]
