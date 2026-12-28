"""S04 and S03 outputs as the input of S05 (IFC01-S05PCAL, -S05NEST, -S05VUS, -S05GENEMOI, -S05STEP1PKG, -S05CALRUN; IFC04 themes TH19 and TH06).

S04 nests its call and probability and sends `p_calibrated` as an object; S05 reads flat `tier`, `p_bayes` and a bare `p_calibrated`, and takes the
frequency state and the ClinVar stars from S03 by variant id. `flatten_variants` makes the join and lists every variant it could not carry with the reason.
`build_s05_input` validates the result with the S05 model itself. With no Step 1 evidence S05 runs genotype-led: the Step 1 package ships no ranking or run
id, and none is invented.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_reconcile import adapters as _s05_adapters
from genoarch_reconcile.models_s05 import S01Evidence, S05Input

from .errors import HandoffRefused
from .feeds import permit_gate
from .ids import s05_id_gate
from .settings import DEFAULT_PERMIT_POLICY, PermitPolicy
from .vocab import as_of_date, moi_for_s05

FREQ_STATES = ("COMMON", "RARE_RESOLVED", "UNRESOLVED_ANCESTRY", "UNRESOLVED_SPARSE")
_ROW_KEYS = ("id", "gene", "tier", "p_bayes", "p_calibrated", "freq_state", "clinvar_stars", "vus_resolution")


@dataclass(frozen=True)
class S05Variants:
    """`variants` are the flat rows S05 reads; `held` lists (variant id, reason) for each variant not carried; `notes` are words for the whole list."""

    variants: tuple[dict[str, Any], ...]
    held: tuple[tuple[str, str], ...]
    notes: tuple[str, ...]


def _prob(value: Any) -> Optional[float]:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and 0.0 <= value <= 1.0 else None


def flatten_variants(s04_output: Mapping[str, Any], s03_output: Mapping[str, Any]) -> S05Variants:
    """The flat `variants` of S05 from an S04 output and the S03 output it read.

    * `tier` is `call.tier` (None when S04 issued none); `p_bayes` is `probability.p_bayes`; `p_calibrated` is the `value` of the object, or None.
    * `freq_state` and `clinvar_stars` come from the S03 record with the same id.
    * `vus_resolution` rows are passed as they are; S04 counts a gain per cost where S05 names an information gain in bits, so the batch carries the note
      `VUS_GAIN_UNIT_DIFFERS` and no number is converted.
    * a variant is held when its id is not an S05 id (`S05_PATTERN_REFUSES_MT`, `ID_FORM_UNKNOWN`), when `p_bayes` is missing (`P_BAYES_MISSING`; nothing is
      put in its place), or when S03 gave no frequency state (`FREQ_STATE_MISSING`).
    """
    rows = s04_output.get("variants") if isinstance(s04_output, Mapping) else None
    if not isinstance(rows, list):
        raise HandoffRefused("S05_ROW_INVALID")
    s03 = {v["id"]: v for v in (s03_output.get("variants") or []) if isinstance(v, Mapping) and isinstance(v.get("id"), str)}
    gate = s05_id_gate([v.get("id") for v in rows if isinstance(v, Mapping) and isinstance(v.get("id"), str)])
    refused = dict(gate.held)
    out: list[dict[str, Any]] = []
    held: list[tuple[str, str]] = []
    notes: set[str] = set()
    for v in rows:
        vid = v.get("id") if isinstance(v, Mapping) else None
        if not isinstance(vid, str):
            raise HandoffRefused("S05_ROW_INVALID")
        if vid in refused:
            held.append((vid, refused[vid]))
            continue
        probability = v.get("probability") if isinstance(v.get("probability"), Mapping) else {}
        p_bayes = _prob(probability.get("p_bayes"))
        calibrated = probability.get("p_calibrated")
        p_cal = _prob(calibrated.get("value")) if isinstance(calibrated, Mapping) else _prob(calibrated)
        record = s03.get(vid, {})
        state = (record.get("freq") or {}).get("state") if isinstance(record.get("freq"), Mapping) else None
        if p_bayes is None:
            held.append((vid, "P_BAYES_MISSING"))
            continue
        if state not in FREQ_STATES:
            held.append((vid, "FREQ_STATE_MISSING"))
            continue
        stars = (record.get("clinvar") or {}).get("stars") if isinstance(record.get("clinvar"), Mapping) else None
        resolution = [dict(row) for row in v.get("vus_resolution") or [] if isinstance(row, Mapping)]
        if resolution:
            notes.add("VUS_GAIN_UNIT_DIFFERS")
        call = v.get("call") if isinstance(v.get("call"), Mapping) else {}
        out.append({
            "id": vid, "gene": v.get("gene"), "tier": call.get("tier"), "p_bayes": p_bayes, "p_calibrated": p_cal, "freq_state": state,
            "clinvar_stars": stars if isinstance(stars, int) and not isinstance(stars, bool) else None, "vus_resolution": resolution,
        })
    return S05Variants(tuple(out), tuple(held), tuple(sorted(notes)))


def s05_models(s03_output: Mapping[str, Any], carried: Sequence[str]) -> tuple[dict[str, list[dict[str, Any]]], tuple[tuple[str, str], ...]]:
    """The S03 `models` as S05's `GeneModel` rows (`gene`, `variants`, `phase`; the S03 `flags` are not in S05's model). An entry whose variants are not all in
    `carried` is held whole, listed as (family, `MODEL_ENTRY_HELD`): half of a compound-heterozygous pair would read as a pair."""
    keep = set(carried)
    out: dict[str, list[dict[str, Any]]] = {}
    held: list[tuple[str, str]] = []
    for family, entries in sorted((s03_output.get("models") or {}).items()):
        for entry in entries or []:
            ids = list(entry.get("variants") or []) if isinstance(entry, Mapping) else []
            if not ids or not set(ids) <= keep or not isinstance(entry.get("gene"), str):
                held.append((family, "MODEL_ENTRY_HELD"))
                continue
            out.setdefault(family, []).append({"gene": entry["gene"], "variants": ids, "phase": entry.get("phase")})
    return out, tuple(held)


def gene_moi_for_s05(gene_context: Optional[Mapping[str, Mapping[str, Any]]]) -> dict[str, list[str]]:
    """S05's `gene_moi` (gene to a list of words) from the S04 `gene_context` (gene to `{moi: one word}`). An unknown or missing word is left out, a bare `XL`
    is refused (`MOI_X_LINKED_AMBIGUOUS`): the gene then has no stated inheritance for S05 (IFC01-S05GENEMOI, -S05MOIUNK)."""
    out: dict[str, list[str]] = {}
    for gene, context in sorted((gene_context or {}).items()):
        word = moi_for_s05(context.get("moi")) if isinstance(context, Mapping) and context.get("moi") is not None else None
        if word is not None:
            out[gene] = [word]
    return out


@dataclass(frozen=True)
class PhenotypeInput:
    """`evidence` is the S05 phenotype input or None; `mode` says which of S05's two ways in applies; `missing` names what Step 1 did not give."""

    evidence: Optional[S01Evidence]
    mode: str
    missing: tuple[str, ...]


def phenotype_input(
    step1: Any, *, ontology_release: Optional[str] = None, annotation_release: Optional[str] = None, calibration_run_id: Optional[str] = None,
    no_known_gene_mass: Optional[float] = None, open_world_p: Optional[float] = None, names: Optional[Mapping[str, str]] = None,
) -> PhenotypeInput:
    """S05's phenotype input from a Step 1 result (IFC01-S05STEP1PKG, -S05CALRUN; option (a) of TH19).

    The shipped `Step1Result` has `s1a`, `s1b` and `s1d` only, with no ranking and no run id. When anything S05 reads is missing the answer is `evidence=None`
    and `mode="genotype_led"` with the list of what is missing; a run id, a release or a mass is never made up. When everything is there the existing
    `genoarch_reconcile.adapters.s01_evidence_from_step1` does the conversion.
    """
    ranking, s1d = getattr(step1, "s1c", None), getattr(step1, "s1d", None)
    facts = {
        "s1c": ranking, "s1d": s1d, "ontology_release": ontology_release, "annotation_release": annotation_release, "calibration_run_id": calibration_run_id,
        "no_known_gene_mass": no_known_gene_mass,
    }
    missing = tuple(name for name, value in facts.items() if value is None)
    if missing:
        return PhenotypeInput(None, "genotype_led", missing)
    evidence = _s05_adapters.s01_evidence_from_step1(
        ranking, s1d, names=names, ontology_release=ontology_release, annotation_release=annotation_release, calibration_run_id=calibration_run_id,
        no_known_gene_mass=no_known_gene_mass, open_world_p=open_world_p,
    )
    return PhenotypeInput(evidence, "phenotype_and_genotype", ())


@dataclass(frozen=True)
class S05Build:
    """The validated S05 input and what was left out on the way; `default_assumed` names the permit pick (TH17) behind `dropped_families` when the gate ran."""

    input: S05Input
    held_variants: tuple[tuple[str, str], ...]
    held_models: tuple[tuple[str, str], ...]
    dropped_families: tuple[tuple[str, str], ...]
    notes: tuple[str, ...]
    default_assumed: tuple[str, ...] = ()


def build_s05_input(
    *, case_id: str, knowledge_asof: Any, s04_output: Mapping[str, Any], s03_output: Mapping[str, Any], phenotype: Optional[S01Evidence] = None,
    gene_context: Optional[Mapping[str, Mapping[str, Any]]] = None, permits: Any = None, policy: PermitPolicy = DEFAULT_PERMIT_POLICY,
    alpha: Optional[float] = None,
) -> S05Build:
    """One call from the S04 and S03 outputs to a validated `S05Input`. The permit gate runs only when `permits` is given. S05's own model validates the result;
    a validation failure is a `HandoffRefused("S05_ROW_INVALID")` that names no value."""
    flat = flatten_variants(s04_output, s03_output)
    models, held_models = s05_models(s03_output, [row["id"] for row in flat.variants])
    dropped: tuple[tuple[str, str], ...] = ()
    labels: tuple[str, ...] = ()
    notes = set(flat.notes)
    if permits is not None:
        gated = permit_gate(models, permits, policy)
        models, dropped, labels = gated.models, gated.dropped, gated.default_assumed
        notes |= set(gated.notes)
    raw: dict[str, Any] = {
        "case_id": case_id, "knowledge_asof": as_of_date(knowledge_asof), "phenotype": phenotype.model_dump() if phenotype is not None else None,
        "variants": list(flat.variants), "models": models, "gene_moi": gene_moi_for_s05(gene_context),
    }
    if alpha is not None:
        raw["alpha"] = alpha
    try:
        s05 = S05Input.model_validate(raw)
    except ValueError as error:
        raise HandoffRefused("S05_ROW_INVALID", cause=type(error).__name__) from None
    return S05Build(s05, flat.held, held_models, dropped, tuple(sorted(notes)), labels)


__all__ = [
    "FREQ_STATES", "PhenotypeInput", "S05Build", "S05Variants", "build_s05_input", "flatten_variants", "gene_moi_for_s05", "phenotype_input", "s05_models",
]
