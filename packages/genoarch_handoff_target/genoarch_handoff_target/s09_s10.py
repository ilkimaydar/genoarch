"""S09 and S10 (IFC03 rows 13 to 18 and 27 to 28; sketches A04, A20 and A22): the structure step in front of the target step.

S09 reads structure counts while S10 reads the gene from S09: two opposite edges, which the planner of genoarch_dag turns into a CycleError.
This module picks one direction (theme TH16 option a): S10 runs first from case input, then S09 receives only counts. S10 needs a UniProt id,
which no stage supplies, so it comes from the gene identity block (ids.py). The counts are a lower bound: S10 returns one record, not a list (VER16-20).
"""

from __future__ import annotations

from datetime import date
from typing import Any, Iterable, Sequence

from genoarch_structure import S10Input, S10Output
from genoarch_structure.contract import ResidueQuery
from genoarch_structure.contract import Target as S10Target
from genoarch_target.models import StructureIn, Upstream
from genoarch_target.models import Target as S09Target

from .errors import refuse
from .ids import GeneIdentity
from .vocab import S10_TAINT_TO_MODELS

# The order of the two stages once the cycle is broken: S10 from case input, then S09 reads the counts (IFC03-A20, TH16).
S10_BEFORE_S09: tuple[str, str] = ("S10", "S09")

_EXPERIMENTAL_TIERS = ("E1", "E2")
_PREDICTED_TIERS = ("M", "P")


def s10_input(case_id: str, case_date: date, identity: GeneIdentity, residues: Iterable[ResidueQuery] = (), *, alpha: float = 0.1) -> S10Input:
    """The S10 input for one gene. Refuses when the identity block has no UniProt id: S10 never maps ids itself."""
    if not identity.uniprot:
        raise refuse(
            "HO_UNIPROT_MISSING", "the gene identity block has no UniProt id", rows=("IFC03-L013", "IFC03-L014"), resolves_with=("provide_gene_mapping",)
        )
    return S10Input(case_id=case_id, knowledge_asof=case_date, alpha=alpha, target=S10Target(uniprot=identity.uniprot), residues=list(residues))


def structure_counts(output: S10Output) -> StructureIn:
    """What S09 reads from S10: `n_experimental` and `n_predicted`, as a lower bound (one record is counted, never a list).

    An experimental entry (E1, E2) counts one experimental structure; a model (M, P) counts one predicted structure; a user upload (U) counts as
    neither and leaves both unknown. No record and the stop `no_structure` is a count of zero in the sources asked; any other stop without a
    record leaves both counts unknown (`None`), which S09 reads as not assessed rather than as absent.
    """
    record = output.structure
    if record is None:
        if output.gate.detail_code == "no_structure":
            return StructureIn(n_experimental=0, n_predicted=0)
        return StructureIn(n_experimental=None, n_predicted=None)
    if record.tier in _EXPERIMENTAL_TIERS:
        return StructureIn(n_experimental=1, n_predicted=0)
    if record.tier in _PREDICTED_TIERS:
        return StructureIn(n_experimental=0, n_predicted=1)
    return StructureIn(n_experimental=None, n_predicted=None)


def with_structure_counts(target: S09Target, output: S10Output) -> S09Target:
    """A copy of the S09 target whose `upstream.s10_structure` holds the counts from S10; every other field is kept."""
    upstream = (target.upstream or Upstream()).model_copy(update={"s10_structure": structure_counts(output)})
    return target.model_copy(update={"upstream": upstream})


def tag_payload(output: S10Output, case_id: str, identity: GeneIdentity) -> dict[str, Any]:
    """The S10 output as a dictionary with the case id and the gene echoed (S10 emits neither; S09 and S15 read them from the payload)."""
    payload = output.model_dump(mode="json")
    payload["case_id"] = case_id
    payload["gene"] = identity.model_dump(mode="json", exclude_none=True)
    return payload


def taint_for_s11(use_restrictions: Sequence[str]) -> list[str]:
    """S10 use-restriction tokens in the vocabulary of genoarch_models (`no_docking_feed`, `no_clinical`). An unknown token is refused, not passed on."""
    mapped = []
    for token in use_restrictions:
        if token not in S10_TAINT_TO_MODELS:
            raise refuse("HO_BAD_SHAPE", "an S10 use-restriction token has no entry in the vocabulary table", rows=("IFC03-L027", "IFC03-L028"))
        mapped.append(S10_TAINT_TO_MODELS[token])
    return mapped


__all__ = ["S10_BEFORE_S09", "s10_input", "structure_counts", "tag_payload", "taint_for_s11", "with_structure_counts"]
