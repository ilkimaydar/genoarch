"""S03 to S04: the three frequency flags, COMMON variants, the S04 variant list and the S04 input (IFC01-S04FLAGS, IFC01-S04COMMON; IFC04 theme TH18,
amendment AM10).

S04 reads `freq{state, pm2_eligible, ba1_candidate, bs1_candidate}` (S04 section 2) and S03 section 4.2 promises the flags, but the shipped S03 output
carries `pm2_eligible` on the variant, no BA1 or BS1 flag, and lists COMMON variants as removed. The functions here build the block S04 reads from what
S03 states; absence of frequency data is never read as rare (S04 section 7: not evaluated, never assumed).
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_evidence.models import S04Input
from genoarch_interop import is_canonical_key
from pydantic import ValidationError

from .errors import HandoffRefused
from .settings import DEFAULT_FREQUENCY_POLICY, FrequencyFlagPolicy, assumed_label

FREQ_STATES = ("COMMON", "RARE_RESOLVED", "UNRESOLVED_ANCESTRY", "UNRESOLVED_SPARSE")
PIN_FLAG = "frequency_conflict"  # S03 section 4.2 pin rule; the flag name as the shipped S03 writes it
_VEP_KEYS = ("gene", "mane_select", "consequence", "impact", "hgvsc", "hgvsp")
_CLINVAR_KEYS = ("vcv", "class", "review_status", "stars", "last_evaluated", "pinned")
COMMON_ONLY_REASON = "common_in_patient_group"  # the S03 exclusion reason that removal on frequency alone writes


def _max_lb95(freq: Mapping[str, Any]) -> Optional[float]:
    groups = freq.get("groups")
    values = []
    if isinstance(groups, Mapping):
        values = [g.get("lb95") for g in groups.values() if isinstance(g, Mapping) and isinstance(g.get("lb95"), (int, float))]
    return max(values) if values else None


def frequency_flags(variant: Mapping[str, Any], policy: FrequencyFlagPolicy = DEFAULT_FREQUENCY_POLICY) -> Optional[dict[str, Any]]:
    """The `freq` block S04 reads for one S03 variant record, or None when S03 gave no frequency state (then S04 evaluates nothing from frequency).

    * `pm2_eligible`: True only for RARE_RESOLVED, and only when S03's own variant-level flag does not say False (S03 4.2).
    * COMMON: one of `bs1_candidate` or `ba1_candidate` is set by `policy` (decision TH18, DEFAULT_ASSUMED); none for a pinned variant.
    * every other state: all three flags False.
    """
    freq = variant.get("freq") if isinstance(variant, Mapping) else None
    state = freq.get("state") if isinstance(freq, Mapping) else None
    if state is None:
        return None
    if state not in FREQ_STATES:
        raise HandoffRefused("S03_VARIANT_INVALID", cause="freq.state")
    pm2 = state == "RARE_RESOLVED" and variant.get("pm2_eligible", True) is not False
    ba1 = bs1 = False
    if state == "COMMON" and PIN_FLAG not in (variant.get("flags") or []) and policy.common_candidate != "none":
        lb = _max_lb95(freq)
        if policy.ba1_floor_lb95 is not None and lb is not None and lb >= policy.ba1_floor_lb95:
            ba1 = True
        else:
            ba1, bs1 = policy.common_candidate == "ba1", policy.common_candidate == "bs1"
    return {"state": state, "pm2_eligible": pm2, "ba1_candidate": ba1, "bs1_candidate": bs1}


@dataclass(frozen=True)
class S04Variants:
    """`variants` are the S04 records; `withheld` lists each S03 variant that was not passed on with its reason (id, reason): nothing disappears silently;
    `default_assumed` names the pick behind the flags and the kept COMMON variants (TH18, label DEFAULT_ASSUMED; finding VER18-010)."""

    variants: tuple[dict[str, Any], ...]
    withheld: tuple[tuple[str, str], ...]
    notes: tuple[str, ...]
    default_assumed: tuple[str, ...] = ()


def _s04_record(variant: Mapping[str, Any], freq_block: Optional[dict[str, Any]], scores: Optional[Mapping[str, float]]) -> Optional[dict[str, Any]]:
    vep = variant.get("vep")
    if not isinstance(vep, Mapping) or not vep.get("gene") or not vep.get("consequence"):
        return None
    clinvar = variant.get("clinvar")
    return {
        "id": variant["id"],
        "vep": {key: vep[key] for key in _VEP_KEYS if vep.get(key) is not None},
        "freq": freq_block,
        "clinvar": {key: clinvar[key] for key in _CLINVAR_KEYS if key in clinvar} if isinstance(clinvar, Mapping) else None,
        "scores": dict(scores or {}),
    }


def s04_variants(
    s03_output: Mapping[str, Any], *, policy: FrequencyFlagPolicy = DEFAULT_FREQUENCY_POLICY, scores: Optional[Mapping[str, Mapping[str, float]]] = None,
) -> S04Variants:
    """The variant list S04 reads, from an S03 output.

    A shortlisted or retained variant goes on. A COMMON variant that S03 removed on frequency alone goes on too, with its flag, when `policy.include_common`
    (AM10, DEFAULT_ASSUMED); one removed for any other reason (quality gate, not carried, out of domain) is withheld with S03's own reason code. A record
    whose id is not a canonical key or whose `vep` block lacks gene or consequence is withheld with the code `ID_NOT_A_KEY` or `VEP_INCOMPLETE`.
    """
    kept: list[dict[str, Any]] = []
    withheld: list[tuple[str, str]] = []
    notes: list[str] = []
    for variant in s03_output.get("variants") or []:
        vid = variant.get("id") if isinstance(variant, Mapping) else None
        if not is_canonical_key(vid):
            withheld.append((str(vid), "ID_NOT_A_KEY"))
            continue
        fate = variant.get("fate") or {}
        status, reasons = fate.get("status"), list(fate.get("reason_codes") or [])
        block = frequency_flags(variant, policy)
        if status == "excluded":
            if not (policy.include_common and block is not None and block["state"] == "COMMON" and reasons == [COMMON_ONLY_REASON]):
                withheld.append((vid, ",".join(reasons) or "EXCLUDED"))
                continue
            notes.append("COMMON_VARIANT_KEPT_FOR_S04")
        record = _s04_record(variant, block, (scores or {}).get(vid))
        if record is None:
            withheld.append((vid, "VEP_INCOMPLETE"))
            continue
        kept.append(record)
    return S04Variants(tuple(kept), tuple(withheld), tuple(sorted(set(notes))), (assumed_label(policy),))


def build_s04_input(
    s03_output: Mapping[str, Any], *, case_id: str, build: str, as_of: Optional[str] = None, gene_context: Optional[Mapping[str, Mapping[str, Any]]] = None,
    scores: Optional[Mapping[str, Mapping[str, float]]] = None, user_evidence: Sequence[Any] = (), params: Optional[Mapping[str, Any]] = None,
    policy: FrequencyFlagPolicy = DEFAULT_FREQUENCY_POLICY,
) -> tuple[S04Input, S04Variants]:
    """The S04 input model for an S03 output, and the list of what was withheld. `build` must be GRCh38 or GRCh37 (see `vocab.chain_build`); the gene
    context (moi, mechanism per gene) comes from the caller: it cannot be read from S03's model names, which say how a variant fits the family, not how
    the gene is inherited. `models` is passed through for S04's later sub-step 4f."""
    chosen = s04_variants(s03_output, policy=policy, scores=scores)
    if not chosen.variants:
        raise HandoffRefused("S03_VARIANT_INVALID", cause="no variant to pass on")
    raw = {
        "case_id": case_id, "as_of": as_of, "build": build, "variants": list(chosen.variants), "models": s03_output.get("models"),
        "gene_context": dict(gene_context or {}), "user_evidence": list(user_evidence), "params": dict(params or {}),
    }
    try:
        return S04Input.model_validate(raw), chosen
    except ValidationError as error:  # the pydantic text repeats the refused value (VER12-003), so only the first error's kind is kept
        raise HandoffRefused("S04_INPUT_INVALID", cause=str(error.errors(include_input=False)[0]["type"])) from None


__all__ = ["COMMON_ONLY_REASON", "FREQ_STATES", "PIN_FLAG", "S04Variants", "build_s04_input", "frequency_flags", "s04_variants"]
