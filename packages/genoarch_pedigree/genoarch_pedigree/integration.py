"""Composition with the platform packages: CaseSpec in, `StageResult` and provenance events out (task S16-13, the part that needs no other stage).

* `request_from_casespec` builds an S16 request from a `genoarch_schema.CaseSpec` (its pseudonymous `pedigree` members and the calls of one keyed variant).
* `to_stage_result` wraps an S16 output in the platform's `StageResult` envelope (payload XOR abstention, hashes, pins) with
  `genoarch_schema.make_stage_result`.
* `record_provenance` appends the `stage_started` and `stage_succeeded` or `stage_abstained` events to a `genoarch_prov.ProvenanceLog` that the caller owns; the
  time and the run id come from the caller, since neither this package nor the log reads a clock.
Nothing is edited or copied from those packages. Research use only.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Optional

from genoarch_prov import ProvenanceLog
from genoarch_schema import CaseSpec, DeterminismClass, PinRef, StageResult, make_stage_result, sha256_hex

from ._version import __version__
from .abstain import to_stage_abstention
from .model import S16InputError
from .parse import members_to_pedigree
from .write import to_family

STAGE_NAME = "pedigree_segregation"  # package pick: no stage registry names Step 16 yet (UNVERIFIED)
CASESPEC_MODES = {"AD": "AD", "AR": "AR", "XLD": "XL", "XLR": "XL"}  # CaseSpec `MT` and `unknown` have no S16 model
PIN_IDS = {  # resource id and a version label that fits the PinRef pattern, for each pin of S16 section 6 (the spec's labels hold commas and brackets)
    "phenopacket-schema": ("phenopacket-schema", "2.0.0"),
    "clingen-svi-pp1-bs4-pp4 (Biesecker 2024, doi:10.1016/j.ajhg.2023.11.009)": ("clingen-svi-pp1-bs4-pp4", "AJHG 111:24-38"),
    "s04-points-arithmetic": ("s04-points-arithmetic", "prior 0.10 odds 350 at 8 points"),
    "s16-default-penetrance-table": ("s16-default-penetrance-table", "0.1.0"),
}


def request_from_casespec(case: CaseSpec, variant_key: str, *, synthetic: bool, model: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    """An S16 request from a CaseSpec: its pedigree (proband `P`), the calls of the variant with this key, and the inheritance mode when `inheritance_models`
    names exactly one that S16 models (AD, AR, or XLD and XLR as X-linked); otherwise the mode is "unknown" and S16 abstains (MODEL_UNSUPPORTED)
    instead of guessing. `synthetic` must be stated by the caller."""
    entry = next((v for v in case.variants if v.key == variant_key), None)
    if entry is None:
        raise S16InputError("E_VARIANT_KEY", "variant_key")
    if not case.pedigree:
        raise S16InputError("E_NO_FAMILY", "pedigree")
    modes = {CASESPEC_MODES[m] for m in case.inheritance_models if m in CASESPEC_MODES}
    request: dict[str, Any] = {
        "synthetic": synthetic,
        "family": {"format": "phenopacket-family", "body": to_family(members_to_pedigree(case.pedigree, family_id="CASESPEC").pedigree)},
        "proband_id": "P", "candidate": {"variant_id": variant_key, "inheritance": next(iter(modes)) if len(modes) == 1 else "unknown"},
        "genotypes": dict(entry.calls),
    }
    if case.knowledge_asof:
        request["as_of"] = case.knowledge_asof
    if model:
        request["model"] = dict(model)
    return request


def pins_for(output: Mapping[str, Any]) -> list[PinRef]:
    """The output's `resources` as `PinRef` rows (pin ids 1 to n, `date_quality` release)."""
    pins = []
    for number, row in enumerate(output.get("resources", []), 1):
        resource_id, label = PIN_IDS[row["name"]]
        pins.append(PinRef(pin_id=number, resource_id=resource_id, version_label=label, published_at=row["released"], date_quality="release"))
    return pins


def to_stage_result(output: Mapping[str, Any], request: Mapping[str, Any], *, key: Optional[bytes] = None) -> tuple[StageResult, tuple[str, ...]]:
    """The platform envelope for an S16 output, and the notes of what the abstention conversion could not carry. An abstained run is an abstention only
    (the envelope allows a payload or an abstention, never both); a completed or partial run carries the whole output as payload. The determinism class is
    `tolerance`: floating-point results may differ in the last digits between platforms."""
    abstentions = output.get("abstentions") or []
    if abstentions:
        abstention, notes = to_stage_abstention(abstentions[0])
        envelope = make_stage_result(STAGE_NAME, __version__, request, DeterminismClass.TOLERANCE, abstention=abstention, provenance=pins_for(output), key=key)
        return envelope, notes
    return make_stage_result(STAGE_NAME, __version__, request, DeterminismClass.TOLERANCE, payload=dict(output), provenance=pins_for(output), key=key), ()


def record_provenance(log: ProvenanceLog, output: Mapping[str, Any], *, run_id: str, at: str) -> list[dict[str, Any]]:
    """Append the stage events of one run to a provenance log the caller owns. `at` is a UTC time written YYYY-MM-DDTHH:MM:SS[.f]Z. The detail holds
    the verdict, the abstention codes and counts, never an id or a genotype. Returns the two events."""
    activity = f"stage:{STAGE_NAME}@{__version__}"
    started = log.append("stage_started", run_id=run_id, at=at, stage=STAGE_NAME, activity=activity)
    codes = [a["code"] for a in output.get("abstentions", [])]
    detail: dict[str, Any] = {"verdict": output["verdict"], "n_persons": output.get("pedigree", {}).get("n_persons", 0), "research_use_only": True}
    if codes:
        detail["abstention_codes"] = codes
    finished = log.append("stage_abstained" if codes else "stage_succeeded", run_id=run_id, at=at, stage=STAGE_NAME, activity=activity,
                          output_hash=sha256_hex(dict(output)), detail=detail)
    return [started, finished]


__all__ = ["CASESPEC_MODES", "PIN_IDS", "STAGE_NAME", "pins_for", "record_provenance", "request_from_casespec", "to_stage_result"]
