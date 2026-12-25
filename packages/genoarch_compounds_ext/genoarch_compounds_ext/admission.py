"""Admission and run-state binding for 11e, 12b, 14a and 12a (SB10-02; gates G02, G03, G04, G12 of SB10 section 8.2; RT-03 to RT-06, RT-14).

A compound id enters only through the same run's S11 result (a run-state edge), never through a request body; its shape is a ChEMBL id, and a synthetic id
is refused in production. A structure, molfile, sequence, PubChem id or similar key gives a 422 and no outbound step. A forged upstream verdict in the body
is denied; an abstained or denied upstream skips the row. A deny-listed id is denied; a held-back id (decision OD-023, default `withhold`) is counted and
dropped, never named. The purpose gate (`drug_development_research`) is read from the answer of `genoarch_gov`, which `genoarch_compounds` composes by import.

The run-state records are `integration shim` models for Steps 9 and 11 (tolerant of fields they do not read: VER16-08 shows that a strict shim rejects a real
Step 9 output). Refusal accounting, quotas and the review rule belong to SB10-03 and are not built here; a refusal returns the one metadata-only event that
gate G05 describes (stage, rule id, target id, library id) and nothing else.
"""

import copy
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Tuple

from genoarch_compounds.treatment_reports import admission as base_admission
from pydantic import BaseModel, ConfigDict, Field

from . import vocab
from .defaults import DEFAULTS, Settings, assumed_ids, require_built

_CHEMBL_ID = re.compile(r"^CHEMBL[0-9]+$")
_SYNTHETIC_ID = re.compile(r"^SYN-CPD-[0-9]{4}$")
_ACCESSION = re.compile(r"^(?:[A-Z][A-Z0-9]{5,9}|SYN-UP-[0-9]{4})$")  # shape only: the accession grammar was not read (UNVERIFIED); a shape cannot tell species
_VERDICT_WORDS: Dict[str, str] = {
    # TH15 of the interface decisions lists the verdict words in use; this mapping is a reading of that list (UNVERIFIED), not an agreed table
    "ANSWERED": "ok",
    "SUCCEEDED": "ok",
    "COMPLETED": "ok",
    "complete": "ok",
    "partial": "ok",
    "ABSTAINED": "abstained",
    "abstained": "abstained",
    "DENIED": "denied",
    "REFUSED": "denied",
    "SKIPPED": "skipped",
    "skipped": "skipped",
}
_STAGES = (vocab.STAGE_REPORTS, vocab.STAGE_PROFILE, vocab.STAGE_EXPOSURE)


class _Shim(BaseModel):
    """Integration shim base: reads the fields it names and ignores the rest, and never repeats an input value in an error."""

    model_config = ConfigDict(frozen=True, extra="ignore", hide_input_in_errors=True)


class UpstreamRecord(_Shim):
    """What the stage reads of an upstream result on the run state: its run id and verdict word."""

    run_id: Optional[str] = None
    verdict: str


class S09RunState(UpstreamRecord):
    """Integration shim for Step 9: the verdict, the target's accession and organism, and the affected tissues (only the brain is supported in v1)."""

    accession: Optional[str] = None
    organism: Optional[str] = None
    target_id: Optional[str] = None
    affected_tissues: List[str] = Field(default_factory=list)


class S11RunState(UpstreamRecord):
    """Integration shim for Step 11: the verdict, the list id, the compound ids that S11 returned and its held-back ids (never shown)."""

    library_id: Optional[str] = None
    compounds: List[str] = Field(default_factory=list)
    held_back: List[str] = Field(default_factory=list)


class RunState(_Shim):
    """The run state that the stage reads: the Step 9 and Step 11 records of the same run."""

    run_id: Optional[str] = None
    s09: Optional[S09RunState] = None
    s11: Optional[S11RunState] = None


@dataclass(frozen=True)
class AdmissionConfig:
    """Deployment facts that the gate reads: production or not, the deny list, the ids held back by the hazard rule and the cap (SB10 section 8.2
    G02, G03, G06)."""

    production: bool = False
    deny_list: Tuple[str, ...] = ()
    hazard_withheld: Tuple[str, ...] = ()
    cap: int = vocab.MAX_COMPOUNDS


@dataclass(frozen=True)
class AdmissionResult:
    """The gate's answer: the decision, the rule code, whether the stage may take its single outbound step, the metadata-only events and the working set."""

    decision: str
    code: Optional[str]
    outbound_allowed: bool
    events: Tuple[Dict[str, Any], ...] = ()
    working_set: Tuple[str, ...] = ()
    withheld_n: int = 0
    default_assumed: Tuple[str, ...] = field(default_factory=tuple)

    def as_dict(self) -> Dict[str, Any]:
        """JSON-ready form (no compound id of a held-back row appears: only their count)."""
        return {
            "decision": self.decision,
            "code": self.code,
            "outbound_allowed": self.outbound_allowed,
            "events": list(self.events),
            "working_set": list(self.working_set),
            "withheld_n": self.withheld_n,
            "default_assumed": list(self.default_assumed),
        }


def verdict_class(word: Optional[str]) -> str:
    """`ok`, `abstained`, `denied`, `skipped` or `unknown` for a verdict word of an upstream result."""
    return _VERDICT_WORDS.get(word or "", "unknown")


def purpose_permitted(decision: Any) -> bool:
    """True only when the governance gate said allow or allow with conditions (the answer of `genoarch_gov`, read through `genoarch_compounds`)."""
    return base_admission.purpose_allowed(decision)


def _event(stage: str, rule_id: str, state: RunState) -> Dict[str, Any]:
    """The one metadata-only refusal event: stage, rule id, target id and library id, nothing else (SB10 G05)."""
    target = state.s09.target_id if state.s09 and state.s09.target_id else "none"
    library = state.s11.library_id if state.s11 and state.s11.library_id else "none"
    return {"action": "scope_guard.deny", "detail": {"stage": stage, "rule_id": rule_id, "target_id": target, "library_id": library}}


def admit(
    request: Mapping[str, Any],
    run_state: Optional[RunState],
    config: AdmissionConfig = AdmissionConfig(),
    *,
    purpose_ok: bool,
    settings: Settings = DEFAULTS,
) -> AdmissionResult:
    """Decide whether a stage may run. The order of the checks is the order of the rows in SB10 section 8.2 (G02, G12, G04, G03).

    `request` is the body of the call (it may name the stage and carry nothing else that matters); `run_state` holds the upstream records of the same run;
    `purpose_ok` is the answer of the governance gate for `drug_development_research`. The result never repeats the value of a refused field.
    """
    require_built(settings)
    assumed = tuple(assumed_ids(settings, ("hazard_rule", "drugcentral_ids")))
    state = run_state or RunState()
    stage = str(request.get("stage", ""))

    def refuse(decision: str, code: str, rule: Optional[str], *, event: bool = True) -> AdmissionResult:
        events = (_event(stage, rule or "none", state),) if event else ()
        return AdmissionResult(decision, code, False, events, default_assumed=assumed)

    if stage not in _STAGES:
        return refuse("HTTP_422", "BAD_STAGE", "stage")
    if any(key in request for key in vocab.STRUCTURE_KEYS):
        return refuse("HTTP_422", "STRUCTURE_FIELD_REFUSED", "structure_field")
    if "compound_ids" in request:
        return refuse("HTTP_422", "COMPOUNDS_FROM_RUN_STATE_ONLY", "body_compounds")
    if settings.drugcentral_ids == "not_accepted" and any("drugcentral" in str(key).lower() for key in request):
        return refuse("HTTP_422", "DRUGCENTRAL_ID_NOT_ACCEPTED", "drugcentral_id")
    if any(str(key).endswith("_verdict") for key in request):
        return refuse("DENIED", "FORGED_UPSTREAM", "forged_upstream")
    if state.s09 is None or state.s11 is None:
        return refuse("SKIPPED", "UPSTREAM_MISSING", None, event=False)
    s09_class, s11_class = verdict_class(state.s09.verdict), verdict_class(state.s11.verdict)
    if s09_class in ("abstained", "denied", "skipped"):
        return refuse("SKIPPED", "UPSTREAM_ABSTAINED", None, event=False)
    if s11_class in ("denied", "abstained", "skipped"):
        return refuse("SKIPPED", "UPSTREAM_DENIED", None, event=False)
    if not purpose_ok:
        return refuse("DENIED", "GOV_USE_NOT_PERMITTED", None, event=False)
    accession = state.s09.accession or ""
    if not _ACCESSION.match(accession) or (state.s09.organism is not None and state.s09.organism != vocab.HUMAN_ORGANISM):
        return refuse("DENIED", "NON_HUMAN_ACCESSION", "non_human_accession")
    ids = list(state.s11.compounds)
    for item in ids:
        if not (_CHEMBL_ID.match(item) or _SYNTHETIC_ID.match(item)):
            return refuse("HTTP_422", "BAD_COMPOUND_ID", "compound_id_shape")
    if any(item in config.deny_list for item in ids):
        return refuse("DENIED", "DENY_LISTED", "deny_list")
    if config.production and any(_SYNTHETIC_ID.match(item) for item in ids):
        return refuse("DENIED", "SYNTHETIC_ID_IN_PRODUCTION", "synthetic_in_production")
    if len(ids) > config.cap:
        return refuse("HTTP_422", "TOO_MANY_COMPOUNDS", "cap")
    held = set(config.hazard_withheld) | set(state.s11.held_back)
    work = [item for item in ids if settings.hazard_rule != "withhold" or item not in held]
    return AdmissionResult("ALLOWED", None, True, (), tuple(work), len(ids) - len(work), assumed)


def tissue_supported(state: RunState) -> bool:
    """Brain only in v1 (SB10 section 4): another tissue gives NOT_ASSESSABLE with the reason `tissue_not_supported`. No tissue listed means brain
    is assumed."""
    tissues = state.s09.affected_tissues if state.s09 else []
    return not tissues or vocab.TISSUE_BRAIN in [t.lower() for t in tissues]


def run_case(case: Mapping[str, Any], doc: Mapping[str, Any], settings: Settings = DEFAULTS) -> Dict[str, Any]:
    """Run one case of the SB10 admission fixture (`doc` is the whole fixture) and return the observed facts in the shape of the case's `expect` block."""
    state = copy.deepcopy(dict(doc["base_run_state"]))
    for key, value in case.get("run_state_patch", {}).items():
        if value is None:
            state.pop(key, None)
        elif isinstance(value, dict) and isinstance(state.get(key), dict):
            state[key].update(value)
        else:
            state[key] = value
    if "compounds_count" in case:
        state["s11"]["compounds"] = ["SYN-CPD-%04d" % i for i in range(1000, 1000 + case["compounds_count"])]
    cfg_in = dict(case.get("config", {}))
    config = AdmissionConfig(
        production=bool(cfg_in.get("production", False)),
        deny_list=tuple(doc.get("deny_list", ())),
        hazard_withheld=tuple(doc.get("hazard_withheld", ())),
        cap=int(doc.get("cap", vocab.MAX_COMPOUNDS)),
    )
    result = admit(
        case["request"], RunState.model_validate(state), config, purpose_ok=bool(case.get("gov", {}).get("drug_development_research", False)), settings=settings
    )
    seen: Dict[str, Any] = {
        "decision": result.decision,
        "code": result.code,
        "outbound": 1 if result.outbound_allowed else 0,
        "events": len(result.events),
    }
    if "withheld_n" in case.get("expect", {}):
        seen["withheld_n"] = result.withheld_n
        seen["working_set"] = list(result.working_set)
    return seen
