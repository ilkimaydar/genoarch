"""S05 task T1: freeze the contract, reconcile it with S01, S03 and S04 (requests R1 and R2), and write the A10 registration as a proposal (request R3).

Built under the default `S05-T1` (S05 section 10 flags the A10 change OWNER): nothing here edits A10, the workflow engine or the shipped schema; the
registration is a text for the owner. The frozen contract is the list of field names and required flags of the S05 models in `genoarch_reconcile`
(the models of S05 section 2) plus the closed vocabularies of that section, with one digest; `check_freeze` reports drift in words, never by repeating a value.

Variant ids follow the interop key form (IFC04 theme TH01, default option a: contig 1 to 22, X, Y or MT, no bare M).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal, Mapping, Optional, Sequence

from genoarch_dag import Placement
from genoarch_interop.variant_key import KEY_PATTERN
from genoarch_reconcile import Gate, Hypothesis, S01Disease, S01Evidence, S03GeneModel, S04Variant, S05Input, S05Output, S05Resources
from genoarch_reconcile import constants as C
from genoarch_reconcile.models_s05 import NextEvidence
from genoarch_schema import AbstentionReason

from ._base import Id, Short, Strict, digest, safe_id
from .defaults import DEFAULT_SETTINGS, ExtSettings, assumed

FROZEN_MODELS: dict[str, Any] = {
    "S05Input": S05Input,
    "S05Output": S05Output,
    "Hypothesis": Hypothesis,
    "Gate": Gate,
    "NextEvidence": NextEvidence,
    "S01Evidence": S01Evidence,
    "S01Disease": S01Disease,
    "S04Variant": S04Variant,
    "S03GeneModel": S03GeneModel,
}
VOCABULARIES: dict[str, tuple[str, ...]] = {  # S05 section 2, as held in genoarch_reconcile.constants
    "mode": C.MODES,
    "withheld_because": C.WITHHELD_BECAUSE,
    "next_evidence_kind": C.S05_NEXT_KINDS,
    "tier": C.TIERS,
    "freq_state": C.FREQ_STATES,
    "moi": C.MOI,
}
FREEZE_FILE = Path(__file__).resolve().parent / "data" / "contract_freeze.json"
S05_REASONS: dict[str, tuple[str, str]] = {  # S05 gate code -> (A10 reason, spec section that says so)
    "below_threshold": ("below_threshold", "S05 section 5"),
    "nota_leads": ("no_evidence_found", "S05 section 5"),
    "calibration_void": ("input_out_of_domain", "S05 section 5"),
    "upstream_abstained": ("upstream_abstained", "S05 section 7"),
}
NEW_REASON = "inseparable_candidates"  # S05 section 2 request R3: A10 "may add" it; no trigger for it is described, so S05 never emits it


def contract_table() -> dict[str, list[list[Any]]]:
    """Model name -> [[field name, required], ...] in declaration order, for the frozen models."""
    return {name: [[field, info.is_required()] for field, info in model.model_fields.items()] for name, model in FROZEN_MODELS.items()}


def freeze_record() -> dict[str, Any]:
    """The contract as it stands: tables, vocabularies, one digest. `signed_off` is always false here; only a person can sign a contract off."""
    body = {"spec": "S05 section 2", "models": contract_table(), "vocabularies": {k: list(v) for k, v in VOCABULARIES.items()}}
    return {**body, "contract_digest": digest(body), "status": "FROZEN_DRAFT", "signed_off": False, "label": "DEFAULT_ASSUMED", "decision_id": "S05-T1"}


def freeze_text() -> str:
    """The frozen record as the text of the shipped file: sorted keys, one space of indent, a final newline."""
    return json.dumps(freeze_record(), indent=1, sort_keys=True) + "\n"


def load_frozen(path: Optional[Path] = None) -> dict[str, Any]:
    """The frozen record shipped with the package (or the file at `path`)."""
    return json.loads((path or FREEZE_FILE).read_text(encoding="utf-8"))


def check_freeze(frozen: Mapping[str, Any]) -> list[str]:
    """Drift between a frozen record and the models now. Each line names a model and what moved; an empty list means the contract is unchanged."""
    now = freeze_record()
    problems: list[str] = []
    for name in sorted(set(frozen["models"]) | set(now["models"])):
        old = {f: r for f, r in frozen["models"].get(name, [])}
        new = {f: r for f, r in now["models"].get(name, [])}
        if name not in frozen["models"] or name not in now["models"]:
            problems.append(f"{name}: model {'added' if name in now['models'] else 'removed'}")
            continue
        for field in sorted(set(old) | set(new)):
            if field not in old:
                problems.append(f"{name}.{field}: field added")
            elif field not in new:
                problems.append(f"{name}.{field}: field removed")
            elif old[field] != new[field]:
                problems.append(f"{name}.{field}: required flag changed")
    for vocab in sorted(set(frozen["vocabularies"]) | set(now["vocabularies"])):
        if frozen["vocabularies"].get(vocab) != now["vocabularies"].get(vocab):
            problems.append(f"vocabulary {vocab}: values changed")
    if not problems and frozen["contract_digest"] != now["contract_digest"]:
        problems.append("contract digest differs although no field changed (order of fields or vocabularies)")
    return problems


# ---------------------------------------------------------------------------------------------------------------- R1, R2
class UpstreamCheck(Strict):
    """One request of S05 section 2 against what an upstream stage sent. `items` hold identifiers or positions, never free text."""

    request: Literal["R1", "R2"]
    status: Literal["MET", "NOT_MET", "NOT_CHECKABLE"]
    detail: Short
    items: list[str] = []


def _merge(disease_id: str, crosswalk: Mapping[str, str]) -> str:
    return crosswalk.get(disease_id, disease_id)


def check_r1(phenotype: Optional[S01Evidence], variants: Optional[Sequence[S04Variant]], resources: S05Resources) -> UpstreamCheck:
    """R1: S01 returns a posterior for every disease of every variant-carrying gene (after the MONDO merge). Whether k_max suffices is UNVERIFIED (S05
    section 2)."""
    if phenotype is None:
        return UpstreamCheck(request="R1", status="NOT_CHECKABLE", detail="No Step 1 evidence was sent (genotype-led run).")
    if not variants:
        return UpstreamCheck(request="R1", status="MET", detail="No variant-carrying gene, so there is no disease to cover.")
    if not resources.gene_disease:
        return UpstreamCheck(request="R1", status="NOT_CHECKABLE", detail="No gene-to-disease table was supplied, so coverage cannot be checked.")
    genes = {v.gene for v in variants}
    have = {_merge(d.id, resources.mondo_crosswalk) for d in phenotype.diseases}
    missing = sorted(
        {
            f"{safe_id(link.gene)}|{safe_id(_merge(link.disease_id, resources.mondo_crosswalk))}"
            for link in resources.gene_disease
            if link.gene in genes and _merge(link.disease_id, resources.mondo_crosswalk) not in have
        }
    )
    if missing:
        return UpstreamCheck(request="R1", status="NOT_MET", detail="Step 1 sent no posterior for these gene and disease pairs.", items=missing)
    return UpstreamCheck(request="R1", status="MET", detail="Every disease of every variant-carrying gene has a Step 1 posterior.")


def check_r2(variant_ids: Sequence[str], variant_genes: Sequence[str], gene_moi: Mapping[str, Sequence[str]]) -> UpstreamCheck:
    """R2: S04 exposes gene-level `moi`, and variant ids are chrom-pos-ref-alt keys in the interop form (TH01), MT included."""
    bad_ids = [f"variants[{i}]" for i, v in enumerate(variant_ids) if not KEY_PATTERN.fullmatch(v)]
    no_moi = sorted({safe_id(g) for g in variant_genes if not gene_moi.get(g)})
    items = [f"id_not_a_key:{p}" for p in bad_ids] + [f"no_moi:{g}" for g in no_moi]
    if items:
        return UpstreamCheck(
            request="R2", status="NOT_MET", detail="Some variant ids are not interop keys or some genes have no mode of inheritance.", items=items
        )
    return UpstreamCheck(request="R2", status="MET", detail="Variant ids are interop keys and every variant gene has a mode of inheritance.")


# ---------------------------------------------------------------------------------------------------------------- R3
class StageProposal(Strict):
    stage_id: Id
    spec_placement: str
    dag_placement: Optional[str]
    credits: int
    external_calls: int
    inputs: list[str]


class A10Registration(Strict):
    """The stage registration S05 asks A10 for (section 2, request R3), as a proposal. `status` is PROPOSED: only the owner applies it."""

    stage: StageProposal
    reasons: dict[str, str]
    proposed_new_reasons: list[str]
    carry_forward_departure: Short
    conflicts: list[str]
    status: Literal["PROPOSED"] = "PROPOSED"
    default_assumed: list[dict[str, Any]]
    research_use_only: Literal[True] = True


def a10_registration(settings: ExtSettings = DEFAULT_SETTINGS) -> A10Registration:
    """Registry entry `reconcile` (t1_cpu, fixed cost 0, no external calls, inputs the S01, S03 and S04 outputs), the reason table, and the open conflicts."""
    known_reasons = {r.value for r in AbstentionReason}
    dag_placements = {p.value for p in Placement}
    conflicts: list[str] = []
    if "t1_cpu" not in dag_placements:
        conflicts.append("PLACEMENT_T1_CPU_NOT_IN_DAG_ENUM")
    conflicts += [f"REASON_NOT_IN_SCHEMA_ENUM:{code}" for code, (reason, _) in sorted(S05_REASONS.items()) if reason not in known_reasons]
    reasons = {code: reason for code, (reason, _) in S05_REASONS.items()}
    proposed = [NEW_REASON] if settings.propose_inseparable_reason else []
    if NEW_REASON not in known_reasons and proposed:
        conflicts.append(f"REASON_NOT_IN_SCHEMA_ENUM:{NEW_REASON}")
    stage = StageProposal(
        stage_id="reconcile",
        spec_placement="t1_cpu",
        dag_placement="t1_api" if "t1_cpu" not in dag_placements else "t1_cpu",
        credits=0,
        external_calls=0,
        inputs=["S01 output", "S03 output", "S04 output"],
    )
    return A10Registration(
        stage=stage,
        reasons=reasons,
        proposed_new_reasons=proposed,
        carry_forward_departure=(
            "S05 section 7: carry_forward departs from A10 section 9.8 (downstream stages run on an abstained case); needs the owner's sign-off."
        ),
        conflicts=sorted(conflicts),
        default_assumed=assumed("S05-T1", settings),
    )


def registration_text(reg: A10Registration) -> str:
    """The registration as plain lines for PATCH_NOTES, so the owner can read and apply it."""
    lines = [
        f"stage {reg.stage.stage_id}: placement {reg.stage.spec_placement} (spec), {reg.stage.dag_placement} (engine); credits {reg.stage.credits}; "
        f"external calls {reg.stage.external_calls}",
        "inputs: " + ", ".join(reg.stage.inputs),
    ]
    lines += [f"reason {code} -> {reason}" for code, reason in sorted(reg.reasons.items())]
    lines += [f"proposed new reason: {r}" for r in reg.proposed_new_reasons]
    lines += [f"conflict: {c}" for c in reg.conflicts]
    lines.append(reg.carry_forward_departure)
    lines.append(f"status {reg.status}")
    return "\n".join(lines)


__all__ = [
    "A10Registration",
    "FROZEN_MODELS",
    "NEW_REASON",
    "S05_REASONS",
    "StageProposal",
    "UpstreamCheck",
    "VOCABULARIES",
    "a10_registration",
    "check_freeze",
    "check_r1",
    "check_r2",
    "contract_table",
    "freeze_record",
    "freeze_text",
    "load_frozen",
    "registration_text",
]
