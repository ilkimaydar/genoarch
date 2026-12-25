"""S05 to S09 (IFC03 rows 2 to 7; sketches A01 and A02): a reconciled hypothesis becomes one S09 target.

S05 gives a gene symbol, a disease id that may be absent, variant ids and a gene to mode-of-inheritance list. S09 wants an Ensembl id, a disease id
from MONDO, ORPHA or EFO, one mode of inheritance, variants with a consequence, and the case date. The adapter fills what the tables and annotations
passed in hold, and refuses where it would have to guess. It never invents a disease id (IF02-031) or a consequence.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Mapping, Optional, Sequence

from genoarch_reconcile import Gate, Hypothesis
from genoarch_target.models import Target, Upstream, Variant
from pydantic import BaseModel, ConfigDict, ValidationError

from .errors import refuse
from .ids import DISEASE_ID, GeneIdentity, GeneTables, resolve_gene
from .settings import Settings
from .vocab import S09_DISEASE_PREFIXES, S09_MOI


class TargetHandoff(BaseModel):
    """The S09 target, the as-of date to pass to S09 under its own name, and what the adapter noted along the way."""

    model_config = ConfigDict(extra="forbid", frozen=True, arbitrary_types_allowed=True)

    target: Target
    identity: GeneIdentity
    as_of: str
    notes: tuple[str, ...] = ()
    default_assumed: tuple[str, ...] = ()


def listed_modes(gene_moi: Mapping[str, Sequence[str]], symbol: str) -> list[str]:
    """The distinct modes listed for the gene, first seen first; equal duplicates count once and a word outside the five words of S09 is refused (VER18-025)."""
    words = list(gene_moi.get(symbol, ()))
    if any(word not in S09_MOI for word in words):
        raise refuse("HO_BAD_SHAPE", "the modes of inheritance listed for the gene hold a word outside the five that S09 reads", rows=("IFC03-L003",))
    return list(dict.fromkeys(words))


def collapse_moi(gene_moi: Mapping[str, Sequence[str]], symbol: str, settings: Settings) -> str:
    """One S09 mode of inheritance: the single listed value, `unknown` when none is listed, and `unknown` or a refusal when several different ones are."""
    listed = listed_modes(gene_moi, symbol)
    if len(listed) == 1:
        return listed[0]
    if len(listed) > 1 and settings.moi_when_several == "refuse":
        raise refuse(
            "HO_MOI_AMBIGUOUS", f"{len(listed)} modes of inheritance listed for the gene", rows=("IFC03-L003",), resolves_with=("provide_mode_of_inheritance",)
        )
    return "unknown"


def hypothesis_to_target(
    hypothesis: Hypothesis,
    *,
    case_date: date,
    tables: GeneTables,
    gene_moi: Mapping[str, Sequence[str]],
    variant_annotations: Mapping[str, Mapping[str, Any]],
    gate: Optional[Gate] = None,
    affected_tissues: Sequence[str] = (),
    upstream: Optional[Upstream] = None,
    cds_length_nt: Optional[int] = None,
    settings: Settings = Settings(),
) -> TargetHandoff:
    """Convert one S05 hypothesis to an S09 `Target`. Raises `HandoffRefused` for a missing disease, an unmapped gene or an unannotated variant."""
    assumed: list[str] = []
    notes: list[str] = []
    if gate is not None and not gate.answered:
        if settings.s05_withheld == "refuse":
            raise refuse("HO_S05_WITHHELD", f"S05 withheld its answer ({gate.withheld_because})", rows=("IFC03-L007",))
        notes.append(f"S05 gate withheld its answer ({gate.withheld_because}); the hypothesis is passed on as a hypothesis, not as an assertion")
        assumed += settings.labels("s05_withheld")
    if hypothesis.disease_id is None:
        raise refuse(
            "HO_DISEASE_ABSENT",
            "the hypothesis has no disease id; S09 needs one and none is invented",
            rows=("IFC03-L004", "IF02-031"),
            resolves_with=("provide_disease_id",),
        )
    prefix = hypothesis.disease_id.split(":", 1)[0]
    if prefix not in S09_DISEASE_PREFIXES or not DISEASE_ID.match(hypothesis.disease_id):
        raise refuse("HO_DISEASE_OUT_OF_DOMAIN", f"disease id prefix {prefix} is not accepted by S09", rows=("IFC03-L004",), stage_code="input_out_of_domain")
    if not hypothesis.gene_symbol:
        raise refuse("HO_GENE_UNMAPPED", "the hypothesis names no gene", rows=("IFC03-L002",), stage_code="AMBIGUOUS_GENE_MAPPING")
    identity = resolve_gene(symbol=hypothesis.gene_symbol, tables=tables)
    variants = []
    for variant_id in hypothesis.variants:
        annotation = variant_annotations.get(variant_id)
        if annotation is None:
            raise refuse(
                "HO_VARIANT_ANNOTATION_MISSING",
                "a variant of the hypothesis has no annotation row",
                rows=("IFC03-L005",),
                resolves_with=("provide_variant_annotation",),
            )
        try:
            variants.append(Variant(id=variant_id, **dict(annotation)))
        except (ValidationError, TypeError) as exc:
            raise refuse("HO_BAD_SHAPE", f"variant annotation rejected by S09: {type(exc).__name__}", rows=("IFC03-L005",)) from exc
    moi = collapse_moi(gene_moi, hypothesis.gene_symbol, settings)
    if len(listed_modes(gene_moi, hypothesis.gene_symbol)) > 1:
        assumed += settings.labels("moi_when_several")
    try:
        target = Target(
            gene={"ensembl": identity.ensembl, "hgnc": identity.hgnc, "symbol": identity.symbol},
            disease={"id": hypothesis.disease_id},
            moi=moi,
            variants=variants,
            affected_tissues=list(affected_tissues),
            upstream=upstream,
            cds_length_nt=cds_length_nt,
        )
    except ValidationError as exc:
        raise refuse("HO_BAD_SHAPE", f"S09 rejected the target: {type(exc).__name__}", rows=("IFC03-L002",)) from exc
    return TargetHandoff(target=target, identity=identity, as_of=case_date.isoformat(), notes=tuple(notes), default_assumed=tuple(assumed))
