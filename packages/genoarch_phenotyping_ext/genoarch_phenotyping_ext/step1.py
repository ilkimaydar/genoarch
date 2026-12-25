"""Step 1 end to end with provenance: text and typed terms in, `S01Output` out (S01 section 2).

This module is glue over genoarch_phenotyping: 1a (`LexicalProposer`), 1b (`Normaliser`) and 1d (`Gate`) are called unchanged; what it adds is the
input assembly (inputs.py), the marginalised 1c block (marginalise.py), the provenance stamp (provenance.py) and the stop rules of section 7:
any block that abstains stops the later ones, and the earlier blocks stay in the output.
"""
from __future__ import annotations

import math
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, Optional

from genoarch_phenotyping import Gate, LexicalProposer, Normaliser, Ranking, ic_mass_ic6
from genoarch_phenotyping._version import LEXICAL_RULES_VERSION
from genoarch_phenotyping.models import NextEvidence, S1aResult, S1bResult, S1dResult

from . import constants as C
from .inputs import confidence_tables, findings_for_case, gate_view_of_text
from .marginalise import EngineRanker, Marginalised, draw_seed, marginalise, with_full_extras
from .models import (
    ExtractorRevision,
    Marginalisation,
    RunExtras,
    S01Config,
    S01Input,
    S01Output,
    S1cDisease,
    S1cGene,
    S1cHypothesis,
    S1cNext,
    S1cOpenWorld,
    S1cResult,
    S1cUncertainty,
)
from .provenance import ReleaseInfo, build_provenance


@dataclass(frozen=True)
class Step1Run:
    """The contract object, and the whole averaged ranking behind it (None when ranking did not run) for the stages that read it."""

    output: S01Output
    ranking: Optional[Ranking]


def _r(value: float) -> float:
    return round(min(1.0, max(0.0, float(value))), C.OUTPUT_DECIMALS)


def _finite(value: Any) -> Optional[float]:
    return float(value) if isinstance(value, (int, float)) and math.isfinite(value) else None


def build_s1c(ranking: Ranking, analysis: Mapping[str, Any], names: Mapping[str, str], rank_stability: float, top_n: int = C.S1C_TOP_N) -> S1cResult:
    """The `s1c` block from the averaged ranking. Gene posteriors are the sum over diseases of P(D)/k(D) (S01 section 4, 1c), the uncertainty numbers
    are taken over the averaged posteriors, and the open-world test, the hypotheses and the next findings come from the whole-profile analysis."""
    rows = ranking.diseases
    posteriors = [d.posterior for d in rows]
    top1 = posteriors[0]
    top2 = posteriors[1] if len(posteriors) > 1 else 0.0
    entropy = -math.fsum(p * math.log2(p) for p in posteriors if p > 0.0)
    gene_mass: dict[str, float] = {}
    for d in rows:
        for gene in d.genes:
            gene_mass[gene] = gene_mass.get(gene, 0.0) + d.posterior / len(d.genes)
    no_gene = 1.0 - math.fsum(d.posterior for d in rows if d.genes)
    genes = sorted(gene_mass.items(), key=lambda kv: (-round(kv[1], 12), kv[0]))[:top_n]
    world = (analysis.get("uncertainty") or {}).get("open_world") or {}
    p_value = _finite(world.get("p_value"))
    z_value = _finite(world.get("z_max", world.get("z")))
    hypotheses = [S1cHypothesis(symbol=h["symbol"], note=str(h.get("label") or "hypothesis")) for h in analysis.get("hypotheses", ())]
    return S1cResult(
        diseases=[S1cDisease(id=d.id, name=names.get(d.id, d.id), posterior=_r(d.posterior)) for d in rows[:top_n]],
        genes=[S1cGene(symbol=g, posterior=_r(p)) for g, p in genes],
        uncertainty=S1cUncertainty(
            top1_posterior=_r(top1), top1_margin=_r(top1 - top2), entropy_bits=round(max(0.0, entropy), C.OUTPUT_DECIMALS), no_known_gene_mass=_r(no_gene),
        ),
        open_world=S1cOpenWorld(
            z=None if z_value is None else round(z_value, C.OUTPUT_DECIMALS),
            p=None if p_value is None else _r(p_value),
            abstain=bool(world.get("abstain", False)),
        ),
        rank_stability=_r(rank_stability),
        next_phenotypes=[S1cNext(id=n.id, label=n.label, gain=round(max(0.0, n.gain), C.OUTPUT_DECIMALS)) for n in ranking.next_phenotypes],
        hypotheses=hypotheses,
    )


def _no_rankable(s1a: Optional[S1aResult]) -> S1dResult:
    evidence = [NextEvidence(type="text")] if s1a is not None else []
    return S1dResult(
        verdict="abstain", score=None, threshold=None, reason_code=C.REASON_NO_RANKABLE, message=C.MSG_NO_RANKABLE, conformal_set=None,
        next_evidence=evidence, selection_record=None,
    )


def run_step1(
    inp: S01Input,
    *,
    engine: Any,
    proposer: LexicalProposer,
    normaliser: Normaliser,
    gate: Gate,
    index_sha256: str,
    today: Optional[date] = None,
    registry: Optional[Sequence[ReleaseInfo]] = None,
    accepted: Collection[str] = (),
    seed: int = C.DEFAULT_SEED,
    n_draws: int = C.DEFAULT_DRAWS,
    top_n: int = C.S1C_TOP_N,
    flags: Sequence[str] = (),
    phenopacket_store_version: Optional[str] = None,
    annotation_release: Optional[str] = None,
) -> Step1Run:
    """Run 1a, 1b, 1c and 1d for one case and stamp the result. `today` is used only when the input has no `as_of_date` (the library never reads a
    clock); `accepted` holds the ids a reviewer accepted from the held list; `flags` are the section 6 flags `calibration_borrowed` and
    `approximate_as_of`, set by whatever built the index or the calibration."""
    as_of = inp.as_of_date or today
    if as_of is None:
        raise ValueError("pass as_of_date in the input or today to run_step1: the library does not read a clock")
    unknown = [f for f in flags if f not in C.PROVENANCE_FLAGS]
    if unknown:
        raise ValueError(f"flags must be among {', '.join(C.PROVENANCE_FLAGS)}")
    config = inp.config or S01Config()
    if config.k_max is not None and config.k_max != gate.k_max:
        gate = Gate(gate.calibration, k_max=config.k_max, tau=gate.tau, rule=gate.rule)

    text = inp.clinical_text if inp.clinical_text and inp.clinical_text.strip() else None
    s1a: Optional[S1aResult] = proposer.propose(text) if text is not None else None
    s1b: S1bResult = normaliser.normalise(findings_for_case(inp, s1a), accepted=accepted)
    gate_s1a = gate_view_of_text(inp, s1a)
    stamp, as_of_check = build_provenance(
        engine, index_sha256=index_sha256, as_of=as_of, calibration=gate.calibration, registry=registry, annotation_release=annotation_release,
    )

    stopped = s1b.abstain is not None or (gate_s1a is not None and gate_s1a.abstain is not None)
    ranking: Optional[Ranking] = None
    s1c: Optional[S1cResult] = None
    marginal: Optional[Marginalised] = None
    if stopped:
        s1d = gate.decide(s1b, s1a=gate_s1a, ranking=None, alpha=inp.alpha)
    elif not s1b.present:
        s1d = _no_rankable(gate_s1a)
    else:
        ranker = EngineRanker(engine, universe=config.universe, null_samples=config.null_samples)
        full, analysis = ranker.full(s1b.present, s1b.absent)

        def rank(present: Sequence[str], absent: Sequence[str]) -> Ranking:
            return full if list(present) == list(s1b.present) and list(absent) == list(s1b.absent) else ranker.draw(present, absent)

        present_conf, absent_conf = confidence_tables(engine, normaliser, inp, s1a, tuple(accepted))
        marginal = marginalise(s1b.present, s1b.absent, present_conf, absent_conf, rank, seed=draw_seed(seed, inp.case_id), n_draws=n_draws)
        ranking = with_full_extras(marginal.ranking, full)
        names = dict(zip(engine.kb.disease_ids, engine.kb.disease_names))
        s1c = build_s1c(ranking, analysis, names, marginal.rank_stability, top_n)
        s1d = gate.decide(s1b, s1a=gate_s1a, ranking=ranking, alpha=inp.alpha, ic_mass=ic_mass_ic6(engine.kb, s1b.present), score=None)

    counts = marginal or Marginalised(Ranking((), 0), 1.0, 0, 0, 0, 0, 0)
    extras = RunExtras(
        path="lexical",
        extractor_revisions={C.EXTRACTOR_LEXICAL: ExtractorRevision(revision=f"lexical-rules-{LEXICAL_RULES_VERSION}")},
        phenopacket_store_version=phenopacket_store_version, flags=list(flags), as_of_check=as_of_check,  # type: ignore[arg-type]
        marginalisation=Marginalisation(
            rule=C.RANK_STABILITY_RULE, n_draws_requested=counts.n_draws_requested, n_draws_used=counts.n_draws_used, n_empty_draws=counts.n_empty_draws,
            n_uncertain_terms=counts.n_uncertain_terms, seed=counts.seed,
        ),
        input_digest=inp.digest(),
    )
    output = S01Output(case_id=inp.case_id, provenance=stamp, run=extras, s1a=s1a, s1b=s1b, s1c=s1c, s1d=s1d)
    return Step1Run(output=output, ranking=ranking)
