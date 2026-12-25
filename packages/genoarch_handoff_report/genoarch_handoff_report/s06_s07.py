"""S06 to S07 and S05 to S07 hand-offs (IFC02 adapters AD01, AD03, AD23; themes TH08, TH20; rows IF02-001, IF02-002, IF02-003, IF02-044, IF02-066).

S07 needs a mechanism per candidate and S06 emits none, so the mechanism is `unknown` (likelihood ratio 1, uninformative) unless a stage states one; it is never
defaulted to loss of function with nonsense-mediated decay. S07 takes one candidate per S05 hypothesis that carries a variant; the variant goes in as the
canonical key (`genoarch_omics` accepts a key or the A10 text as an opaque label, and refuses the mitochondrial key). The date S06 and S04 write as `as_of` is
`knowledge_asof` everywhere else.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Optional, get_args

from genoarch_dossier.constants import LICENCE_CLASSES, WITHHELD_LICENCE_CLASSES
from genoarch_omics.models import Candidate as S07Candidate
from genoarch_omics.models import Mechanism
from genoarch_reconcile.models_s05 import Hypothesis as S05Hypothesis
from genoarch_resources import LicenceClass
from pydantic import ValidationError

from .codes import HandoffRefusal
from .ids import variant_id_to_key
from .picks import DEFAULT_PICKS, Picks, default_assumed

S07_MECHANISMS: tuple[str, ...] = get_args(Mechanism)


def _get(obj: Any, name: str) -> Any:
    return obj.get(name) if isinstance(obj, Mapping) else getattr(obj, name, None)


@default_assumed("TH20")
def mechanism_for_s07(s06_gene: Any, s04_word: Optional[str] = None, picks: Picks = DEFAULT_PICKS) -> str:
    """The S07 mechanism word for a gene. DEFAULT_ASSUMED TH20.

    A mechanism that the S06 record states must be one of the six S07 words (anything else is refused, not mapped). S06 emits none today, so the S04 word is
    mapped as far as it safely goes (`picks.s04_mechanism`: loss of function cannot be split into decay and other, so it stays `unknown`); a word that is
    not in the table is `unknown`. It is never `LoF_NMD` by default.
    """
    stated = _get(s06_gene, "mechanism")
    if stated is not None:
        if stated not in S07_MECHANISMS:
            raise HandoffRefusal("HR-MECH-WORD")
        return str(stated)
    return picks.s04_mechanism.get(s04_word, "unknown") if s04_word is not None else "unknown"


def asof_args(record: Mapping[str, Any]) -> dict[str, Any]:
    """S06's and S04's `as_of` renamed to `knowledge_asof`. Both names with different values are refused. A value of None (current mode) stays None."""
    if "as_of" in record and "knowledge_asof" in record and record["as_of"] != record["knowledge_asof"]:
        raise HandoffRefusal("HR-ASOF-CONFLICT")
    out = {key: value for key, value in record.items() if key != "as_of"}
    if "as_of" in record and "knowledge_asof" not in record:
        out["knowledge_asof"] = record["as_of"]
    return out


@default_assumed("TH08")
def licence_letter(value: Any) -> str:
    """The licence class letter A, B, C, D or U (U, unresolved, fails closed like D). DEFAULT_ASSUMED TH08.

    A letter passes. A name of the register class (`OPEN_CC_BY`, `PAID`, `UNKNOWN` and so on) is read through the table that `genoarch_resources` ships
    (`LicenceClass.platform_class`); nothing else is accepted. Which letter the lab classes of S06 and S07 should take is an owner decision (IFC04 TH08).
    """
    if isinstance(value, str) and value in LICENCE_CLASSES:
        return value
    try:
        return str(LicenceClass(str(getattr(value, "value", value))).platform_class)
    except ValueError:
        raise HandoffRefusal("HR-LICENCE-LETTER") from None


def is_withheld(value: Any) -> bool:
    """True for a class whose content is never persisted or shown (D and U)."""
    return licence_letter(value) in WITHHELD_LICENCE_CLASSES


@dataclass(frozen=True)
class S07Plan:
    """The S07 candidates built from an S05 list: the candidates, the none-of-the-above prior, the ranks left out and the variants a candidate could not
    carry."""

    candidates: tuple[S07Candidate, ...]
    nota_prior: float
    left_out_ranks: tuple[int, ...]
    extra_variants: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    hypothesis_ranks: Mapping[str, int] = field(default_factory=dict)


def candidates_for_s07(
    hypotheses: Iterable[S05Hypothesis],
    nota_mass: float,
    s06_verdicts: Iterable[Any] = (),
    s04_words: Optional[Mapping[str, str]] = None,
    picks: Picks = DEFAULT_PICKS,
) -> S07Plan:
    """One S07 candidate per S05 hypothesis that has a gene and a variant, in S05 rank order. DEFAULT_ASSUMED TH20 (mechanism) and TH01 (variant key).

    The candidate id is `h<rank>` (the convention of `genoarch_omics.candidates_from_s05`), the prior is the S05 posterior, the variant is the first key of the
    hypothesis as a canonical key, and further variants (a compound-heterozygous model) are listed in `extra_variants` because S07 has one variant slot.
    `hypothesis_ranks` is the explicit link candidate id to S05 rank that S17 needs (amendment AM12 would carry it inside the S07 candidate). A hypothesis
    with no variant or no gene is listed in `left_out_ranks`. `s04_words` maps a gene symbol to the S04 mechanism word.
    """
    if isinstance(nota_mass, bool) or not isinstance(nota_mass, (int, float)) or not 0.0 <= nota_mass <= 1.0:  # a probability; NaN fails the range test too
        raise HandoffRefusal("HR-NOTA-MASS")
    verdict_by_gene = {_get(v, "gene"): v for v in s06_verdicts}
    kept: list[S07Candidate] = []
    left: list[int] = []
    extra: dict[str, tuple[str, ...]] = {}
    ranks: dict[str, int] = {}
    for hypothesis in sorted(hypotheses, key=lambda h: h.rank):
        if not hypothesis.variants or hypothesis.gene_symbol is None:
            left.append(hypothesis.rank)
            continue
        keys = [variant_id_to_key(v) for v in hypothesis.variants]
        gene = hypothesis.gene_symbol
        mechanism = mechanism_for_s07(verdict_by_gene.get(gene, {}), (s04_words or {}).get(gene), picks)
        try:
            candidate = S07Candidate(id=f"h{hypothesis.rank}", gene_symbol=gene, variant=keys[0], prior=hypothesis.posterior, mechanism=mechanism)
        except ValidationError:
            raise HandoffRefusal("HR-S07-VARIANT") from None
        kept.append(candidate)
        ranks[candidate.id] = hypothesis.rank
        if len(keys) > 1:
            extra[candidate.id] = tuple(keys[1:])
    return S07Plan(tuple(kept), nota_mass, tuple(left), extra, ranks)


__all__ = ["S07_MECHANISMS", "S07Plan", "asof_args", "candidates_for_s07", "is_withheld", "licence_letter", "mechanism_for_s07"]
