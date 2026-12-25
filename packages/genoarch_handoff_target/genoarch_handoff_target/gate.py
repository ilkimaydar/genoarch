"""What leaves S09 for S11, S14 and S21 (IFC03 rows 19 to 34, 49, 52, 98 to 103; sketches A05, A08, A12 to A14, A19) and the result shapes of the runner.

* S11 needs a direction. The runner of genoarch_dag marks every stage after an abstained one ABSTAINED and has no optional edge, so the adapter tests
  the S09 decision, not only a missing direction, and S14 receives the S09 object as a case input instead of an edge (theme TH15 option a).
* The real S09 output has more keys than the S11 and S21 shims read (VER16-08, VER16-22): this module projects the shared keys and never passes the
  whole object on.
* A stage result carries a payload or an abstention, never both (ST-03, theme TH14): `to_stage_result` keeps that rule.
* Abstention text becomes `Abstention.detail` (300 characters at most), codes and actions become tokens, licence and credit reasons become denials.
"""

from __future__ import annotations

import re
from typing import Any, Mapping, Optional, Sequence, Union

import genoarch_compounds.models as c11
import genoarch_safety.models as s14m
from genoarch_landscape.models import S09Decision
from genoarch_schema import Abstention, AbstentionReason, DeterminismClass, PinRef, ResolveWith, StageResult, make_stage_result
from genoarch_schema.runs import Denial
from pydantic import BaseModel, ConfigDict, ValidationError

from .errors import HandoffRefused, Refusal, refuse
from .ids import GeneIdentity
from .settings import Settings
from .vocab import S11_DISEASE_PREFIXES, STAGE_TO_A10

DENIAL_REASONS = ("licence_forbids", "insufficient_credits")
_TOKEN = re.compile(r"^[a-z][a-z0-9_]{1,47}$")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")

# Optional edges that the runner cannot express (IFC03 rows 34 and 124). They are NOT declared: the S09 and S11 results travel as case inputs.
UNDECLARED_EDGES: tuple[tuple[str, str], ...] = (("S09", "S14"), ("S09", "S15"), ("S11", "S15"))


def as_dict(output: Any) -> dict[str, Any]:
    """A stage output as a plain dictionary (the real S09 and S11 outputs are dictionaries; S10 and S14 are models)."""
    if isinstance(output, BaseModel):
        return output.model_dump(mode="json")
    if isinstance(output, Mapping):
        return dict(output)
    raise refuse("HO_BAD_SHAPE", "the stage output is neither a mapping nor a model", rows=("IFC03-L098",))


# ----------------------------------------------------------------------------------------------------------------- S09 gates
def s11_gate(s09_out: Any) -> Optional[Refusal]:
    """None when S11 may run on this S09 object; otherwise the refusal. Tests the decision as well as the direction (IFC03 rows 19 and 21)."""
    out = as_dict(s09_out)
    mode = ((out.get("handoff") or {}).get("s11") or {}).get("mode")
    if out.get("decision") == "abstain" or out.get("direction") in (None, "undetermined") or mode in (None, "none"):
        return Refusal(
            code="HO_UPSTREAM_ABSTAINED",
            detail="S09 gave no direction of effect; S11 does not run. S14 still runs on the same S09 object.",
            rows=("IFC03-L019", "IFC03-L021", "IFC03-L050"),
            resolves_with=("run_upstream_step",),
            stage_code="upstream_abstained",
        )
    return None


def _echo(out: Mapping[str, Any], identity: Optional[GeneIdentity]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Gene and disease of the S09 object: the identity block when given, else the `target` echo of the object (S09 output schema)."""
    echo = out.get("target") or {}
    gene = dict(echo.get("gene") or {})
    if identity is not None:
        gene = {"ensembl": identity.ensembl, "symbol": identity.symbol, "uniprot": identity.uniprot}
    disease = dict(echo.get("disease") or {})
    if not gene.get("ensembl") or not disease.get("id"):
        raise refuse(
            "HO_BAD_SHAPE", "the S09 object has no target echo and no identity block was passed", rows=("IFC03-L063",), resolves_with=("provide_gene_mapping",)
        )
    return gene, disease


def s11_target(s09_out: Any, identity: Optional[GeneIdentity] = None) -> c11.S11Target:
    """One S11 target from a real S09 output. Raises `HandoffRefused` (HO_UPSTREAM_ABSTAINED) when S11 may not run."""
    out = as_dict(s09_out)
    refusal = s11_gate(out)
    if refusal is not None:
        raise refuse(refusal.code, refusal.detail, rows=refusal.rows, resolves_with=refusal.resolves_with, stage_code=refusal.stage_code)
    gene, disease = _echo(out, identity)
    if str(disease["id"]).split(":", 1)[0] not in S11_DISEASE_PREFIXES:
        raise refuse(
            "HO_DISEASE_OUT_OF_DOMAIN",
            "S11 reads MONDO, ORPHA and EFO disease ids only; this id has another prefix (S09 also accepts the synthetic prefix of its examples)",
            rows=("IFC03-L022",),
            stage_code="INPUT_OUT_OF_DOMAIN",
        )
    handoff = (out.get("handoff") or {}).get("s11") or {}
    modalities = out.get("modalities") or {}
    try:
        shim = c11.S09Output(
            decision=out["decision"],
            direction=out["direction"],
            modalities=c11.S09Modalities(supported=list(modalities.get("supported") or []), blocked=list(modalities.get("blocked") or [])),
            handoff=c11.S09Handoff(
                s11=c11.S09HandoffS11(mode=handoff["mode"], direction=handoff.get("direction"), blocked_rows=list(handoff.get("blocked_rows") or []))
            ),
        )
        return c11.S11Target(
            gene=c11.GeneRef(ensembl=gene["ensembl"], symbol=gene.get("symbol"), uniprot=gene.get("uniprot")),
            disease=c11.DiseaseRef(id=disease["id"]),
            target_assessment=shim,
        )
    except (KeyError, TypeError, ValidationError, ValueError) as exc:
        raise refuse("HO_BAD_SHAPE", f"S11 rejected the projected S09 object: {type(exc).__name__}", rows=("IFC03-L022",)) from exc


def s11_input(
    case_id: str,
    as_of: Optional[str],
    alpha: float,
    s09_outputs: Sequence[Any],
    *,
    identities: Optional[Mapping[str, GeneIdentity]] = None,
    params: Optional[c11.S11Params] = None,
) -> tuple[Optional[c11.S11Input], list[tuple[str, Refusal]]]:
    """S11 input for every S09 object that passes the gate, and a (gene id, refusal) pair for each one that does not.

    The result is `(None, refusals)` when no target passes: S11 is then not run for this case, and the refusals are the record why.
    """
    targets: list[c11.S11Target] = []
    refused: list[tuple[str, Refusal]] = []
    for item in s09_outputs:
        out = as_dict(item)
        gene = ((out.get("target") or {}).get("gene") or {}).get("ensembl") or "unknown"
        try:
            targets.append(s11_target(out, (identities or {}).get(gene)))
        except HandoffRefused as exc:
            refused.append((gene, exc.refusal))
    if not targets:
        return None, refused
    return c11.S11Input(case_id=case_id, as_of=as_of, alpha=alpha, params=params or c11.S11Params(), targets=targets), refused


def s14_subject(s09_out: Any, identity: Optional[GeneIdentity] = None) -> s14m.Subject:
    """The S14 target subject for an S09 object. S14 runs whatever S09 decided: it needs no direction, and shows both directions when there is none."""
    out = as_dict(s09_out)
    gene, disease = _echo(out, identity)
    if not gene.get("symbol"):
        raise refuse(
            "HO_GENE_UNMAPPED",
            "S14 needs a gene symbol and the S09 object and the identity block hold none",
            rows=("IFC03-L031",),
            resolves_with=("provide_gene_mapping",),
        )
    direction = out.get("direction")
    modalities = out.get("modalities") or {}
    try:
        return s14m.Subject(
            kind="target",
            gene=s14m.GeneRef(ensembl=gene["ensembl"], symbol=gene["symbol"]),
            disease=s14m.DiseaseRef(id=disease["id"], label=disease.get("label")),
            direction=direction if direction in ("increase", "decrease", "undetermined") else "undetermined",
            modality_rows=list(modalities.get("supported") or []),
        )
    except (TypeError, ValidationError) as exc:
        raise refuse("HO_BAD_SHAPE", f"S14 rejected the subject: {type(exc).__name__}", rows=("IFC03-L032",)) from exc


def s21_decision(s09_out: Any) -> S09Decision:
    """The flat names that the S21 landscape step reads (`mechanism_set`, `modalities_supported`) from the nested S09 object (VER16-22, IFC03 row 52)."""
    out = as_dict(s09_out)
    try:
        return S09Decision(
            decision=out["decision"],
            mechanism_set=list((out.get("mechanism") or {}).get("set") or []),
            modalities_supported=list((out.get("modalities") or {}).get("supported") or []),
        )
    except (KeyError, TypeError, ValidationError) as exc:
        raise refuse("HO_BAD_SHAPE", f"S21 rejected the flat S09 view: {type(exc).__name__}", rows=("IFC03-L052",)) from exc


class ChainInputs(BaseModel):
    """The S09 and S11 results handed to S14 and S15 as case inputs, not as edges (IFC03-A19, theme TH15 option a). Key names are this package's own."""

    model_config = ConfigDict(extra="forbid", frozen=True, arbitrary_types_allowed=True)

    s09_output: dict[str, Any]
    s11_output: Optional[dict[str, Any]] = None
    s11_skipped: Optional[Refusal] = None
    undeclared_edges: tuple[tuple[str, str], ...] = UNDECLARED_EDGES


def chain_inputs(s09_out: Any, s11_out: Optional[Any] = None) -> ChainInputs:
    """Case inputs for S14 and S15. An abstained S09 does not stop them; it is recorded, with the reason S11 was skipped, beside the S09 object."""
    out = as_dict(s09_out)
    return ChainInputs(s09_output=out, s11_output=None if s11_out is None else as_dict(s11_out), s11_skipped=s11_gate(out))


# ----------------------------------------------------------------------------------------------------------------- abstentions
class NormalisedAbstention(BaseModel):
    """An abstention in the shape of genoarch_schema, with a record of what the conversion cut or dropped."""

    model_config = ConfigDict(extra="forbid", frozen=True, arbitrary_types_allowed=True)

    abstention: Abstention
    detail_truncated: bool = False
    original_detail_chars: int = 0
    dropped_actions: int = 0
    dropped_quantities: int = 0
    full_message: str = ""


def _clean(text: str) -> str:
    return _CONTROL.sub(" ", text).strip()


def _action(item: Any, prose_to_token: Mapping[str, str]) -> tuple[Optional[str], Optional[Any]]:
    """(token or None, raw quantity). Strings are an action; mappings give `action` (S09, S11) or `kind` (S10 next evidence)."""
    if isinstance(item, str):
        candidate, quantity = item, None
    elif isinstance(item, Mapping):
        candidate, quantity = item.get("action") or item.get("kind") or "", item.get("quantity")
    else:
        return None, None
    if _TOKEN.match(candidate):
        return candidate, quantity
    return prose_to_token.get(candidate), quantity


def normalise_abstention(item: Mapping[str, Any], *, prose_to_token: Optional[Mapping[str, str]] = None, detail_limit: int = 300) -> NormalisedAbstention:
    """An S09, S10 or S11 abstention as a `genoarch_schema.Abstention`.

    `message` becomes `detail`, cut at `detail_limit` characters with a trailing `...` (the full text is kept in `full_message`); `detail_code` or `code`
    becomes `code`; `resolves_with` and `next_evidence` items become token actions. A prose action with no entry in `prose_to_token` is dropped and
    counted, never kept as text. The reasons `licence_forbids` and `insufficient_credits` are denials: pass them to `split_reason` instead.
    """
    table = prose_to_token or {}
    reason = item.get("reason")
    if reason in DENIAL_REASONS:
        raise refuse("HO_BAD_SHAPE", "this reason is a denial code, not an abstention reason; use split_reason", rows=("IFC03-L099",))
    if reason not in {member.value for member in AbstentionReason}:
        raise refuse("HO_BAD_SHAPE", "the abstention reason is not an A10 reason word", rows=("IFC03-L099",))
    message = _clean(str(item.get("detail") or item.get("message") or ""))
    code = item.get("code") or item.get("detail_code")
    if not message:
        message = str(code) if code else "no detail stated by the stage"
    truncated = len(message) > detail_limit
    detail = (message[: detail_limit - 3].rstrip() + "...") if truncated else message
    actions: list[ResolveWith] = []
    dropped_actions = dropped_quantities = 0
    for raw in item.get("resolves_with") or item.get("next_evidence") or []:
        token, quantity = _action(raw, table)
        if token is None:
            dropped_actions += 1
            continue
        number: Optional[float] = None
        if quantity not in (None, ""):
            try:
                number = float(quantity)
            except (TypeError, ValueError):
                number = None
            if number is None or number < 0 or number != number:
                number = None
                dropped_quantities += 1
        actions.append(ResolveWith(action=token, quantity=number) if number is not None else ResolveWith(action=token))
    try:
        abstention = Abstention(reason=AbstentionReason(reason), detail=detail, code=str(code) if code else None, resolves_with=actions)
    except ValidationError as exc:
        raise refuse("HO_BAD_SHAPE", f"genoarch_schema rejected the abstention: {type(exc).__name__}", rows=("IFC03-L100", "IFC03-L101")) from exc
    return NormalisedAbstention(
        abstention=abstention,
        detail_truncated=truncated,
        original_detail_chars=len(message),
        dropped_actions=dropped_actions,
        dropped_quantities=dropped_quantities,
        full_message=message,
    )


def split_reason(item: Mapping[str, Any], *, prose_to_token: Optional[Mapping[str, str]] = None) -> Union[Denial, NormalisedAbstention]:
    """A licence or credit reason is a `Denial` (SF6 section 4.1, IFC03 row 99); every other reason is an abstention."""
    if item.get("reason") in DENIAL_REASONS:
        message = _clean(str(item.get("detail") or item.get("message") or "")) or str(item["reason"])
        actions = [token for token, _ in (_action(raw, prose_to_token or {}) for raw in item.get("resolves_with") or item.get("next_evidence") or []) if token]
        return Denial(code=str(item["reason"]), detail=message[:300], resolves_with=[ResolveWith(action=token) for token in actions])
    return normalise_abstention(item, prose_to_token=prose_to_token)


# ----------------------------------------------------------------------------------------------------------------- one stage result
class XorResult(BaseModel):
    """A stage result that keeps the payload-or-abstention rule, the abstention in schema form, and the DEFAULT_ASSUMED labels."""

    model_config = ConfigDict(extra="forbid", frozen=True, arbitrary_types_allowed=True)

    result: StageResult
    stopped: bool
    abstention: Optional[NormalisedAbstention] = None
    sidecar: dict[str, Any] = {}
    default_assumed: tuple[str, ...] = ()


def is_stopped(out: Mapping[str, Any]) -> bool:
    """A stage that abstained: S09 and S11 by `decision`, S10 by `gate.answered`."""
    return out.get("decision") == "abstain" or (out.get("gate") or {}).get("answered") is False


def _first_abstention(out: Mapping[str, Any]) -> Mapping[str, Any]:
    listed = out.get("abstentions")
    if listed:
        return listed[0]
    gate = out.get("gate") or {}
    if gate.get("answered") is False:
        return gate
    raise refuse("HO_BAD_SHAPE", "the stage stopped but carries no abstention record", rows=("IFC03-L098",))


def to_stage_result(
    stage: str,
    output: Any,
    *,
    version: str,
    stage_input: Any,
    determinism_class: DeterminismClass = DeterminismClass.EXACT,
    provenance: Sequence[PinRef] = (),
    settings: Settings = Settings(),
    prose_to_token: Optional[Mapping[str, str]] = None,
) -> XorResult:
    """Wrap an S09, S10 or S11 output as one `StageResult` (rule ST-03: payload XOR abstention).

    A stage that answered gives a payload. A stage that stopped, with `settings.partial_panels == "payload_flag"` (DEFAULT_ASSUMED, TH14 option a),
    gives a payload that holds the panels and `stage_flag: abstained`, and the typed abstention is returned beside the result; with `"sidecar"` the
    result holds the abstention only and the panels sit in `sidecar` (the A14 sketch). Either way nothing the stage said is lost.
    """
    out = as_dict(output)
    name = STAGE_TO_A10[stage][0]
    if not is_stopped(out):
        result = make_stage_result(name, version, stage_input, determinism_class, payload=out, provenance=list(provenance))
        return XorResult(result=result, stopped=False)
    normalised = normalise_abstention(_first_abstention(out))
    labels = tuple(settings.labels("partial_panels"))
    if settings.partial_panels == "payload_flag":
        flagged = {**out, "stage_flag": "abstained"}
        result = make_stage_result(name, version, stage_input, determinism_class, payload=flagged, provenance=list(provenance))
        return XorResult(result=result, stopped=True, abstention=normalised, default_assumed=labels)
    result = make_stage_result(name, version, stage_input, determinism_class, abstention=normalised.abstention, provenance=list(provenance))
    return XorResult(result=result, stopped=True, abstention=normalised, sidecar=out, default_assumed=labels)


__all__ = [
    "ChainInputs",
    "DENIAL_REASONS",
    "NormalisedAbstention",
    "UNDECLARED_EDGES",
    "XorResult",
    "as_dict",
    "chain_inputs",
    "is_stopped",
    "normalise_abstention",
    "s11_gate",
    "s11_input",
    "s11_target",
    "s14_subject",
    "s21_decision",
    "split_reason",
    "to_stage_result",
]
