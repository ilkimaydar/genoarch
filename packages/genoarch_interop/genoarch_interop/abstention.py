"""Abstention and status converter for the five shapes SF4 names (V01 finding F15, SF4 task 17), and the cascade check (SF4 section 5).

The stage specs S01 to S14 do not agree on what an abstention looks like. V01 F15 lists the shapes; each row below says which stage specs
(`plan/stages/`) carry it, and `SHAPES` holds the same list for code. IMP01's `Abstention` (A10 section 2.3, with the S09 reason added) is the one
target shape: `to_abstention` converts any of them into it, and `from_abstention` writes it back out in a chosen shape.

| key                           | fields                                        | where (V01 F15 line references)                                             |
|-------------------------------|-----------------------------------------------|------------------------------------------------------------------------------|
| `a10`                         | reason, detail, statistic, next_action        | A10 2.3; S05, S07, S08                                                       |
| `code_message_resolves`       | code, message, resolves_with[{action,quantity}] | S02:35, S03:29-30, S04:31, S06, S12:35                                     |
| `code_reason_message_resolves`| code, reason, message, resolves_with          | S09:35,41, S13:30,36                                                        |
| `reason_detail_code`          | reason, detail_code, message, resolves_with[] | S11:34; S10 `gate` (answered, stopped_at, ..., next_evidence)                |
| `code_message`                | code, message                                 | S01:25                                                                      |
| none                          | (S14 never abstains; it returns COMPLETED with typed coverage gaps) | S14:25                              |

Three rules the module keeps:

1. An abstention never becomes a result. Every function here takes an abstention-like object and returns an abstention, a denial or an error;
   an unknown shape, an unmapped code or a conflicting reason raises `ConversionError` (a ValueError), it is never guessed or defaulted.
2. A spec code becomes an A10 reason only through `CODE_REASONS`, which holds the mappings the specs state, each with the file that states it.
   `INFERRED_CODE_REASONS` holds my picks for codes whose reason a spec leaves open; they are used only when the caller allows it.
3. Nothing in an error, a note or a detail repeats input text beyond what the schema itself holds.

The status words are mapped to A10's statuses in `STATUS_WORDS`; `export_stage_entries` and `check_cascade` implement the one-way cascade property:
no exported field is more positive than the stage that produced it.
"""
from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_schema import Abstention, AbstentionReason, ResolveWith, StageStatus, sha256_hex
from genoarch_schema.runs import Denial
from pydantic import ValidationError

_TOKEN = re.compile(r"^[a-z][a-z0-9_]{1,47}$")
_STAT_KEY = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
_CODE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{1,63}$")
_STRATUM = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,63}$")
_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_DENIAL_REASONS = ("licence_forbids", "insufficient_credits")
MAX_DETAIL = 300


class ConversionError(ValueError):
    """A conversion that cannot be done without guessing. `code` is one of `SHAPE_UNKNOWN`, `NOT_AN_ABSTENTION`, `CODE_UNMAPPED`, `REASON_UNKNOWN`,
    `REASON_CONFLICT`, `STATUS_UNMAPPED`, `ABSTENTION_MISSING`, `NOT_TERMINAL`, `LEDGER_INVALID`, `STAGE_INVALID`. The message holds no input text."""

    def __init__(self, code: str, hint: str = ""):
        super().__init__(f"{code}: {hint}" if hint else code)
        self.code = code


@dataclass(frozen=True)
class Shape:
    """One abstention shape: its field names, the stages that use it and the files (with V01's line references) it comes from."""

    key: str
    fields: tuple[str, ...]
    stages: tuple[str, ...]
    sources: tuple[str, ...]


SHAPES: dict[str, Shape] = {
    "a10": Shape("a10", ("reason", "detail", "statistic", "next_action"), ("S05", "S07", "S08"), (
        "A10_platform_architecture.md (2.3, lines 287-293)", "S05 - Phenotype-genotype reconciliation.md:83", "S07 - Multi-omics corroboration.md:44,49",
        "S08 - Unsolved-case routing.md:34-35")),
    "code_message_resolves": Shape("code_message_resolves", ("code", "message", "resolves_with"), ("S02", "S03", "S04", "S06", "S12"), (
        "S02 - Variant ingestion and QC.md:35", "S03 - Annotation and inheritance filtering.md:29-30", "S04 - Variant pathogenicity assessment.md:31,105,110",
        "S06 - Mechanism and functional evidence.md", "S12 - Virtual screening and affinity.md:35")),
    "code_reason_message_resolves": Shape("code_reason_message_resolves", ("code", "reason", "message", "resolves_with"), ("S09", "S13"), (
        "S09 - Target assessment.md:35,41", "S13 - Perturbation and simulation screens.md:30,36")),
    "reason_detail_code": Shape("reason_detail_code", ("reason", "detail_code", "message", "resolves_with"), ("S10", "S11"), (
        "S10 - Structure and binding site.md (the `gate` block)", "S11 - Compound and repurposing retrieval.md:34")),
    "code_message": Shape("code_message", ("code", "message"), ("S01",), ("S01 - Deep phenotyping and candidate ranking.md:25",)),
}
NO_ABSTENTION_STAGES = {"S14": "S14 - Safety and liability screen.md:25 (COMPLETED with typed coverage gaps; it never abstains)"}
FINDING = "plan/audit/V01_findings.tsv row F15 (and V01_plan_consistency.md)"
STAGE_SHAPE = {stage: shape.key for shape in SHAPES.values() for stage in shape.stages}

# code -> (A10 reason or denial reason, the file that states it). Only mappings the specs state.
CODE_REASONS: dict[str, tuple[str, str]] = {
    "NO_EVIDENCE": ("no_evidence_found", "S04 - Variant pathogenicity assessment.md:107"),
    "NO_PREDICTOR_IN_DOMAIN": ("input_out_of_domain", "S04 - Variant pathogenicity assessment.md:108"),
    "CALIBRATION_GATE": ("below_threshold", "S04 - Variant pathogenicity assessment.md:111"),
    "LICENCE_DENIED": ("licence_forbids", "S04 - Variant pathogenicity assessment.md:112"),
    "below_threshold": ("below_threshold", "S05 - Phenotype-genotype reconciliation.md:122"),
    "nota_leads": ("no_evidence_found", "S05 - Phenotype-genotype reconciliation.md:122"),
    "calibration_void": ("input_out_of_domain", "S05 - Phenotype-genotype reconciliation.md:122"),
    "COVERAGE_CELLTYPE": ("input_out_of_domain", "S13 - Perturbation and simulation screens.md:95"),
    "TARGET_UNCOVERED": ("input_out_of_domain", "S13 - Perturbation and simulation screens.md:96"),
    "MECHANISM_UNSUPPORTED": ("ambiguous_mapping", "S13 - Perturbation and simulation screens.md:97"),
    "NO_GATED_EVIDENCE": ("below_threshold", "S13 - Perturbation and simulation screens.md:98"),
    "LICENCE_BLOCKED": ("licence_forbids", "S13 - Perturbation and simulation screens.md:99"),
    "DECODER_MISMATCH": ("input_out_of_domain", "S13 - Perturbation and simulation screens.md:101"),
    "ASOF_UNSATISFIABLE": ("input_out_of_domain", "S13 - Perturbation and simulation screens.md:101"),
    "UPSTREAM": ("upstream_abstained", "S13 - Perturbation and simulation screens.md:101"),
    "CREDITS": ("insufficient_credits", "S13 - Perturbation and simulation screens.md:101"),
}
# Codes whose A10 reason a spec leaves open (V01 F15: "settle the new reasons"). My picks, used only with allow_inferred=True; each is the nearest
# existing reason. S02's six codes and S01's codes have no stated reason at all and stay unmapped.
INFERRED_CODE_REASONS: dict[str, tuple[str, str]] = {
    "CRITERIA_CONFLICT": ("evidence_conflict", "S04 line 110 proposes a new reason; S09 adds evidence_conflict (V01 F15), the nearest existing one"),
    "inseparable_candidates": ("ambiguous_mapping", "S05 proposes this reason without naming an A10 reason"),
    "no_structure": ("no_evidence_found", "S10 detail_code table"),
    "coverage_gap_unpredictable": ("sequence_too_long", "S10 detail_code table"),
    "variant_residue_mismatch": ("ambiguous_mapping", "S10 detail_code table"),
    "low_structural_confidence": ("below_threshold", "S10 detail_code table"),
    "disordered_region": ("below_threshold", "S10 detail_code table"),
    "no_site_above_threshold": ("no_evidence_found", "S10 detail_code table"),
    "use_restricted_input": ("licence_forbids", "S10 detail_code table"),
}
_REASONS = {r.value for r in AbstentionReason}


@dataclass(frozen=True)
class Converted:
    """The result of `to_abstention`: an `Abstention`, or a `Denial` when the reason is a denial reason. `notes` list what could not be carried over."""

    shape: str
    abstention: Optional[Abstention]
    denial: Optional[Denial]
    notes: tuple[str, ...] = ()

    @property
    def kind(self) -> str:
        """`abstention` or `denial`."""
        return "abstention" if self.abstention is not None else "denial"


def detect_shape(obj: Any) -> str:
    """The shape key of an abstention-like mapping, judged by its field names. Raises `ConversionError("SHAPE_UNKNOWN")` when no shape fits."""
    if not isinstance(obj, Mapping):
        raise ConversionError("NOT_AN_ABSTENTION", "not a mapping")
    keys = set(obj)
    if "answered" in keys and {"reason", "detail_code", "message"} <= keys:
        return "reason_detail_code"
    if {"reason", "detail"} <= keys and not keys & {"message", "detail_code"}:
        return "a10"
    if {"reason", "detail_code", "message"} <= keys and "code" not in keys:
        return "reason_detail_code"
    if {"code", "reason", "message"} <= keys:
        return "code_reason_message_resolves"
    if {"code", "message"} <= keys:
        return "code_message_resolves" if "resolves_with" in keys else "code_message"
    raise ConversionError("SHAPE_UNKNOWN", "the field names fit none of the five shapes")


def _resolve_reason(obj: Mapping, shape: str, code: Optional[str], reasons: Mapping[str, tuple[str, str]], allow_inferred: bool) -> str:
    """The A10 reason (or denial reason) of an abstention: the one it states, checked against the table, or else the table's entry for its code."""
    stated = obj.get("reason") if shape in ("a10", "code_reason_message_resolves", "reason_detail_code") else None
    hit = reasons.get(code) if code is not None else None
    if hit is None and allow_inferred and code is not None:
        hit = INFERRED_CODE_REASONS.get(code)
    if stated is None:
        if hit is None:
            raise ConversionError("CODE_UNMAPPED", "the code has no entry in the reason table; pass code_reasons to map it")
        return hit[0]
    if not isinstance(stated, str):
        raise ConversionError("REASON_UNKNOWN", "the stated reason is not a string")
    if stated not in _REASONS and stated not in _DENIAL_REASONS:
        # S05 style: the stated word is itself a spec code (nota_leads, calibration_void)
        by_word = reasons.get(stated) or (INFERRED_CODE_REASONS.get(stated) if allow_inferred else None)
        if by_word is None:
            raise ConversionError("REASON_UNKNOWN", "the stated reason is not an A10 reason and has no table entry")
        stated = by_word[0]
    if hit is not None and hit[0] != stated:
        raise ConversionError("REASON_CONFLICT", "the stated reason disagrees with the table entry for the code")
    return stated


def _clean_actions(items: Any, notes: list[str]) -> list[ResolveWith]:
    out: list[ResolveWith] = []
    for item in items if isinstance(items, (list, tuple)) else []:
        action = item.get("action") if isinstance(item, Mapping) else item
        if not (isinstance(action, str) and _TOKEN.match(action)):
            notes.append("RESOLVES_WITH_ITEM_DROPPED")
            continue
        quantity = item.get("quantity") if isinstance(item, Mapping) else None
        if quantity is not None and (isinstance(quantity, bool) or not isinstance(quantity, (int, float)) or quantity < 0 or not math.isfinite(quantity)):
            notes.append("QUANTITY_DROPPED")
            quantity = None
        out.append(ResolveWith(action=action, quantity=quantity))
    return out[:8]


def _statistic(raw: Any, notes: list[str]) -> Optional[dict[str, float]]:
    if raw is None:
        return None
    if not isinstance(raw, Mapping) or len(raw) > 16:
        notes.append("STATISTIC_DROPPED")
        return None
    clean: dict[str, float] = {}
    for key, value in raw.items():
        if isinstance(key, str) and _STAT_KEY.match(key) and isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
            clean[key] = float(value)
        else:
            notes.append("STATISTIC_DROPPED")
            return None
    return clean


def to_abstention(
    obj: Any,
    *,
    stage: Optional[str] = None,
    shape: Optional[str] = None,
    code_reasons: Optional[Mapping[str, tuple[str, str]]] = None,
    allow_inferred: bool = False,
) -> Converted:
    """Convert an abstention-like mapping of any of the five shapes into IMP01's `Abstention` (or a `Denial` for `licence_forbids` and `insufficient_credits`).

    The shape is detected from the field names unless `shape` or a known `stage` ("S01" to "S13") names it; a stage that names a shape which the
    fields contradict is `SHAPE_UNKNOWN`. A reason comes from the object when it states one, else from `CODE_REASONS` (plus `code_reasons`, plus
    `INFERRED_CODE_REASONS` when `allow_inferred`); a code with no entry raises `CODE_UNMAPPED`. A message that fails IMP01's identifier screen is replaced by a
    fixed sentence (the abstention is kept, the text is not). Nothing is ever turned into a result.
    """
    if stage in NO_ABSTENTION_STAGES:
        raise ConversionError("NOT_AN_ABSTENTION", "this stage never abstains")
    found = detect_shape(obj)
    expected = shape or (STAGE_SHAPE.get(stage) if stage is not None else None)
    if expected is not None and expected not in SHAPES:
        raise ConversionError("SHAPE_UNKNOWN", "the named shape is not one of the five")
    if expected is not None and expected != found and not (expected == "code_message_resolves" and found == "code_message"):  # resolves_with may be left out
        raise ConversionError("SHAPE_UNKNOWN", "the fields do not fit the shape that was named")
    known = set(SHAPES[found].fields)
    if found in ("a10", "reason_detail_code"):
        known |= {"answered", "stopped_at", "next_evidence", "code", "resolves_with"}
    notes: list[str] = ["UNKNOWN_FIELDS_IGNORED"] if set(obj) - known else []
    table = {**CODE_REASONS, **(dict(code_reasons) if code_reasons else {})}
    raw_code = obj.get("detail_code") if found == "reason_detail_code" else obj.get("code")
    code = raw_code if isinstance(raw_code, str) and _CODE.match(raw_code) else None
    if raw_code is not None and code is None:
        notes.append("CODE_DROPPED")
    reason = _resolve_reason(obj, found, code, table, allow_inferred)
    text = obj.get("detail") if found == "a10" else obj.get("message")
    detail = text if isinstance(text, str) and text.strip() else (code or reason)
    if len(detail) > MAX_DETAIL:
        detail = detail[:MAX_DETAIL]
        notes.append("DETAIL_TRUNCATED")
    statistic = _statistic(obj.get("statistic"), notes) if found == "a10" else None
    actions = _clean_actions(obj.get("resolves_with"), notes) if "resolves_with" in obj else []
    if found == "a10" and obj.get("next_action") is not None:
        action = obj["next_action"]
        if isinstance(action, str) and _TOKEN.match(action):
            actions = actions or _clean_actions([action], notes)
        else:
            notes.append("NEXT_ACTION_NOT_A_TOKEN")
    elif found == "reason_detail_code" and "next_evidence" in obj and "resolves_with" not in obj:
        actions = _clean_actions(obj.get("next_evidence"), notes)
    for attempt in (detail, f"{code or reason}: detail withheld by the identifier screen"):
        try:
            if reason in _DENIAL_REASONS:
                return Converted(found, None, Denial(code=reason, detail=attempt, resolves_with=actions), tuple(sorted(set(notes))))
            return Converted(
                found, Abstention(reason=AbstentionReason(reason), detail=attempt, code=code, statistic=statistic, resolves_with=actions), None,
                tuple(sorted(set(notes))),
            )
        except ValidationError:
            notes.append("DETAIL_WITHHELD")
    raise ConversionError("NOT_AN_ABSTENTION", "the object could not be built as an abstention")


def from_abstention(item: Any, shape: str) -> dict[str, Any]:
    """Write an `Abstention` (or a `Denial`) in one of the five shapes. Fields the shape has no slot for are dropped; the result is always abstention-shaped."""
    if shape not in SHAPES:
        raise ConversionError("SHAPE_UNKNOWN", "the named shape is not one of the five")
    if isinstance(item, Abstention):
        reason, detail, code, statistic, actions = item.reason.value, item.detail, item.code, item.statistic, item.resolves_with
    elif isinstance(item, Denial):
        reason, detail, code, statistic, actions = item.code, item.detail or item.code, item.code, None, item.resolves_with
    else:
        raise ConversionError("NOT_AN_ABSTENTION", "only an Abstention or a Denial can be written out")
    items = [{"action": a.action, "quantity": a.quantity} for a in actions]
    label = code if code is not None else reason.upper()
    if shape == "a10":
        return {"reason": reason, "detail": detail, "statistic": statistic, "next_action": ", ".join(a.action for a in actions) or None}
    if shape == "code_message_resolves":
        return {"code": label, "message": detail, "resolves_with": items}
    if shape == "code_reason_message_resolves":
        return {"code": label, "reason": reason, "message": detail, "resolves_with": items}
    if shape == "reason_detail_code":
        return {"reason": reason, "detail_code": label, "message": detail, "resolves_with": items}
    return {"code": label, "message": detail}


# ---- status words ----------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class StatusMap:
    """A status word mapped to A10's status and, for SUCCEEDED, how complete the answer is. `inferred` marks mappings a spec does not state."""

    status: StageStatus
    completeness: Optional[str]
    inferred: bool
    source: str


_S = StageStatus
# word (lower case) -> (status, completeness, inferred, where the word comes from). The inferred rows pick the less positive reading.
STATUS_WORDS: dict[str, tuple[StageStatus, Optional[str], bool, str]] = {
    "succeeded": (_S.SUCCEEDED, "complete", False, "A10 2.3"),
    "abstained": (_S.ABSTAINED, None, False, "A10 2.3; S03, S04, S05, S07 verdict"),
    "skipped": (_S.SKIPPED, None, False, "A10 2.3; S05, S07 verdict; S08, S13"),
    "failed": (_S.FAILED, None, False, "A10 2.3"),
    "blocked": (_S.BLOCKED, None, False, "A10 2.3"),
    "denied": (_S.DENIED, None, False, "A10 2.3; S08, S13"),
    "cancelled": (_S.CANCELLED, None, False, "SF6 4.1"),
    "complete": (_S.SUCCEEDED, "complete", False, "S03, S04, S05, S07 verdict"),
    "partial": (_S.SUCCEEDED, "partial", False, "S03, S04, S05, S07 verdict"),
    "answered": (_S.SUCCEEDED, "complete", False, "S08, S13"),
    "completed": (_S.SUCCEEDED, "complete", False, "S14"),
    "proceed": (_S.SUCCEEDED, "complete", False, "S01 verdict, S09 decision"),
    "pass": (_S.SUCCEEDED, "complete", False, "S02"),
    "abstain": (_S.ABSTAINED, None, False, "S01 verdict, S09 and S11 decision"),
    "ranked": (_S.SUCCEEDED, "complete", False, "S11 decision"),
    "proceed_with_flags": (_S.SUCCEEDED, "partial", True, "S09 decision (flags read as a caveat, so partial)"),
    "ranked_with_flags": (_S.SUCCEEDED, "partial", True, "S11 decision (flags read as a caveat, so partial)"),
    "no_modality_fit": (_S.SKIPPED, None, True, "S09 decision (no downstream work follows; read as skipped)"),
    "not_applicable": (_S.SKIPPED, None, True, "S11 decision (read as skipped)"),
}
NON_TERMINAL = frozenset({_S.PENDING, _S.READY, _S.RUNNING, _S.CANCELLING})
_RANK = {"complete": 4, "partial": 3, _S.ABSTAINED: 2, _S.SKIPPED: 1, _S.BLOCKED: 1, _S.DENIED: 1, _S.CANCELLED: 1, _S.FAILED: 0}


def normalise_status(word: Any) -> StatusMap:
    """A status word of any spec (A10, S01 to S14 verdicts and decisions) as A10's status plus completeness. An unknown or non-terminal word raises."""
    if not isinstance(word, str):
        raise ConversionError("STATUS_UNMAPPED", "a status word must be a string")
    key = word.lower()
    if key in ("pending", "ready", "running", "cancelling"):
        raise ConversionError("NOT_TERMINAL", "a stage that has not finished has no exportable status")
    if key not in STATUS_WORDS:
        raise ConversionError("STATUS_UNMAPPED", "the status word is not in the table")
    status, completeness, inferred, source = STATUS_WORDS[key]
    return StatusMap(status, completeness, inferred, source)


def positivity(status: Any, completeness: Optional[str] = None) -> int:
    """How positive an outcome is: complete answer 4, partial answer 3, abstained 2, skipped, blocked, denied or cancelled 1, failed 0."""
    state = StageStatus(status)
    if state in NON_TERMINAL:
        raise ConversionError("NOT_TERMINAL", "a stage that has not finished has no position in the cascade")
    if state is StageStatus.SUCCEEDED:
        return _RANK["partial"] if completeness == "partial" else _RANK["complete"]
    return _RANK[state]


# ---- the risk ledger, stage entries and the cascade check ------------------------------------------------------------------

LEDGER_FIELDS = ("stage", "guarantee", "stratum", "n_cal", "alpha_spent", "calibration_asof")  # S15 `RiskLedger` (calibration_asof PROPOSED)
GUARANTEES = ("stratum", "marginal", "class_conditional", "gate", "curated_assertion", "none")


def _ledger(raw: Any, notes: list[str]) -> Optional[dict[str, Any]]:
    if raw is None:
        return None
    if not isinstance(raw, Mapping):
        raise ConversionError("LEDGER_INVALID", "a ledger is a mapping")
    out: dict[str, Any] = {}
    for key, value in raw.items():
        if key not in LEDGER_FIELDS:
            notes.append("ledger." + (key if isinstance(key, str) and _STAT_KEY.match(key) else "<invalid_key>"))
            continue
        out[key] = value
    guarantee, stratum, n_cal, alpha, asof = (out.get(k) for k in ("guarantee", "stratum", "n_cal", "alpha_spent", "calibration_asof"))
    ok = (
        (guarantee is None or guarantee in GUARANTEES)
        and (stratum is None or (isinstance(stratum, str) and _STRATUM.match(stratum) is not None))
        and (n_cal is None or (isinstance(n_cal, int) and not isinstance(n_cal, bool) and n_cal >= 0))
        and (alpha is None or (isinstance(alpha, (int, float)) and not isinstance(alpha, bool) and math.isfinite(alpha) and 0 <= alpha <= 1))
        and (asof is None or (isinstance(asof, str) and _DATE.match(asof) is not None))
        and (out.get("stage") is None or (isinstance(out.get("stage"), str) and _TOKEN.match(out["stage"]) is not None))
    )
    if not ok:
        raise ConversionError("LEDGER_INVALID", "a ledger field is outside the S15 vocabulary")
    return dict(sorted(out.items()))


@dataclass(frozen=True)
class StageExport:
    """`entries` (one per stage, in the order given) and `loss_manifest` (fields that could not travel: names and reasons only)."""

    entries: list[dict[str, Any]]
    loss_manifest: list[dict[str, str]]


def _as_converted(raw: Any, allow_inferred: bool, code_reasons: Optional[Mapping[str, tuple[str, str]]]) -> Converted:
    if isinstance(raw, Abstention):
        return Converted("a10", raw, None)
    if isinstance(raw, Denial):
        return Converted("a10", None, raw)
    if isinstance(raw, Mapping) and "code" in raw and not keys_of_an_abstention(raw):
        notes: list[str] = []
        code = raw.get("code")
        detail = raw.get("detail")
        if not (isinstance(code, str) and re.match(r"^[A-Za-z][A-Za-z0-9_.-]{2,63}$", code)):
            raise ConversionError("NOT_AN_ABSTENTION", "a denial needs a code")
        try:
            text = detail if isinstance(detail, str) and detail.strip() else None
            denial = Denial(code=code, detail=text, resolves_with=_clean_actions(raw.get("resolves_with"), notes))
        except ValidationError:
            denial = Denial(code=code, resolves_with=_clean_actions(raw.get("resolves_with"), notes))
            notes.append("DETAIL_WITHHELD")
        return Converted("denial", None, denial, tuple(sorted(set(notes))))
    return to_abstention(raw, allow_inferred=allow_inferred, code_reasons=code_reasons)


def keys_of_an_abstention(raw: Mapping[str, Any]) -> bool:
    """True when a mapping has the field names of one of the five abstention shapes (so it is not an IMP01 `Denial` dump)."""
    try:
        detect_shape(raw)
    except ConversionError:
        return False
    return True


def export_stage_entries(
    stages: Sequence[Mapping[str, Any]], *, allow_inferred: bool = False, code_reasons: Optional[Mapping[str, tuple[str, str]]] = None
) -> StageExport:
    """Turn stage records into sidecar entries that obey the cascade property by construction.

    A stage record is a mapping with `stage` (a token), `status` (any word `normalise_status` knows), and optionally `abstention` or `denial` (any of the five
    shapes, or an IMP01 object), `item_abstentions` (item-level abstentions inside a SUCCEEDED stage), `ledger` (S15 fields), `unit_of_analysis` (proposed),
    `output_hash` (bare hex of the payload, for `result_ref`). Rules: SUCCEEDED carries `completeness` (downgraded to `partial` when item-level abstentions
    exist) and `result_ref`; ABSTAINED needs an abstention and DENIED a denial (or a denial-reason abstention); SKIPPED, BLOCKED, FAILED and CANCELLED carry no
    completeness and no `result_ref`. A stage that has not finished raises `NOT_TERMINAL`.
    """
    entries: list[dict[str, Any]] = []
    manifest: list[dict[str, str]] = []
    for record in stages:
        stage = record.get("stage")
        if not (isinstance(stage, str) and _TOKEN.match(stage)):
            raise ConversionError("STAGE_INVALID", "a stage name is a lower-case token")
        mapped = normalise_status(record.get("status"))
        if mapped.inferred and not allow_inferred:
            raise ConversionError("STATUS_UNMAPPED", "this status word has only an inferred mapping; pass allow_inferred=True")
        status = mapped.status
        entry: dict[str, Any] = {"stage": stage, "status": status.value}
        notes: list[str] = []
        converted: Optional[Converted] = None
        raw = record.get("abstention") if record.get("abstention") is not None else record.get("denial")
        if raw is not None:
            converted = _as_converted(raw, allow_inferred, code_reasons)
            notes += [f"{stage}.abstention.{n}" for n in converted.notes]
        if status is StageStatus.SUCCEEDED:
            completeness = mapped.completeness
            if record.get("item_abstentions"):
                completeness = "partial"
            entry["completeness"] = completeness
            if isinstance(record.get("output_hash"), str):
                entry["result_ref"] = record["output_hash"]
        elif status is StageStatus.ABSTAINED:
            if converted is None or converted.abstention is None:
                raise ConversionError("ABSTENTION_MISSING", "an abstained stage must come with its abstention")
            entry["abstention"] = converted.abstention.model_dump(mode="json")
        elif status is StageStatus.DENIED:
            if converted is None or converted.denial is None:
                raise ConversionError("ABSTENTION_MISSING", "a denied stage must come with its denial")
            entry["denial"] = converted.denial.model_dump(mode="json")
        elif converted is not None and converted.abstention is not None:
            entry["abstention"] = converted.abstention.model_dump(mode="json")  # a skipped or blocked stage may say why
        ledger = _ledger(record.get("ledger"), notes)
        if ledger is not None:
            entry["ledger"] = ledger
        unit = record.get("unit_of_analysis")
        if unit is not None:
            if not (isinstance(unit, str) and _TOKEN.match(unit)):
                raise ConversionError("LEDGER_INVALID", "a unit of analysis is a lower-case token")
            entry["unit_of_analysis"] = unit
        manifest += [{"field": n, "reason": "not_carried"} for n in sorted(set(notes))]
        entries.append(entry)
    return StageExport(entries=entries, loss_manifest=manifest)


def check_cascade(source: Sequence[Mapping[str, Any]], exported: Sequence[Mapping[str, Any]], *, allow_inferred: bool = False) -> list[str]:
    """Violations of the cascade property between stage records and exported entries; an empty list means none.

    Codes (each followed by the stage name, a token, and nothing else): `CASCADE_ENTRY_ADDED`, `CASCADE_ENTRY_MISSING`, `CASCADE_STATUS_UP`,
    `CASCADE_PAYLOAD_FROM_NON_ANSWER`, `CASCADE_COMPLETENESS_UP`, `CASCADE_ABSTENTION_DROPPED`, `CASCADE_LEDGER_CHANGED`.
    """
    problems: list[str] = []
    by_stage = {str(r.get("stage")): r for r in source}
    seen: set[str] = set()
    for entry in exported:
        name = str(entry.get("stage"))
        seen.add(name)
        record = by_stage.get(name)
        if record is None:
            problems.append(f"CASCADE_ENTRY_ADDED {name}")
            continue
        mapped = normalise_status(record.get("status"))
        source_completeness = "partial" if record.get("item_abstentions") else mapped.completeness
        source_rank = positivity(mapped.status, source_completeness)
        entry_status = StageStatus(entry["status"])
        if positivity(entry_status, entry.get("completeness")) > source_rank:
            problems.append(f"CASCADE_STATUS_UP {name}")
        if entry.get("result_ref") is not None and mapped.status is not StageStatus.SUCCEEDED:
            problems.append(f"CASCADE_PAYLOAD_FROM_NON_ANSWER {name}")
        if entry_status is StageStatus.SUCCEEDED and entry.get("completeness") == "complete" and source_completeness == "partial":
            problems.append(f"CASCADE_COMPLETENESS_UP {name}")
        if (mapped.status is StageStatus.ABSTAINED and not entry.get("abstention")) or (mapped.status is StageStatus.DENIED and not entry.get("denial")):
            problems.append(f"CASCADE_ABSTENTION_DROPPED {name}")
        wanted = _ledger(record.get("ledger"), [])
        if (entry.get("ledger") or None) != (wanted or None):
            problems.append(f"CASCADE_LEDGER_CHANGED {name}")
    problems += [f"CASCADE_ENTRY_MISSING {name}" for name in sorted(set(by_stage) - seen)]
    return problems


def entries_hash(entries: Sequence[Mapping[str, Any]]) -> str:
    """Bare hex SHA-256 of the canonical JSON of the entries (IMP01's canonical form)."""
    return sha256_hex(list(entries))


__all__ = [
    "CODE_REASONS", "FINDING", "GUARANTEES", "INFERRED_CODE_REASONS", "LEDGER_FIELDS", "NO_ABSTENTION_STAGES", "SHAPES", "STAGE_SHAPE", "STATUS_WORDS",
    "Converted",
    "ConversionError", "Shape", "StageExport", "StatusMap", "check_cascade", "detect_shape", "entries_hash", "export_stage_entries", "from_abstention",
    "normalise_status", "positivity", "to_abstention",
]
