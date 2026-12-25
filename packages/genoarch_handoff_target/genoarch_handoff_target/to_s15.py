"""What S09, S11, S14 and S18 hand to S15 (IFC03 rows 55 to 82; sketches A09, A10, A11, A16, A21): pins, target rows, retrieval rows, safety rows, envelopes.

S15 reads one envelope per stage and typed rows built from the stage outputs. The shapes on the branch (genoarch_translation.dossier) differ from the
stage outputs in names (`parent_chembl`, `kind`), types (tier numbers against words, pin text against integer ids, a text date against a date), status words
(`COMPLETED`, `REFUSED`) and required fields no stage emits (a pin digest, at least one limitation). Each difference is mapped by a table in vocab.py or
refused. S14 safety rows have no model in genoarch_translation (its README: not modelled), so `S15SafetyRow` below is a local integration shim written
from the S15 contract file of the spec examples (s15_contract.py); S18 has no S15 slot at all (IFC03 row 81) and is a local `S15SubBlock` shim.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timezone
from typing import Any, Literal, Mapping, Optional, Sequence

from genoarch_safety.models import S14Output
from genoarch_schema import sha256_hex
from genoarch_translation.dossier import NegEvidence, Pin, RetrievalRow, StageEnvelope, StructureStatus
from genoarch_translation.dossier import RiskLedger as S15RiskLedger
from genoarch_translation.dossier import Target as S15Target
from genoarch_translation.models import Measured
from pydantic import BaseModel, ConfigDict, ValidationError

from .errors import refuse
from .gate import as_dict, is_stopped
from .settings import Settings
from .vocab import S09_TIER_TO_S15, S14_STATUS_TO_S15, S15_RETRIEVAL_CLASSES

_LETTERS = "ABCDU"  # stricter wins (IFC03-A17): the register order, A the most open
NO_LIMIT_STATED = "No further limit is stated by S11 for this row; that is not a finding that none exists."
FIXED_LIMIT = "Retrieved from public activity records; this is not evidence of benefit to any person."


# ----------------------------------------------------------------------------------------------------------------- pins
def _parse_when(text: Optional[str]) -> datetime:
    if not text:
        raise refuse("HO_BAD_SHAPE", "a resource row has no retrieval time", rows=("IFC03-L060",))
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise refuse("HO_BAD_SHAPE", "a resource row has a retrieval time that is not ISO 8601", rows=("IFC03-L060",)) from exc
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


_PARTIAL_DATE = re.compile(r"^[0-9]{4}(-[0-9]{2})?$")


def _released(text: Optional[str]) -> Optional[date]:
    """A release date as a day, or None. A year or a year and month (S14 writes `2026-09`) has no day and no S15 form, so it reads as no date (VER14 F18)."""
    if not text:
        return None
    if _PARTIAL_DATE.match(text):
        return None
    return date.fromisoformat(text)


class PinTable:
    """Numbers the resource rows of S09, S11 and S14 as S15 pins, in the order they are added (the numbering rule is a proposal, IFC03 row 60).

    The S15 pin wants a digest and two verification flags that no stage emits. The digest here is that of the resource record as the stage reported it,
    not of a downloaded snapshot (none was downloaded), and both flags are false, so S15 lists every pin in its UNVERIFIED register.
    """

    def __init__(self, first_pin_id: int = 1) -> None:
        self._next = first_pin_id
        self._pins: list[Pin] = []
        self._rows: list[Mapping[str, Any]] = []

    def add(self, resource: Mapping[str, Any]) -> int:
        """The pin id for a resource row; the same name and version return the same id."""
        for index, known in enumerate(self._rows):
            if known["name"] == resource.get("name") and known["version"] == resource.get("version"):
                return self._pins[index].pin_id
        try:
            released = _released(resource.get("released"))
            pin = Pin(
                pin_id=self._next,
                resource=resource["name"],
                version_label=resource["version"],
                version_kind="reported_by_stage",
                published_at=released,
                retrieved_at=_parse_when(resource.get("retrieved_utc")),
                digest="sha256:" + sha256_hex(dict(resource)),
                date_quality="release" if released else "unknown",
                licence_class=resource["licence_class"],
                verified=False,
                licence_verified=False,
            )
        except (KeyError, ValueError, ValidationError) as exc:
            raise refuse("HO_BAD_SHAPE", f"a resource row cannot become an S15 pin: {type(exc).__name__}", rows=("IFC03-L060", "IFC03-L072")) from exc
        self._next += 1
        self._pins.append(pin)
        self._rows.append(dict(resource))
        return pin.pin_id

    def add_all(self, resources: Sequence[Mapping[str, Any]]) -> list[int]:
        return [self.add(row) for row in resources]

    def pins(self) -> list[Pin]:
        return list(self._pins)

    def id_for_label(self, label: str) -> int:
        """The pin id for a stage's pin text: the resource whose version equals the text, else the one whose name and version are both inside it.

        Zero or several matches refuse; no pin is made up (IFC03 row 75: the link between the S14 pin text and the resource rows is not specified, UNVERIFIED).
        """
        exact = [pin for pin in self._pins if pin.version_label == label]
        found = exact or [pin for pin in self._pins if pin.resource in label and pin.version_label in label]
        if len(found) != 1:
            raise refuse("HO_BAD_SHAPE", "a pin text matches no resource row or more than one", rows=("IFC03-L075",))
        return found[0].pin_id


# ----------------------------------------------------------------------------------------------------------------- S09 target row
def _measured(value: Any, unit: str, prov: list[str], label: str = "reported_by_source") -> Measured:
    return Measured(value=value, unit=unit, prov=prov, label=label)


def s15_target(s09_out: Any, pins: PinTable, *, structure: Optional[Mapping[str, Any]] = None) -> S15Target:
    """The S15 target row from a real S09 output (IFC03-A09): tier words, modality ids, typed negative evidence, the constraint number as a `Measured`.

    `structure` is the S10 `gate` as a dictionary (`answered`, `stopped_at`, `detail_code`) when S10 ran; without it the structure status is unknown.
    The constraint number points to the one resource whose version is inside the panel's version text, else to the S09 ledger (UNVERIFIED link).
    """
    out = as_dict(s09_out)
    echo = out.get("target") or {}
    gene = echo.get("gene") or {}
    disease = echo.get("disease") or {}
    mechanism = out.get("mechanism") or {}
    modalities = out.get("modalities") or {}
    panel = (out.get("panels") or {}).get("constraint") or {}
    constraint: Optional[Measured] = None
    if panel.get("lof_oe_upper") is not None:
        matches = [pin for pin in pins.pins() if pin.version_label and pin.version_label in str(panel.get("version", ""))]
        prov = [f"pin:{matches[0].pin_id}"] if len(matches) == 1 else ["ledger:S09"]
        constraint = _measured(panel["lof_oe_upper"], "ratio", prov)
    try:
        return S15Target(
            gene=gene.get("symbol") or gene["ensembl"],
            disease_id=disease["id"],
            decision=out["decision"],
            direction=out.get("direction") or "none",
            mechanism_set=list(mechanism.get("set") or []),
            mechanism_tier=S09_TIER_TO_S15[mechanism.get("tier")],
            modalities_supported=list(modalities.get("supported") or []),
            modalities_blocked=list(modalities.get("blocked") or []),
            modalities_conditional=[item["id"] for item in modalities.get("conditional") or []],
            negative_evidence=[
                NegEvidence(claim=n["claim"], status=n["status"], as_of=date.fromisoformat(n["as_of"])) for n in out.get("negative_evidence") or []
            ],
            constraint_lof_oe_upper=constraint,
            structure=StructureStatus(**{key: (structure or {}).get(key) for key in ("answered", "stopped_at", "detail_code")}),
        )
    except (KeyError, ValueError, ValidationError) as exc:
        raise refuse("HO_BAD_SHAPE", f"S15 rejected the target row: {type(exc).__name__}", rows=("IFC03-L059", "IFC03-L062", "IFC03-L064")) from exc


# ----------------------------------------------------------------------------------------------------------------- S11 retrieval rows
def _limitations(activity: Optional[Mapping[str, Any]]) -> list[str]:
    """The fixed limit, the S11 activity flags, and a line saying that no further limit is stated when there are no flags (never an empty list)."""
    flags = [str(flag) for flag in (activity or {}).get("flags") or []]
    return [FIXED_LIMIT, *flags] if flags else [FIXED_LIMIT, NO_LIMIT_STATED]


def s15_retrieval_rows(s11_out: Any, pins: PinTable, *, symbol: str, s09_direction: str) -> list[RetrievalRow]:
    """S15 retrieval rows from the ranked compounds of an S11 output (IFC03-A10). Class D evidence is dropped; a compound with only class D evidence is refused.

    The licence class of a row is the strictest class of its kept evidence; class C carries the CC BY-SA 3.0 taint S15 requires. The limits are the
    S11 activity flags plus one fixed line, so the list is never empty (S15 refuses an empty list); no number is rounded or recomputed.
    """
    out = as_dict(s11_out)
    ledger = out.get("risk_ledger") or {}
    rows: list[RetrievalRow] = []
    for row in out.get("compounds") or []:
        kept = [e for e in row.get("evidence") or [] if e.get("licence_class") in S15_RETRIEVAL_CLASSES]
        if not kept:
            raise refuse("HO_CLASS_D_ROW", "every evidence item of a compound is class D; S15 refuses the row", rows=("IFC03-L069",))
        letter = max((e["licence_class"] for e in kept), key=_LETTERS.index)
        first = kept[0]
        pin_id = pins.id_for_label(first["pin"])
        prov = [f"pin:{pin_id}"]
        activity = row.get("activity")
        maturity = row.get("maturity") or {}
        compound = row.get("compound") or {}
        p_repro = activity.get("p_repro") if activity else None
        calibrated = ledger.get("guarantee") == "stratum"
        try:
            rows.append(
                RetrievalRow(
                    gene=symbol,
                    entity_id=compound["parent_chembl"],
                    entity_type="named_compound",
                    relation=(row.get("action_type") or "not_stated").lower(),
                    tier=row.get("tier"),
                    direction_match=row.get("direction_match"),
                    s09_direction=s09_direction,
                    evidence_level="measured_activity" if activity else "annotation_only",
                    max_phase=_measured(maturity["max_phase"], "phase", prov) if maturity.get("max_phase") is not None else None,
                    n_independent_documents=_measured(activity["n_independent_documents"], "documents", prov) if activity else None,
                    median_pchembl=_measured(activity["median_pchembl"], "pchembl", prov) if activity else None,
                    p_repro=_measured(p_repro, "probability", prov, "calibrated_stratum" if calibrated else "uncalibrated") if p_repro is not None else None,
                    source=first["source"],
                    pin_id=pin_id,
                    licence_class=letter,
                    taint="CC-BY-SA-3.0" if letter == "C" else None,
                    limitations=_limitations(activity),
                )
            )
        except (KeyError, ValidationError) as exc:
            raise refuse("HO_BAD_SHAPE", f"S15 rejected a retrieval row: {type(exc).__name__}", rows=("IFC03-L067", "IFC03-L068")) from exc
    return rows


# ----------------------------------------------------------------------------------------------------------------- S14 safety rows (shim)
class S15SafetyRow(BaseModel):
    """integration shim: the S15 `SafetyRow` as the spec's contract file (s15_contract.py) states it; genoarch_translation does not model S14 rows."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    subject: str
    subject_kind: Literal["target", "compound"]
    flag_id: Optional[str]
    flag: str
    evidence_level: Optional[Literal["EV1", "EV2", "EV3", "EV4", "EV5"]]
    applies_to: Literal["increase", "decrease", "both", "direction_unknown", "unspecified"]
    statement: Optional[str]
    persisted: bool
    organ: Optional[str]
    source: Optional[str]
    pin_id: int
    as_of_date: Optional[date]
    licence_class: Optional[Literal["A", "B", "D"]]
    severity_basis: Optional[Literal["source_stated", "not_graded"]]
    severity_text: Optional[str]
    counts: dict[str, Measured]
    source_stage: Literal["S14"] = "S14"


def _as_of_date(text: str) -> Optional[date]:
    """S14 dates can be a month ('2026-09'); S15 holds a date, so a month becomes its first day and a bare text that is no date becomes None."""
    for candidate in (text, f"{text}-01"):
        try:
            return date.fromisoformat(candidate)
        except ValueError:
            continue
    return None


def s15_safety_rows(output: S14Output, pins: PinTable) -> tuple[list[S15SafetyRow], dict[str, str]]:
    """S15 safety rows and the S14 notice (IFC03-A11). A flag that S14 marks not persistable keeps its id, source and pin but no statement."""
    rows: list[S15SafetyRow] = []
    for flag in output.flags:
        pin_id = pins.id_for_label(flag.pin)
        organ = None
        if flag.organ is not None:
            organ = flag.organ.label or flag.organ.uberon or flag.organ.hpo or flag.organ.mp or flag.organ.meddra_pt
        rows.append(
            S15SafetyRow(
                subject=output.subject.name,
                subject_kind=output.subject.kind,
                flag_id=flag.id,
                flag=flag.kind,
                evidence_level=flag.evidence_level,
                applies_to=flag.applies_to,
                statement=flag.statement if flag.persist else None,
                persisted=flag.persist,
                organ=organ,
                source=flag.source.name,
                pin_id=pin_id,
                as_of_date=_as_of_date(flag.as_of_date),
                licence_class=flag.licence_class,
                severity_basis=flag.severity.basis,
                severity_text=flag.severity.text,
                counts={key: _measured(value, key, [f"pin:{pin_id}"]) for key, value in (flag.counts or {}).items()},
            )
        )
    return rows, {"subject": output.subject.name, "notice": output.notice}


# ----------------------------------------------------------------------------------------------------------------- S18 sub-block (shim)
class S15SubBlock(BaseModel):
    """integration shim: S18 as a sub-block of the dossier. `BlockOutput` of genoarch_translation holds S15b to S15g only, so this cannot be put into
    `DossierInput.sub_blocks` until the S15 change set of IFC03 row 81 (PATCH_NOTES section 4) is applied."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    stage: Literal["S18"] = "S18"
    status: Literal["SUCCEEDED", "ABSTAINED", "SKIPPED", "FAILED"]
    research_use_only: Literal[True] = True
    risk_ledger: dict[str, str]
    payload: dict[str, Any]


def s15_sub_block_from_s18(note: Any) -> S15SubBlock:
    """The S18 note as a sub-block. The note's status is already an S15 word; its `screen_state` REFUSED must agree with ABSTAINED (S18 section 5, row 82)."""
    data = as_dict(note)
    state, status = data.get("screen_state"), data.get("status")
    if state == "REFUSED" and status != "ABSTAINED":
        raise refuse("HO_BAD_SHAPE", "an S18 note in state REFUSED must carry the status ABSTAINED", rows=("IFC03-L082",))
    try:
        return S15SubBlock(status=status, risk_ledger={"guarantee": (data.get("risk_ledger") or {}).get("guarantee", "none")}, payload=data)
    except ValidationError as exc:
        raise refuse("HO_BAD_SHAPE", f"the S18 note cannot be a sub-block: {type(exc).__name__}", rows=("IFC03-L081",)) from exc


# ----------------------------------------------------------------------------------------------------------------- envelopes
def stage_envelope(
    stage: str,
    *,
    status: str,
    version: str,
    case_date: Optional[date],
    abstentions: Sequence[Mapping[str, Any]] = (),
    guarantee: str = "none",
    stratum: Optional[str] = None,
    n_cal: Optional[int] = None,
    alpha_spent: Optional[float] = None,
    pin_ids: Sequence[int] = (),
    prov_seq: Sequence[int] = (),
    payload: Optional[Mapping[str, Any]] = None,
    ran_for: Optional[Sequence[str]] = None,
    output_hash: Optional[str] = None,
) -> StageEnvelope:
    """One S15 envelope. `prov_seq` are the integer sequence numbers of the provenance log; S15 keeps them as `prov_event:<n>` text (IFC03 row 85)."""
    try:
        return StageEnvelope(
            stage=stage,
            stage_version=version,
            status=status,
            research_use_only=True,
            knowledge_asof=case_date,
            abstentions=[dict(item) for item in abstentions],
            risk_ledger=S15RiskLedger(stage=stage, guarantee=guarantee, stratum=stratum, n_cal=n_cal, alpha_spent=alpha_spent),
            pins=list(pin_ids),
            prov_events=[f"prov_event:{n}" for n in prov_seq],
            payload=dict(payload or {}),
            output_hash=output_hash,
            ran_for=None if ran_for is None else list(ran_for),
        )
    except ValidationError as exc:
        raise refuse("HO_BAD_SHAPE", f"S15 rejected the {stage} envelope: {type(exc).__name__}", rows=("IFC03-L064", "IFC03-L065")) from exc


def envelope_from_s09(
    outputs: Sequence[Any], pins: PinTable, *, version: str, case_date: date, prov_seq: Sequence[int] = (), settings: Settings = Settings()
) -> StageEnvelope:
    """The S09 envelope: `payload.outputs[]` holds the objects as S09 wrote them; the status follows the decisions (IFC03 row 64).

    Every output abstained gives ABSTAINED; otherwise SUCCEEDED, except that a case whose only answers are `no_modality_fit` follows
    `settings.no_modality_fit_status` (DEFAULT_ASSUMED, the owner decision of IFC03 row 64 is open).
    """
    objs = [as_dict(item) for item in outputs]
    decisions = {obj.get("decision") for obj in objs}
    abstentions = [dict(a) for obj in objs for a in obj.get("abstentions") or []]
    labels: list[str] = []
    if objs and all(is_stopped(obj) for obj in objs):
        status = "ABSTAINED"
    elif decisions <= {"no_modality_fit", "abstain"} and "no_modality_fit" in decisions:
        status = settings.no_modality_fit_status
        labels = settings.labels("no_modality_fit_status")
    else:
        status = "SUCCEEDED"
    ledger = (objs[0].get("risk_ledger") or {}) if objs else {}
    resources = [r for obj in objs for r in obj.get("resources") or []]
    return stage_envelope(
        "S09",
        status=status,
        version=version,
        case_date=case_date,
        abstentions=abstentions,
        guarantee=ledger.get("guarantee", "none"),
        stratum=ledger.get("stratum"),
        n_cal=None if not isinstance(ledger.get("n_cal"), int) else ledger["n_cal"],
        alpha_spent=ledger.get("alpha_spent"),
        pin_ids=pins.add_all(resources),
        prov_seq=prov_seq,
        payload={"outputs": objs, **({"default_assumed": labels} if labels else {})},
        ran_for=[
            ((obj.get("target") or {}).get("gene") or {}).get("symbol") or ((obj.get("target") or {}).get("gene") or {}).get("ensembl", "") for obj in objs
        ],
    )


def envelope_from_s11(outputs: Sequence[Any], pins: PinTable, *, version: str, case_date: date, prov_seq: Sequence[int] = ()) -> StageEnvelope:
    """The S11 envelope. Outputs that abstained are ABSTAINED, a result `not_applicable` is an answer (SUCCEEDED with the S11 decision in the payload)."""
    objs = [as_dict(item) for item in outputs]
    status = "ABSTAINED" if objs and all(is_stopped(obj) for obj in objs) else "SUCCEEDED"
    ledger = (objs[0].get("risk_ledger") or {}) if objs else {}
    return stage_envelope(
        "S11",
        status=status,
        version=version,
        case_date=case_date,
        abstentions=[dict(a) for obj in objs for a in obj.get("abstentions") or []],
        guarantee=ledger.get("guarantee", "none"),
        stratum=ledger.get("stratum"),
        n_cal=ledger.get("n_cal"),
        alpha_spent=ledger.get("alpha_spent"),
        pin_ids=pins.add_all([r for obj in objs for r in obj.get("resources") or []]),
        prov_seq=prov_seq,
        payload={"outputs": objs},
        ran_for=[obj.get("gene_symbol") or "" for obj in objs],
    )


def envelope_from_s14(outputs: Sequence[S14Output], pins: PinTable, *, version: str, case_date: date, prov_seq: Sequence[int] = ()) -> StageEnvelope:
    """The S14 envelope: status COMPLETED is SUCCEEDED (IFC03 row 78); S14 never abstains, its coverage gaps travel in each output (S14 section 5)."""
    for item in outputs:
        if S14_STATUS_TO_S15.get(item.status) is None:
            raise refuse("HO_BAD_SHAPE", "an S14 output has a status that S15 has no word for", rows=("IFC03-L078",))
    return stage_envelope(
        "S14",
        status="SUCCEEDED",
        version=version,
        case_date=case_date,
        guarantee="none",
        pin_ids=pins.add_all([r.model_dump(mode="json") for item in outputs for r in item.resources]),
        prov_seq=prov_seq,
        payload={"outputs": [item.model_dump(mode="json") for item in outputs]},
    )


def skipped_envelope(stage: str, refusal_code: str, detail: str, *, version: str, case_date: date, prov_seq: Sequence[int] = ()) -> StageEnvelope:
    """A SKIPPED envelope with the reason, for a stage the adapter gated out (for example S11 after an S09 without a direction)."""
    return stage_envelope(
        stage,
        status="SKIPPED",
        version=version,
        case_date=case_date,
        abstentions=[{"code": refusal_code, "reason": "upstream_abstained", "detail": detail[:300]}],
        prov_seq=prov_seq,
        payload={"outputs": []},
    )
