"""Integration shims: small local models for the stages that feed S06 (S01, S03) and the stages that read it (S04, S05), because none of those has a
package yet.

Each shim follows the specification of the named stage and nothing more; replace it with an import when that stage's package exists.
  * S01Candidate: S01's posterior for one gene (S06 section 2 says the prior is "S01 posterior, passed through, never multiplied in").
  * S03Variant: one entry of S03's `variants` list; S03 section 2 gives `vep.consequence`; the distance to a junction (`splice_dist`) is not named in the
    S03 text read for this work (UNVERIFIED), so the shim takes it as an optional field.
  * ConsumerView: what a reader of Step 6 may use. No field of S04 or S05 (section 2 of either) reads S06 today: S05's input joins Step 1 with Step 4 only, and
    S04's `gene_context.mechanism` (LoF, GoF, DN) is a different thing from an S06 verdict. The view is therefore a proposal for the integration step.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Optional

from .models import Candidate, Gene, S06Output, StrictModel, Symbol, Unit, VariantIn


class S01Candidate(StrictModel):
    """Integration shim for S01: one candidate gene with its posterior."""

    gene: Gene
    posterior: Optional[Unit] = None


class S03Variant(StrictModel):
    """Integration shim for S03: one variant of one gene with its consequence (and, when S03 gives it, the distance to the nearest junction)."""

    id: str
    gene: Symbol
    consequence: str
    mane_select: Optional[bool] = None
    splice_dist: Optional[int] = None


def build_candidates(s01: Sequence[S01Candidate], s03: Sequence[S03Variant]) -> tuple[Candidate, ...]:
    """Join the two shims into S06 candidates: variants go to the gene of the same symbol; a variant of an unlisted gene is refused."""
    symbols = {c.gene.symbol for c in s01}
    stray = sorted({v.gene for v in s03} - symbols)
    if stray:
        raise ValueError(f"variants for genes that are not candidates: {', '.join(stray)}")
    out = []
    for cand in s01:
        variants = tuple(VariantIn(id=v.id, consequence=v.consequence, splice_dist=v.splice_dist) for v in s03 if v.gene == cand.gene.symbol)
        out.append(Candidate(gene=cand.gene, prior=cand.posterior, variants=variants))
    return tuple(out)


def consumer_view(output: S06Output) -> dict[str, Any]:
    """The view a downstream stage may read: per gene the verdict, the LLR with its interval, one LLR per family, the abstention codes and the evidence keys.

    Persisted values only: an item with `persisted` false carries no value. Counted and uncounted evidence are told apart by the family LLR (null
    means not counted).
    """
    genes = []
    for verdict in output.verdicts:
        genes.append(
            {
                "gene": verdict.gene,
                "verdict": verdict.verdict,
                "llr": verdict.llr,
                "llr_ci80": list(verdict.llr_ci80) if verdict.llr_ci80 else None,
                "family_llr": {f.name: f.llr for f in verdict.families},
                "abstention_codes": [a.code for a in verdict.abstentions],
                "evidence": [{"source": e.source, "version": e.version, "key": e.key, "value": e.value} for f in verdict.families for e in f.evidence],
            }
        )
    return {"stage": "mechanism_context", "notice": output.notice, "risk_ledger": output.risk_ledger.model_dump(mode="json"), "genes": genes}
