"""Edges into S21 (task B1, spec 2 and 4.1; interface themes TH04 and TH29 of IFC04): adapters from the S09 and S05 outputs to the S21 inputs.

IFC03-A08 (theme TH29) asks for one adapter from the nested S09 names (`mechanism.set`, `modalities.supported`) to the flat names that S21 section 2 writes
(`mechanism_set`, `modalities_supported`); the R12 package could not read a real S09 output (review finding VER16-22). The S09 side is read from the output
of `genoarch_target` (its golden output); the S05 side from `genoarch_reconcile.models_s05.Hypothesis` (field names only). The S08 edge is NOT built: no
output of `genoarch_routing` names a candidate-disease list, so `candidate_from_ranked` takes the fields of spec section 2 directly and is an integration
shim for S08 and for a researcher-supplied identifier.

Gene identity (theme TH04, option a): S05 gives a symbol, S21 wants an Ensembl id. The adapter takes a lookup table that the caller passes in and never
invents an id; a symbol that is not in the table is left out (`genes` is optional in the spec). Disease identifiers outside the closed forms of S21 (ORPHA,
MONDO) are skipped with a typed reason, never rewritten."""

from __future__ import annotations

from typing import Any, Mapping, Optional, Sequence

from genoarch_landscape.models import DiseaseRef, Target

ORIGINS = ("S05", "S08", "user")


class UpstreamShapeError(ValueError):
    """An upstream object lacks a field the adapter reads. `code` is a closed word; the message never repeats a value."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _rank_of(hypothesis: Mapping[str, Any]) -> int:
    """The S05 rank: a positive integer, as in the S05 model. Anything else (text, a float, a boolean, zero, a negative number, a missing key) is the closed
    code `invalid_s05_rank`; the value is never repeated (VER23-019)."""
    rank = hypothesis.get("rank")
    if isinstance(rank, bool) or not isinstance(rank, int) or rank < 1:
        raise UpstreamShapeError("invalid_s05_rank")
    return rank


def s09_flat_block(s09: Mapping[str, Any]) -> dict[str, Any]:
    """The flat `s09` block of the S21 population input from one S09 target output (IFC03-A08)."""
    try:
        return {"decision": s09["decision"], "mechanism_set": list(s09["mechanism"]["set"]), "modalities_supported": list(s09["modalities"]["supported"])}
    except (KeyError, TypeError):
        raise UpstreamShapeError("missing_s09_field") from None


def population_target_from_s09(s09: Mapping[str, Any], variants: Sequence[tuple[str, str]] = ()) -> dict[str, Any]:
    """One S21 `Target` (as plain data) from an S09 target output and the local variants `(id, consequence)` of the case.

    The variants are passed in by the caller and stay local: they are not read from S09. The result is checked against the S21 `Target` model before it is
    returned."""
    try:
        gene, disease = dict(s09["target"]["gene"]), dict(s09["target"]["disease"])
    except (KeyError, TypeError):
        raise UpstreamShapeError("missing_s09_target") from None
    target = {
        "gene": {k: gene[k] for k in ("ensembl", "hgnc", "symbol") if k in gene},
        "disease": {k: disease[k] for k in ("id", "label") if k in disease},
        "s09": s09_flat_block(s09),
        "variants": [{"id": vid, "consequence": consequence} for vid, consequence in variants],
    }
    try:
        Target.model_validate(target)
    except ValueError:  # the pydantic message repeats the failing value (VER16-11): a local variant must not travel in an error
        raise UpstreamShapeError("invalid_s21_target") from None
    return target


def candidate_from_ranked(
    rank: int, disease_id: str, origin: str, label: Optional[str] = None, genes: Sequence[Mapping[str, str]] = (), moi: Optional[str] = None
) -> dict[str, Any]:
    """One candidate of spec section 2: no variant, phenotype or age field exists. The identifier form is checked."""
    if origin not in ORIGINS:
        raise ValueError(f"origin must be one of {ORIGINS}")
    try:
        checked = DiseaseRef.model_validate({"id": disease_id}).id
    except ValueError:  # the pydantic message repeats the failing value (VER16-11)
        raise UpstreamShapeError("unsupported_identifier_form") from None
    disease: dict[str, Any] = {"id": checked}
    if label:
        disease["label"] = label
    candidate: dict[str, Any] = {"rank": rank, "origin": origin, "disease": disease}
    if genes:
        candidate["genes"] = [dict(g) for g in genes]
    if moi:
        candidate["moi"] = moi
    return candidate


def candidates_from_s05(
    hypotheses: Sequence[Mapping[str, Any]], ensembl_by_symbol: Mapping[str, str], max_candidates: int = 3
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Candidate diseases from S05 hypotheses, in S05 rank order, at most `max_candidates` (the S21 default is three).

    Returns (candidates, skipped). Only the rank, the disease identifier and the gene are read: the posterior, the evidence ids and the case variants of a
    hypothesis are not copied. A hypothesis with no disease, or with an identifier that S21 does not accept, is skipped with a closed reason; two
    hypotheses for one disease merge their genes."""
    candidates: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    index: dict[str, dict[str, Any]] = {}
    for rank, hyp in sorted(((_rank_of(h), h) for h in hypotheses), key=lambda pair: pair[0]):
        disease_id = hyp.get("disease_id")
        if not disease_id:
            skipped.append({"rank": rank, "reason": "no_disease_id"})
            continue
        try:
            DiseaseRef.model_validate({"id": disease_id})
        except ValueError:
            skipped.append({"rank": rank, "reason": "unsupported_identifier_form"})
            continue
        symbol = hyp.get("gene_symbol")
        gene = {"ensembl": ensembl_by_symbol[symbol], "symbol": symbol} if symbol and symbol in ensembl_by_symbol else None
        if disease_id in index:
            if gene is not None and gene not in index[disease_id].setdefault("genes", []):
                index[disease_id]["genes"].append(gene)
            continue
        if len(candidates) >= max_candidates:
            skipped.append({"rank": rank, "reason": "beyond_max_candidates"})
            continue
        candidate = candidate_from_ranked(rank, disease_id, "S05", genes=[gene] if gene else ())
        candidates.append(candidate)
        index[disease_id] = candidate
    return candidates, skipped
