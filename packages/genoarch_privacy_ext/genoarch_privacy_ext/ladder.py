"""The generalisation ladder g0 to g4 and the interface a generaliser (S08) calls (SF3 sections 4.4 and 5; task F3-08, inputs of F3-09).

`genoarch_privacy.scoring.score_view` already evaluates g0 (as entered), g1 (drop genes) and g3 (organ-system ancestors). This module adds the two levels
that package does not build and the view of every level as data, so that a linkage simulator (F3-09, not built here) and a person who reads a "what
leaves" diff both see the same thing:

* g2, cap term information content. The information content of a term is `-log2(share of corpus records whose ancestor-closed set holds it)`. A term above
  the cap is replaced by its most specific ancestor under the cap (ties: the smaller id); with no such ancestor it is dropped. SF3 names the level and gives
  no cap, so `IC_CAP_BITS` is a pick (UNVERIFIED) and a parameter everywhere.
* g4, counts only. The release says how many phenotype terms the case has and nothing else. A record is consistent with a count when it has exactly that
  many terms of its own. This reading of "counts only" is mine (UNVERIFIED); SF3 gives no more than the two words.

`propose_generalisation` answers the question S08 asks before an export ("what is the least I must generalise for the score to clear the limit?") with a
`GeneralisationProposal`: the first level, in the order g0 to the highest allowed level, whose k_hat reaches ceil(1/tau), the operations that turn the view
into that level's view, and the abstention hints when no level clears. It never changes the case, never sends anything, and makes no claim that a
view is fit to send:
it reports a count against a named reference set. `genoarch_routing` (S08) keeps its own parent-map generaliser (`generalise_terms`) and does not call this
module; the wiring is a proposed diff in docs/impl/IMP56/PATCH_NOTES.md.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_privacy.constants import MIN_K_FOR_TAU
from genoarch_privacy.corpus import CorpusIndex
from genoarch_privacy.fields import FieldView
from genoarch_privacy.messages import resolves_risk_above_tau, resolves_uncovered
from genoarch_privacy.scoring import count_consistent, score_view

from ._common import assumption_stamp

LADDER = ("g0", "g1", "g2", "g3", "g4")
IC_CAP_BITS = 4.0  # UNVERIFIED pick: SF3 section 5 names g2 ("cap term information content") and gives no value
DEFAULT_MAX_LEVEL = "g3"  # SF3 section 5: "the highest allowed ladder level (default g3, my pick)"
OP_KINDS = ("drop_gene", "replace_term", "drop_term", "counts_only")


@dataclass(frozen=True)
class LadderView:
    """What would leave at one level, and how many corpus records are consistent with it."""

    level: str
    terms: tuple[str, ...]
    genes: tuple[str, ...]
    sex: Optional[str]
    n_terms: Optional[int]  # set at g4 only
    k_hat: int


@dataclass(frozen=True)
class Op:
    """One change from the g0 view: a gene dropped, a term replaced by `targets`, a term dropped, or only a count kept."""

    kind: str
    source: Optional[str]
    targets: tuple[str, ...] = ()


@dataclass(frozen=True)
class GeneralisationProposal:
    status: str  # no_change | proposed | none_clears
    level: Optional[str]
    ops: tuple[Op, ...]
    k_before: int
    k_after: Optional[int]
    need: int
    corpus_id: str
    levels: tuple[tuple[str, int], ...]  # (level, k_hat) for every level that was evaluated
    resolves_with: tuple[str, ...]
    released: Optional[LadderView] = None  # the view at the level that clears the limit (case content: device only); None when none clears

    def what_leaves(self) -> list[str]:
        """Plain lines for the diff a person reads. They name case content (terms, genes): show them on the device, never log them."""
        lines: list[str] = []
        for op in self.ops:
            if op.kind == "drop_gene":
                lines.append(f"gene {op.source} is not sent")
            elif op.kind == "replace_term":
                lines.append(f"term {op.source} is sent as {', '.join(op.targets)}")
            elif op.kind == "drop_term":
                lines.append(f"term {op.source} is not sent")
            else:
                lines.append(f"only the number of terms ({op.targets[0]}) is sent")
        return lines

    def to_dict(self) -> dict[str, Any]:
        """Plain data, sorted and byte-stable. Holds case content in `ops`: for the device and for tests, not for a log."""
        return {
            "status": self.status,
            "level": self.level,
            "k_before": self.k_before,
            "k_after": self.k_after,
            "need": self.need,
            "corpus_id": self.corpus_id,
            "levels": [{"level": lv, "k_hat": k} for lv, k in self.levels],
            "ops": [{"kind": o.kind, "source": o.source, "targets": list(o.targets)} for o in self.ops],
            "resolves_with": list(self.resolves_with),
            "assumed": assumption_stamp("D-SF3-2"),
        }


def information_content(corpus: CorpusIndex) -> dict[str, float]:
    """Bits of information of each term that occurs in the corpus: -log2(records holding it / records). Empty for an empty corpus."""
    n = len(corpus.records)
    counts: dict[str, int] = {}
    for record in corpus.records:
        for term in record.closed:
            counts[term] = counts.get(term, 0) + 1
    return {term: round(-math.log2(c / n), 6) for term, c in counts.items()} if n else {}


def _cap_one(corpus: CorpusIndex, term: str, cap: float, ic: dict[str, float]) -> Optional[str]:
    """The term at ladder g2: itself when its information content is within the cap, else its most specific ancestor within the cap, else None (dropped)."""
    closure = corpus.ontology.closure_of(term)
    if closure is None or ic.get(term, math.inf) <= cap:  # a term the ontology does not know stays as it is, so it matches nothing: fail closed, as in g3
        return term
    options = sorted((a for a in closure if a != term and ic.get(a, math.inf) <= cap), key=lambda a: (-ic[a], a))
    return options[0] if options else None


def _cap_terms(corpus: CorpusIndex, terms: tuple[str, ...], cap: float, ic: dict[str, float]) -> tuple[str, ...]:
    return tuple(sorted({kept for kept in (_cap_one(corpus, t, cap, ic) for t in terms) if kept is not None}))


def ladder_views(corpus: CorpusIndex, view: FieldView, tau: float, *, ic_cap_bits: float = IC_CAP_BITS) -> tuple[LadderView, ...]:
    """The view and its k_hat at every level g0 to g4, in ladder order. g0, g1 and g3 come from `genoarch_privacy.scoring.score_view`."""
    base = {item.level: item for item in score_view(corpus, view, tau, "g3").levels}
    ic = information_content(corpus)
    g2_terms = _cap_terms(corpus, view.terms, ic_cap_bits, ic)
    n_terms = len(view.terms)
    out = []
    for level in LADDER:
        if level in base:
            item = base[level]
            out.append(LadderView(level, item.terms, item.genes, view.sex, None, item.k_hat))
        elif level == "g2":
            out.append(LadderView("g2", g2_terms, (), view.sex, None, count_consistent(corpus, g2_terms, (), view.sex)))
        else:
            out.append(LadderView("g4", (), (), None, n_terms, sum(1 for r in corpus.records if len(r.own) == n_terms)))
    return tuple(out)


def _ops(original: FieldView, target: LadderView, corpus: CorpusIndex, cap: float, ic: dict[str, float]) -> tuple[Op, ...]:
    ops = [Op("drop_gene", g) for g in original.genes if g not in target.genes]
    if target.level == "g4":
        return tuple(ops) + (Op("counts_only", None, (str(target.n_terms),)),)
    for term in original.terms:
        if target.level == "g2":
            kept = _cap_one(corpus, term, cap, ic)
            if kept is None:
                ops.append(Op("drop_term", term))
            elif kept != term:
                ops.append(Op("replace_term", term, (kept,)))
        elif target.level == "g3":
            organs = corpus.ontology.organ_systems_of(term)
            if organs:
                ops.append(Op("replace_term", term, tuple(sorted(organs))))
    return tuple(ops)


def propose_generalisation(
    corpus: CorpusIndex,
    view: FieldView,
    tau: float,
    *,
    max_level: str = DEFAULT_MAX_LEVEL,
    ic_cap_bits: float = IC_CAP_BITS,
) -> GeneralisationProposal:
    """The first ladder level (g0 up to `max_level`) whose k_hat reaches ceil(1/tau), with the operations that reach it. Pure and deterministic.

    `status` is `no_change` when g0 already clears the limit, `proposed` when a higher level does, and `none_clears` when none up to `max_level` does
    (then `resolves_with` lists what would help). A view with no term and no gene has nothing to score and gets `none_clears`: absence of a profile is not
    evidence of low risk.
    """
    if tau not in MIN_K_FOR_TAU:
        raise ValueError("tau is one of 0.02, 0.05, 0.1")
    if max_level not in LADDER:
        raise ValueError("max_level is one of " + ", ".join(LADDER))
    need = MIN_K_FOR_TAU[tau]
    views = ladder_views(corpus, view, tau, ic_cap_bits=ic_cap_bits)
    allowed = views[: LADDER.index(max_level) + 1]
    levels = tuple((v.level, v.k_hat) for v in allowed)
    scoreable = bool(view.terms or view.genes)
    first = next((v for v in allowed if v.k_hat >= need), None) if scoreable else None
    k_before = views[0].k_hat
    if first is None:
        passing = None
        hints = resolves_uncovered(passing) if k_before == 0 else resolves_risk_above_tau(passing)
        return GeneralisationProposal("none_clears", None, (), k_before, None, need, corpus.corpus_id, levels, tuple(hints))
    if first.level == "g0":
        return GeneralisationProposal("no_change", "g0", (), k_before, first.k_hat, need, corpus.corpus_id, levels, (), first)
    ops = _ops(view, first, corpus, ic_cap_bits, information_content(corpus))
    return GeneralisationProposal("proposed", first.level, ops, k_before, first.k_hat, need, corpus.corpus_id, levels, (), first)
