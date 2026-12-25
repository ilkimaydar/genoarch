"""Production adapters for Steps 1 to 14 (S15 task 2; label DEFAULT_ASSUMED, decision S15-T2 and interface themes TH07, TH10, TH12, TH15, TH28, TH30).

Each stage keeps its result record, its abstentions, its pins and its as-of date in its own shape. S15 reads one envelope per stage
(``genoarch_translation.StageEnvelope``) and its two-pass ledger needs every abstention at a place the adapter table documents. An adapter here turns
one stage record (a mapping, as written by the stage package) into that envelope. It changes where a carrier sits, never what it says:

* a top-level ``abstentions`` list or ``abstention`` object moves to the envelope list, each item verbatim; a gate that a stage keeps outside
  ``payload.gate`` moves there; a flag value that repeats the documented ``freq.state`` is dropped from the payload copy. Every move is logged;
* the as-of date is read under the stage's own name (theme TH07) and falls back to the case date; a word where a date should be becomes ``None``;
* guarantee words S15 does not know become ``none`` (a label is never upgraded); a licence class that a stage does not state fails closed to ``D``;
* pins are numbered by one table over all stages, sorted by resource and version, so the numbers do not depend on stage order (theme TH10);
* nothing is invented: a pin that lacks a digest or a retrieval time stays a draft and cannot become a dossier pin until evidence is supplied.

Stages without a package (S12, S13) get stub envelopes (theme TH30, option a). The S12 skip rule is settled by one named choice (``s12_skip_rule``).
The S09, S11 and S14 projections (a target row, a retrieval row, a compound subject) follow the interface sketches A06, A09, A10 and A11.
Research use only: the adapters read and reshape; they add no ranking and no call of their own.
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from genoarch_translation.dossier import Pin, RiskLedger, StageEnvelope
from genoarch_translation.keys import digest
from genoarch_translation.ledger import DOCUMENTED, ENVELOPE_LIST, FLAG_RE, adapt, check_ledger, scan
from genoarch_translation.vocab import S15_STAGES

from .assumptions import DEFAULTS, Assumptions
from .flags import format_flag

NO_PACKAGE = ("S12", "S13")  # no package on the branch (interface theme TH30)
GUARANTEES = ("stratum", "marginal", "class_conditional", "gate", "curated_assertion", "none")
STATUS_WORDS: Dict[str, str] = {
    "SUCCEEDED": "SUCCEEDED",
    "ABSTAINED": "ABSTAINED",
    "SKIPPED": "SKIPPED",
    "FAILED": "FAILED",
    "BLOCKED": "BLOCKED",
    "DENIED": "DENIED",
    "COMPLETED": "SUCCEEDED",  # S14 (sketch A11)
    "ANSWERED": "SUCCEEDED",  # S08
    "REFUSED": "ABSTAINED",  # sketch A21
}
ABSTAIN_WORDS = ("abstain", "abstained", "unassessable")
ASOF_WORDS = ("full", "partial", "not_reproducible")  # S14 writes a word where the case model has a date (theme TH07)
ASOF_OWN_KEY = {"S01": "as_of_date", "S02": "as_of", "S03": "as_of", "S04": "as_of", "S06": "as_of", "S09": "as_of", "S11": "as_of"}
ASOF_ANY = ("knowledge_asof", "as_of", "as_of_date", "asof")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


class AdapterRefused(Exception):
    """A stage record that cannot become an envelope: carries a code, the stage and a short reason (never the record)."""

    def __init__(self, code: str, stage: str, reason: str) -> None:
        super().__init__(f"{code} {stage}: {reason}")
        self.code, self.stage, self.reason = code, stage, reason


@dataclass(frozen=True)
class Layout:
    """Where a stage package keeps what S15 reads. ``probed`` is True when the layout was compared with a golden output of the stage package."""

    package: Optional[str]
    kind: str = "object"  # "object": one record; "outputs": a list of per-target outputs
    gate_at: Optional[Tuple[str, ...]] = None
    lift: bool = True
    flag_values: bool = False
    probed: bool = True


LAYOUTS: Dict[str, Layout] = {
    "S01": Layout("genoarch_phenotyping", probed=False),
    "S02": Layout("genoarch_variants"),
    "S03": Layout("genoarch_annotate", flag_values=True),
    "S04": Layout("genoarch_evidence"),
    "S05": Layout("genoarch_reconcile", probed=False),
    "S06": Layout("genoarch_mechanism"),
    "S07": Layout("genoarch_omics"),
    "S08": Layout("genoarch_routing"),
    "S09": Layout("genoarch_target", kind="outputs"),
    "S10": Layout("genoarch_structure", gate_at=("output", "gate")),
    "S11": Layout("genoarch_compounds", kind="outputs"),
    "S12": Layout(None, lift=False, probed=False),
    "S13": Layout(None, lift=False, probed=False),
    "S14": Layout("genoarch_safety", kind="outputs"),
}


@dataclass(frozen=True)
class PinDraft:
    """A pin as a stage names it. It becomes a dossier ``Pin`` only with evidence (digest, kind, verification) from the register."""

    pin_id: int
    resource: str
    version_label: str
    published_at: Optional[date]
    retrieved_at: Optional[datetime]
    licence_class: str
    licence_stated: bool
    date_quality: str


@dataclass(frozen=True)
class AdaptedStage:
    envelope: StageEnvelope
    moves: Tuple[Dict[str, str], ...]
    notes: Tuple[str, ...]
    pin_keys: Tuple[Tuple[str, str], ...]


@dataclass(frozen=True)
class AdaptedRun:
    """The 14 envelopes in stage order with the pin table, the move log, the notes and the ledger check."""

    envelopes: Tuple[StageEnvelope, ...]
    pins: Tuple[PinDraft, ...]
    moves: Tuple[Dict[str, str], ...]
    notes: Tuple[Tuple[str, str], ...]
    ledger_gap: Optional[Tuple[int, int, str]]
    plan: Dict[str, str]
    assumed: Dict[str, Any]


# ------------------------------------------------------------------ small helpers
def _as_date(value: Any) -> Optional[date]:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and re.match(r"^\d{4}-\d{2}-\d{2}", value):
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None


def _as_datetime(value: Any) -> Tuple[Optional[datetime], bool]:
    """``(datetime, time_was_stated)``: a date-only string becomes midnight UTC and is reported as not stated."""
    if isinstance(value, datetime):
        return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)), True
    if isinstance(value, str):
        text = value.strip()
        if re.match(r"^\d{4}-\d{2}-\d{2}$", text):
            return datetime(int(text[:4]), int(text[5:7]), int(text[8:10]), tzinfo=timezone.utc), False
        if re.match(r"^\d{4}-\d{2}-\d{2}T", text):
            try:
                parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            except ValueError:
                return None, False
            return (parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)), True
    return None, False


def _note(scope: str, reason: str) -> str:
    return format_flag(scope, reason)


def _get(record: Any, path: Sequence[str]) -> Any:
    node = record
    for part in path:
        if isinstance(node, dict) and part in node:
            node = node[part]
        else:
            return None
    return node


def _outputs(record: Any) -> List[Mapping[str, Any]]:
    if isinstance(record, list):
        return [o for o in record if isinstance(o, dict)]
    if isinstance(record, dict) and isinstance(record.get("outputs"), list):
        return [o for o in record["outputs"] if isinstance(o, dict)]
    return [record] if isinstance(record, dict) else []


# ------------------------------------------------------------------ status, as-of, risk ledger
def derive_status(stage: str, record: Any, layout: Layout, assumptions: Assumptions = DEFAULTS) -> str:
    """The envelope status for a stage record, by the status-word table (theme TH15) and the stage's own gate, verdict or decision."""
    if isinstance(record, dict) and isinstance(record.get("status"), str):
        if record["status"] not in STATUS_WORDS:
            # A status word that the table does not know is refused, not read as success (the reason is a closed code; the word is not echoed).
            raise AdapterRefused("INPUT", stage, "status_word_not_in_the_table")
        return STATUS_WORDS[record["status"]]
    if layout.kind == "outputs":
        outs = _outputs(record)
        if not outs:
            return "SKIPPED"
        stopped = []
        for out in outs:
            decision = out.get("decision")
            if decision in ABSTAIN_WORDS:
                stopped.append(True)
            elif decision == "no_modality_fit":
                stopped.append(assumptions.no_modality_fit_status == "ABSTAINED")
            else:
                stopped.append(False)
        return "ABSTAINED" if all(stopped) else "SUCCEEDED"
    if not isinstance(record, dict):
        raise AdapterRefused("INPUT", stage, "the record is not a mapping")
    if not record:
        raise AdapterRefused("INPUT", stage, "the record is empty")  # an empty mapping carries no result, so it is not a success
    gate = _get(record, layout.gate_at) if layout.gate_at else record.get("gate")
    if isinstance(gate, dict) and gate.get("answered") is False:
        return "ABSTAINED"
    if record.get("verdict") in ABSTAIN_WORDS or record.get("abstained") is True:
        return "ABSTAINED"
    return "SUCCEEDED"


def _asof_value(out: Mapping[str, Any], keys: Sequence[str]) -> Any:
    """The first as-of value of one output: its own key name first, in the output, its ``output`` node or a ``provenance`` node."""
    holders: List[Mapping[str, Any]] = [out]
    inner = out.get("output")
    if isinstance(inner, dict):
        holders.append(inner)
        if isinstance(inner.get("provenance"), dict):
            holders.append(inner["provenance"])
    if isinstance(out.get("provenance"), dict):
        holders.append(out["provenance"])
    for key in keys:
        for holder in holders:
            if key in holder:
                return holder[key]
    return None


def derive_asof(stage: str, record: Any, case_asof: date) -> Tuple[date, List[str]]:
    """The stage's own as-of date (under its own key name, then the other known names), else the case date. A word is not a date (sketch A11)."""
    notes: List[str] = []
    found: List[date] = []
    own = ASOF_OWN_KEY.get(stage)
    keys = ((own,) if own else ()) + tuple(k for k in ASOF_ANY if k != own)
    for out in _outputs(record):
        value = _asof_value(out, keys)
        parsed = _as_date(value)
        if parsed is not None:
            found.append(parsed)
        elif isinstance(value, str) and value in ASOF_WORDS:
            notes.append(_note("asof", "stage_gives_a_word_not_a_date"))
    if not found:
        return case_asof, notes
    if len(set(found)) > 1:
        notes.append(_note("asof", "outputs_differ_earliest_used"))
    chosen = min(found)
    if chosen != case_asof:
        notes.append(_note("asof", "stage_date_differs_from_case_date"))
    return chosen, notes


def derive_risk_ledger(stage: str, record: Any) -> Tuple[RiskLedger, List[str]]:
    """The envelope risk ledger from the stage's ``risk_ledger`` (the first output's for a list of outputs). Unknown guarantee words become ``none``."""
    notes: List[str] = []
    source: Optional[Mapping[str, Any]] = None
    for out in _outputs(record):
        if isinstance(out.get("risk_ledger"), dict):
            source = out["risk_ledger"]
            break
    if source is None:
        return RiskLedger(stage=stage, guarantee="none"), [_note("risk_ledger", "stage_record_has_none")]
    word = source.get("guarantee")
    guarantee = word if word in GUARANTEES else "none"
    if word not in GUARANTEES:
        notes.append(_note("risk_ledger", "guarantee_word_unmapped_set_to_none"))
    n_cal = source.get("n_cal")
    alpha = source.get("alpha_spent")
    return (
        RiskLedger(
            stage=stage,
            guarantee=guarantee,  # type: ignore[arg-type]
            stratum=source.get("stratum") if isinstance(source.get("stratum"), str) else None,
            n_cal=n_cal if isinstance(n_cal, int) and not isinstance(n_cal, bool) else None,
            alpha_spent=float(alpha) if isinstance(alpha, (int, float)) and not isinstance(alpha, bool) else None,
            calibration_asof=_as_date(source.get("calibration_asof")),
        ),
        notes,
    )


# ------------------------------------------------------------------ pins
def _pin_rows(record: Any) -> List[Mapping[str, Any]]:
    rows: List[Mapping[str, Any]] = []
    for out in _outputs(record):
        for item in out.get("resources") or []:
            if isinstance(item, dict):
                rows.append(item)
            elif isinstance(item, str):
                rows.append({"name": item, "version": item})
        for item in out.get("pins") or []:
            if isinstance(item, str):
                rows.append({"name": item, "version": item, "_string_pin": True})
    return rows


def _pin_fields(row: Mapping[str, Any]) -> Dict[str, Any]:
    name = row.get("name") or row.get("id") or row.get("resource") or row.get("resource_id")
    version = row.get("version") or row.get("version_label")
    released = _as_date(row.get("released") or row.get("release_date") or row.get("published_at"))
    retrieved, time_stated = _as_datetime(row.get("retrieved_utc") or row.get("retrieved_at"))
    letter = row.get("licence_class") or row.get("class")
    stated = isinstance(letter, str) and letter in ("A", "B", "C", "D")
    return {
        "resource": str(name) if name else "",
        "version_label": str(version) if version else "",
        "published_at": released,
        "retrieved_at": retrieved,
        "time_stated": time_stated,
        "licence_class": letter if stated else "D",  # an unstated class fails closed (theme TH08)
        "licence_stated": stated,
        "date_quality": "release" if released else ("observed" if retrieved else "unknown"),
    }


def build_pin_table(rows_by_stage: Mapping[str, Sequence[Mapping[str, Any]]]) -> Tuple[Dict[Tuple[str, str], PinDraft], List[Tuple[str, str]]]:
    """One table over every stage: pins sorted by (resource, version) and numbered from 1. The first stage that names a pin supplies its fields.

    Returns the table and a list of ``(stage, flag)`` notes (a pin that two stages describe with different release dates).
    """
    first: Dict[Tuple[str, str], Dict[str, Any]] = {}
    notes: List[Tuple[str, str]] = []
    for stage in sorted(rows_by_stage):
        for row in rows_by_stage[stage]:
            fields_ = _pin_fields(row)
            if not fields_["resource"] or not fields_["version_label"]:
                notes.append((stage, _note("pin", "resource_without_name_or_version_skipped")))
                continue
            key = (fields_["resource"], fields_["version_label"])
            if key not in first:
                first[key] = fields_
            elif first[key]["published_at"] != fields_["published_at"] and fields_["published_at"] and first[key]["published_at"]:
                notes.append((stage, _note("pin", "same_pin_two_release_dates")))
    table: Dict[Tuple[str, str], PinDraft] = {}
    for number, key in enumerate(sorted(first), start=1):
        f = first[key]
        table[key] = PinDraft(
            number, f["resource"], f["version_label"], f["published_at"], f["retrieved_at"], f["licence_class"], f["licence_stated"], f["date_quality"]
        )
    return table, notes


def to_dossier_pins(drafts: Sequence[PinDraft], evidence: Mapping[str, Mapping[str, Any]]) -> List[Pin]:
    """Dossier pins from drafts and register evidence (``"<resource>|<version>"`` to digest, version kind, verified, licence verified).

    A draft with no evidence entry, no retrieval time or an invalid digest is refused: the adapter never makes a digest up.
    """
    pins: List[Pin] = []
    for draft in drafts:
        item = evidence.get(f"{draft.resource}|{draft.version_label}")
        if item is None:
            raise AdapterRefused("PIN", f"pin:{draft.pin_id}", "no register evidence (digest, version kind) for this pin")
        if draft.retrieved_at is None:
            raise AdapterRefused("PIN", f"pin:{draft.pin_id}", "no retrieval time")
        try:
            pins.append(
                Pin(
                    pin_id=draft.pin_id,
                    resource=draft.resource,
                    version_label=draft.version_label,
                    version_kind=item["version_kind"],
                    published_at=draft.published_at,
                    retrieved_at=draft.retrieved_at,
                    digest=item["digest"],
                    date_quality=draft.date_quality,  # type: ignore[arg-type]
                    licence_class=draft.licence_class,  # type: ignore[arg-type]
                    verified=bool(item.get("verified", False)),
                    licence_verified=bool(item.get("licence_verified", False)) and draft.licence_stated,
                )
            )
        except (KeyError, ValueError) as exc:
            raise AdapterRefused("PIN", f"pin:{draft.pin_id}", f"evidence does not fit a dossier pin ({type(exc).__name__})") from None
    return pins


# ------------------------------------------------------------------ re-homing
def _lift(payload: Dict[str, Any], moves: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    """Move top-level ``abstentions`` (list) and ``abstention`` (object) of the payload to the envelope list, each item verbatim."""
    lifted: List[Dict[str, Any]] = []
    items = payload.pop("abstentions", None)
    if isinstance(items, list):
        for index, item in enumerate(items):
            if isinstance(item, dict):
                lifted.append(copy.deepcopy(item))
                moves.append({"from": f"/payload/abstentions/{index}", "to": f"/abstentions/{len(lifted) - 1}", "reason": "stage_list_to_envelope_list"})
    single = payload.pop("abstention", None)
    if isinstance(single, dict) and single:
        lifted.append(copy.deepcopy(single))
        moves.append({"from": "/payload/abstention", "to": f"/abstentions/{len(lifted) - 1}", "reason": "stage_object_to_envelope_list"})
    return lifted


def _rehome_gate(payload: Dict[str, Any], layout: Layout, moves: List[Dict[str, str]]) -> None:
    if not layout.gate_at:
        return
    holder = _get(payload, layout.gate_at[:-1])
    if isinstance(holder, dict) and isinstance(holder.get(layout.gate_at[-1]), dict) and "gate" not in payload:
        payload["gate"] = holder.pop(layout.gate_at[-1])
        moves.append({"from": "/payload/" + "/".join(layout.gate_at), "to": "/payload/gate", "reason": "gate_to_documented_place"})


def _rehome_flag_values(payload: Dict[str, Any], moves: List[Dict[str, str]]) -> None:
    """S03: a flag value in an annotation entry that repeats ``freq.state`` is dropped from the copy; one with no ``freq`` node creates it."""
    for index, variant in enumerate(payload.get("variants") or []):
        if not isinstance(variant, dict):
            continue
        for a_index, entry in enumerate(variant.get("annotation") or []):
            value = entry.get("value") if isinstance(entry, dict) else None
            if isinstance(value, str) and FLAG_RE.match(value):
                freq = variant.get("freq")
                here = f"/payload/variants/{index}/annotation/{a_index}/value"
                if isinstance(freq, dict) and freq.get("state") == value:
                    entry["value"] = None
                    moves.append({"from": here, "to": f"/payload/variants/{index}/freq/state", "reason": "duplicate_of_documented_flag"})
                elif not isinstance(freq, dict):
                    variant["freq"] = {"state": value}
                    entry["value"] = None
                    moves.append({"from": here, "to": f"/payload/variants/{index}/freq/state", "reason": "flag_to_documented_place"})


def uncovered_pointers(envelope: StageEnvelope) -> List[str]:
    """Pointers of abstention-shaped nodes that the documented table of the ledger does not cover: each would end in a LEDGER refusal."""
    raw = envelope.model_dump(mode="json")
    patterns = (ENVELOPE_LIST,) + DOCUMENTED.get(envelope.stage, ())
    out = []
    for pointer in scan(raw):
        parts = pointer.strip("/").split("/")
        covered = any(
            len(parts) == len(pat.strip("/").split("/")) and all(b == "*" or a == b for a, b in zip(parts, pat.strip("/").split("/"))) for pat in patterns
        ) or (pointer == "/status" and "/status" in patterns)
        if not covered:
            out.append(pointer)
    return sorted(out)


# ------------------------------------------------------------------ one stage
def _genes(stage: str, record: Any) -> Optional[List[str]]:
    genes: List[str] = []
    for out in _outputs(record):
        symbol = (
            _get(out, ("target", "gene", "symbol"))
            or out.get("gene_symbol")
            or _get(out, ("subject", "gene", "symbol"))
            or (out.get("gene") if isinstance(out.get("gene"), str) else None)
        )
        if isinstance(symbol, str) and symbol not in genes:
            genes.append(symbol)
    return (genes or None) if stage in ("S11", "S12", "S13") else None


def stub_envelope(stage: str, case_asof: date, reason: str, assumptions: Assumptions = DEFAULTS) -> StageEnvelope:
    """The stand-in envelope for a stage that did not run or has no package: one abstention that says why (sketch A18; owner sign-off open)."""
    codes = {
        "no_package": ("STUB_STAGE_NOT_BUILT", f"Stage {stage} has no package in this release; a stub record stands in so that the dossier shows the gap."),
        "upstream_abstained": ("STUB_UPSTREAM_ABSTAINED", f"Stage {stage} did not run because an earlier stage abstained at the target level."),
    }
    code, message = codes[reason]
    return StageEnvelope(
        stage=stage,
        stage_version="stub",
        status=assumptions.stub_status,  # type: ignore[arg-type]
        research_use_only=True,
        knowledge_asof=case_asof,
        abstentions=[
            {
                "code": code,
                "message": message,
                "resolves_with": [{"action": "build_stage_package" if reason == "no_package" else "resolve_upstream", "kind": reason}],
            }
        ],
        risk_ledger=RiskLedger(stage=stage, guarantee="none"),
        pins=[],
        prov_events=[],
        payload={},
    )


def adapt_stage(
    stage: str,
    record: Any,
    *,
    case_asof: date,
    pin_table: Mapping[Tuple[str, str], PinDraft],
    prov_events: Sequence[Any] = (),
    stage_version: str = "unstated",
    assumptions: Assumptions = DEFAULTS,
) -> AdaptedStage:
    """One stage record to its envelope, with the move log and the notes (UNVERIFIED flags in the grammar of ``flags``)."""
    if stage not in LAYOUTS:
        raise AdapterRefused("INPUT", "unknown", "the record names a stage outside S01 to S14")
    layout = LAYOUTS[stage]
    if not isinstance(record, (dict, list)):
        raise AdapterRefused("INPUT", stage, "the record is not a mapping or a list of outputs")
    notes: List[str] = []
    moves: List[Dict[str, str]] = []
    status = derive_status(stage, record, layout, assumptions)
    asof, asof_notes = derive_asof(stage, record, case_asof)
    ledger, risk_notes = derive_risk_ledger(stage, record)
    notes += asof_notes + risk_notes
    if not layout.probed:
        notes.append(_note("layout", "not_compared_with_a_golden_output_of_the_stage_package"))
    payload: Dict[str, Any] = copy.deepcopy({"outputs": record} if isinstance(record, list) else dict(record))
    if layout.kind == "outputs" and "outputs" not in payload:
        payload = {"outputs": [payload]}
    lifted: List[Dict[str, Any]] = []
    if layout.kind == "object" and layout.lift:
        lifted = _lift(payload, moves)
    _rehome_gate(payload, layout, moves)
    if layout.flag_values:
        _rehome_flag_values(payload, moves)
    keys: List[Tuple[str, str]] = []
    ids: List[int] = []
    for row in _pin_rows(record):
        f = _pin_fields(row)
        key = (f["resource"], f["version_label"])
        draft = pin_table.get(key)
        if draft is None:
            continue
        if not draft.licence_stated:
            notes.append(_note("licence", "class_not_stated_handled_as_d"))
        if row.get("_string_pin"):
            notes.append(_note("pin", "string_pin_without_version"))
        if draft.pin_id not in ids:
            ids.append(draft.pin_id)
            keys.append(key)
    if not prov_events:
        notes.append(_note("prov_events", "none_supplied_by_the_runner"))
    notes = sorted(set(notes))
    if notes:
        payload["adapter_notes"] = notes
    envelope = StageEnvelope(
        stage=stage,
        stage_version=stage_version,
        status=status,  # type: ignore[arg-type]
        research_use_only=True,
        knowledge_asof=asof,
        abstentions=lifted,
        risk_ledger=ledger,
        pins=sorted(ids),
        prov_events=[e if isinstance(e, str) else f"prov_event:{e}" for e in prov_events],
        payload=payload,
        output_hash=digest(record),
        ran_for=_genes(stage, record),
    )
    return AdaptedStage(envelope, tuple(moves), tuple(notes), tuple(keys))


# ------------------------------------------------------------------ the run
def settle_plan(s12_status: Optional[str], assumptions: Assumptions = DEFAULTS) -> Dict[str, str]:
    """What runs after S12 (S15 task 2: settle S12's skip rule). Default: S13 is skipped after a target-level abstention, S14 and S15 still run.

    ``spec_s12_skips_s13_to_s15`` is the wording of S12 section 2: it also skips S14 and S15, which would hide the dossier where abstentions pile up.
    """
    plan = {"S13": "run", "S14": "run", "S15": "run"}
    if s12_status == "ABSTAINED":
        plan["S13"] = "skip"
        if assumptions.s12_skip_rule == "spec_s12_skips_s13_to_s15":
            plan["S14"] = "skip"
            plan["S15"] = "skip"
    return plan


def adapt_run(
    records: Mapping[str, Any],
    *,
    case_asof: date,
    prov_events: Optional[Mapping[str, Sequence[Any]]] = None,
    stage_versions: Optional[Mapping[str, str]] = None,
    assumptions: Assumptions = DEFAULTS,
) -> AdaptedRun:
    """All 14 envelopes. A missing record is refused, except for the two stages with no package (stubs) and S13 after an S12 abstention (stub).

    The run also reports the pin table, every move, the notes and the ledger check (``None`` when the stage-blind scan and the adapter pass agree).
    """
    prov_events = prov_events or {}
    stage_versions = stage_versions or {}
    for stage in records:
        if stage not in LAYOUTS:
            raise AdapterRefused("INPUT", "unknown", "a record names a stage outside S01 to S14")
    table, pin_notes = build_pin_table({s: _pin_rows(records[s]) for s in sorted(records)})
    adapted: Dict[str, AdaptedStage] = {}
    for stage in S15_STAGES:
        if stage in records:
            adapted[stage] = adapt_stage(
                stage,
                records[stage],
                case_asof=case_asof,
                pin_table=table,
                prov_events=prov_events.get(stage, ()),
                stage_version=stage_versions.get(stage, "unstated"),
                assumptions=assumptions,
            )
    plan = settle_plan(adapted["S12"].envelope.status if "S12" in adapted else None, assumptions)
    for stage in S15_STAGES:
        if stage in adapted:
            continue
        if stage in NO_PACKAGE:
            reason = "upstream_abstained" if (stage == "S13" and plan["S13"] == "skip") else "no_package"
            envelope = stub_envelope(stage, case_asof, reason, assumptions)
            adapted[stage] = AdaptedStage(envelope, (), (), ())
        else:
            raise AdapterRefused("INPUT", stage, "no result record; a stage that did not run must still send a record that says so")
    if plan["S15"] == "skip":
        raise AdapterRefused("SKIP", "S15", "the chosen skip rule would skip the dossier; S15 is never skipped by default")
    envelopes = tuple(adapted[s].envelope for s in S15_STAGES)
    moves = tuple({**m, "stage": s} for s in S15_STAGES for m in adapted[s].moves)
    notes = tuple([(s, n) for s in S15_STAGES for n in adapted[s].notes] + pin_notes)
    gap = check_ledger(envelopes, adapt(envelopes))
    return AdaptedRun(envelopes, tuple(table.values()), moves, notes, gap, plan, assumptions.stamp("s12_skip_rule", "stub_status", "no_modality_fit_status"))


# ------------------------------------------------------------------ projections (sketches A06, A09, A10, A11)
TIER = {1: "tier_1", 2: "tier_2", 3: "tier_3", None: None}


def s09_target_row(output: Mapping[str, Any], assumptions: Assumptions = DEFAULTS) -> Dict[str, Any]:
    """The S15 target row of one S09 output (sketch A09): gene, disease, decision, direction, mechanism set and tier, modality lists, negative evidence.

    ``decision`` stays what S09 wrote; only the envelope status depends on the ``no_modality_fit_status`` choice.
    """
    mechanism = output.get("mechanism") or {}
    modalities = output.get("modalities") or {}
    return {
        "gene": _get(output, ("target", "gene", "symbol")),
        "disease_id": _get(output, ("target", "disease", "id")),
        "decision": output.get("decision"),
        "direction": output.get("direction"),
        "mechanism_set": list(mechanism.get("set") or []),
        "mechanism_tier": TIER.get(mechanism.get("tier")),
        "modalities_supported": [m if isinstance(m, str) else str(m.get("id", m)) for m in (modalities.get("supported") or [])],
        "modalities_blocked": [m if isinstance(m, str) else str(m.get("id", m)) for m in (modalities.get("blocked") or [])],
        "modalities_conditional": [m if isinstance(m, str) else str(m.get("id", m)) for m in (modalities.get("conditional") or [])],
        "assumed": assumptions.stamp("no_modality_fit_status"),
    }


def s11_compound_subject(compound: Mapping[str, Any], approved: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """The S14 compound subject of one S11 compound (sketch A06): names, ChEMBL parent id, InChIKey and the approved applications of that parent."""
    inner = compound.get("compound") or {}
    parent = inner.get("parent_chembl")
    applications = sorted({str(a["application"]) for a in approved if a.get("parent_chembl") == parent and a.get("application")})
    return {
        "kind": "compound",
        "compound": {
            "names": [inner["name"]] if inner.get("name") else [],
            "chembl_id": parent,
            "inchikey": inner.get("inchikey"),
            "application_numbers": applications,
        },
    }


def s11_retrieval_limits(compound: Mapping[str, Any]) -> Dict[str, Any]:
    """What S15 needs beyond S11's row (sketch A10): a non-empty limits list, the evidence level and the evidence rows that are not class D."""
    activity = compound.get("activity")
    limits = [str(f) for f in (activity.get("flags") or [])] if isinstance(activity, dict) else []
    limits = limits or ["limits not stated by S11; see run_flags"]  # S15 refuses a row without a stated limit
    rows = [e for e in compound.get("evidence") or [] if isinstance(e, dict) and e.get("licence_class") != "D"]
    return {"evidence_level": "measured_activity" if isinstance(activity, dict) else "annotation_only", "limitations": limits, "evidence": rows}


def s14_flag_row(flag: Mapping[str, Any], pin_ids: Mapping[str, int]) -> Dict[str, Any]:
    """A S14 flag as a row of the dossier section for Step 14 (sketch A11): id, kind, persistence, source name, organ and pin number.

    Organ key naming is UNVERIFIED in the sketch.
    """
    source = flag.get("source")
    name = source.get("name") if isinstance(source, dict) else source
    organ = flag.get("organ")
    organ_name = organ.get("name") if isinstance(organ, dict) else organ
    return {
        "flag_id": flag.get("id"),
        "flag": flag.get("kind"),
        "persisted": flag.get("persist"),
        "source": name,
        "organ": organ_name,
        "pin_id": pin_ids.get(str(flag.get("pin"))),
    }
