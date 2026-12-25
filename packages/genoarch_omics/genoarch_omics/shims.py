"""INTEGRATION SHIM for Step 5 (S05, task IMP27 has no package yet): a small local input model and the mapping to S07 candidates.

The models follow S07 section 2 ("one per S05 Hypothesis that carries a variant", `prior` = the S05 posterior, S05 `nota_mass` becomes `nota_prior`)
and the S05 contract in `S05 - Phenotype-genotype reconciliation.md` section 2 (`Hypothesis`, `S05Output`), reduced to the fields S07 reads. When a
real S05 package exists, replace this module by an import of its types; nothing else in this package depends on it.

Two things S05 does not carry are supplied by the caller and fail safe when absent: `mechanism` (S04 and S06 should emit it, SB6 conflict row 1;
the default `unknown` means no lane can contradict) and `s04_bin` and `expected_fc` (default None).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Annotated, Optional

from pydantic import BaseModel, ConfigDict, Field

from .models import Candidate, Mechanism, Prob

VariantId = Annotated[str, Field(pattern=r"^[0-9XYM]+-[0-9]+-[ACGT]+-[ACGT]+$")]  # S05 section 2: chrom-pos-ref-alt


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class S05Hypothesis(_Strict):
    """The fields of the S05 `Hypothesis` that S07 reads."""

    rank: Annotated[int, Field(ge=1)]
    disease_id: Optional[Annotated[str, Field(pattern=r"^[A-Za-z]+:[0-9]+$")]] = None
    gene_symbol: Optional[Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,31}$")]] = None
    variants: list[VariantId] = Field(default_factory=list)
    posterior: Prob


class S05Ranked(_Strict):
    """The fields of `S05Output` that S07 reads."""

    hypotheses: list[S05Hypothesis]
    nota_mass: Prob
    knowledge_asof: date


def candidates_from_s05(ranked: S05Ranked, mechanisms: Optional[Mapping[int, Mechanism]] = None) -> tuple[list[Candidate], float, list[int]]:
    """Map S05 hypotheses to S07 candidates. Returns (candidates, nota_prior, ranks of hypotheses left out).

    A hypothesis is left out when it has no variant or no gene symbol (S07 takes only those that carry a variant). A hypothesis with several variants
    uses the first one (a compound-heterozygous model is not split here). `mechanisms` maps an S05 rank to a mechanism; absent means `unknown`.
    """
    mechanisms = mechanisms or {}
    kept: list[Candidate] = []
    left_out: list[int] = []
    for hypothesis in sorted(ranked.hypotheses, key=lambda item: item.rank):
        if not hypothesis.variants or hypothesis.gene_symbol is None:
            left_out.append(hypothesis.rank)
            continue
        kept.append(
            Candidate(
                id=f"h{hypothesis.rank}",
                gene_symbol=hypothesis.gene_symbol,
                variant=hypothesis.variants[0],
                prior=hypothesis.posterior,
                mechanism=mechanisms.get(hypothesis.rank, "unknown"),
            )
        )
    return kept, ranked.nota_mass, left_out
