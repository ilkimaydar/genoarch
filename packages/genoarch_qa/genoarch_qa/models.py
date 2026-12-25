"""Typed contracts of the SL10 quality gate: `GoldenCase` and its manifest, `GateVerdict`, and the leakage record.

Sources: `SL10 - Quality assurance and release management.md` section 2 (contract), 4.1 (golden suite), 5 (exact message), 7 (failure modes)
and 8.2 (leakage guard), and the three SL10 example files. Every cross-field rule has an id (GC-nn, GV-nn, LK-nn) and a wording in
`QA_RULES`; the JSON Schema states the shape and lists the rules beside it (see `export.py`).
"""
from __future__ import annotations

import math
from typing import Annotated, Any, Literal, Optional

from pydantic import Field, JsonValue, StrictBool, StrictInt, StringConstraints, field_validator, model_validator
from pydantic_core import PydanticCustomError

from . import rules
from ._base import FiniteFloat, HashRef, Ident, IsoDate, Measured, Share, ShortText, SignedShare, StrictModel, Text, screen_free_text
from .constants import A10_REASONS, INTERVENTION_KINDS, LABEL_TYPES, PROPOSED_REASONS
from .paths import ends_with_slice, parse_path

GC_RULES: dict[str, str] = {
    "GC-01": "T1 cases are invented (synthetic, with an input_ref and no source_ref); T2 and T3 cases are by reference (a source_ref, no content)",
    "GC-02": "a T3 case needs an asof date and a replay block; no other tier has a replay block",
    "GC-03": "expected needs an output_hash or at least one field rule",
    "GC-04": "abs_tol rules carry a finite non-negative abs_tol and a number; exact and rank_set rules carry none; rank_set takes distinct items",
    "GC-05": "a case with use accuracy names its leakage record (SL10 section 2)",
    "GC-06": "a class C or D case stores no field values, only a hash (SL10 section 12: no class C or D bodies in fixtures)",
    "GC-07": "a case that is not synthetic carries full-length hashes",
    "GC-08": "free text must not look like an email address, government number or record number",
    "GC-09": "field paths within one case are distinct",
    "GC-10": "case ids are distinct within a manifest",
    "GC-11": "the abstention code map has one entry per (stage, stage_code) and every reason is an A10 reason or one of V01 F15's proposed ones",
    "GC-12": "one tag per resource in an evaluation: every source_ref of a resource carries the manifest pin's tag (SL10 section 7)",
    "GC-13": "field paths must follow the path grammar (keys, [index], a closing [a:b] slice)",
}
GV_RULES: dict[str, str] = {
    "GV-01": "a NOT_RUN or BLOCKED row carries a reason code; no other row does",
    "GV-02": "a NOT_RUN or BLOCKED row carries no measured value; every other row carries one",
    "GV-03": "a row's status must be one its class allows (FALLBACK only for fail_closed; report_only rows are REPORTED or NOT_RUN)",
    "GV-04": "a BLOCKED row's reason code is LABELS_UNOBTAINABLE",
    "GV-05": "criterion ids are distinct within a verdict",
    "GV-06": "a verdict has at least one row",
    "GV-07": "the verdict equals the one the SL10 rules give for the rows and the golden diff",
    "GV-08": "an ABSTAINED_NO_DECISION verdict carries the exact SL10 section 5 message for its first abstaining row and a resolved_by; others carry neither",
    "GV-09": "verdict_rules names exactly RELEASE, HOLD and ABSTAINED_NO_DECISION",
}
LK_RULES: dict[str, str] = {
    "LK-01": "record ids are distinct within a file",
    "LK-02": "overlap_share_difference equals evaluation_share minus calibration_share",
    "LK-03": "per_stratum_ece_reported true needs an ECE metric in the stratified metrics",
    "LK-04": "the stored guard_result equals the one the record's own contents give (SL10 section 8.2 items 1 to 5)",
    "LK-05": "a LEAKAGE_UNSTRATIFIED result carries the exact abstention message and a resolved_by; other results carry neither",
}
QA_RULES: dict[str, str] = {**GC_RULES, **GV_RULES, **LK_RULES}


def _fail(rule_id: str) -> PydanticCustomError:
    return PydanticCustomError(rule_id, QA_RULES[rule_id])


def _is_number(value: Any) -> bool:
    """A JSON number: an int of any size, or a finite float. A bool is not a number."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return isinstance(value, int) or math.isfinite(value)


# ---------------------------------------------------------------------------------------------------------------- golden cases
FieldPath = Annotated[str, StringConstraints(min_length=1, max_length=120, pattern=r"^[A-Za-z_][A-Za-z0-9_.\[\]:]*$")]


class FieldRule(StrictModel):
    """One per-field comparison rule of a golden case: `exact`, `abs_tol` or `rank_set` (SL10 section 2)."""

    path: FieldPath
    rule: Literal["exact", "abs_tol", "rank_set"]
    value: JsonValue
    abs_tol: Optional[Annotated[float, Field(ge=0.0, allow_inf_nan=False)]] = None

    @field_validator("path")
    @classmethod
    def _path_grammar(cls, path: str) -> str:
        try:
            parse_path(path)
        except ValueError as exc:
            raise _fail("GC-13") from exc
        return path

    @model_validator(mode="after")
    def _rule_shape(self) -> "FieldRule":
        if self.rule == "abs_tol":
            if self.abs_tol is None or not _is_number(self.value):
                raise _fail("GC-04")
        else:
            if self.abs_tol is not None:
                raise _fail("GC-04")
            if self.rule == "rank_set":
                items = self.value
                if not isinstance(items, list) or len({_stable(item) for item in items}) != len(items):
                    raise _fail("GC-04")
        return self


def _stable(item: Any) -> str:
    """A hashable stand-in for a JSON value (used to test that list items are distinct)."""
    import json

    return json.dumps(item, sort_keys=True, separators=(",", ":"))


class Expected(StrictModel):
    """What a golden case must reproduce: a canonical `output_hash`, per-field rules, or both."""

    output_hash: Optional[HashRef] = None
    fields: list[FieldRule] = Field(default_factory=list, max_length=200)


class SourceRef(StrictModel):
    """A pinned public case by reference (no content copied): resource, tag, id and sha256."""

    resource: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{1,47}$")]
    tag: ShortText
    id: ShortText
    sha256: HashRef


class Replay(StrictModel):
    """T3 as-of replay: the run count, what must match, and the R0 integrity check (SL10 section 4.1)."""

    runs: Annotated[StrictInt, Field(ge=1, le=100)]
    must_match: Literal["output_hash"]
    integrity_check: Optional[ShortText] = None


class GoldenCase(StrictModel):
    """One golden case (SL10 section 2). `spec_hash` is optional because the SL10 example cases omit it."""

    case_id: Ident
    tier: Literal["T1", "T2", "T3"]
    synthetic: StrictBool
    input_ref: Optional[ShortText] = None
    source_ref: Optional[SourceRef] = None
    spec_hash: Optional[HashRef] = None
    stage_scope: list[Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9]{1,7}$")]] = Field(min_length=1, max_length=20)
    asof: Optional[IsoDate] = None
    replay: Optional[Replay] = None
    expected: Expected
    licence_class: Literal["A", "B", "C", "D"]
    use: Literal["regression_only", "accuracy"]
    leakage_record_id: Optional[Ident] = None
    approved_by: list[ShortText] = Field(min_length=1, max_length=5)
    approved_on: IsoDate
    note: Optional[ShortText] = None

    @field_validator("input_ref", "note")
    @classmethod
    def _no_identifier(cls, text: Optional[str]) -> Optional[str]:
        try:
            return screen_free_text(text)
        except ValueError as exc:
            raise _fail("GC-08") from exc

    @model_validator(mode="after")
    def _cross_field(self) -> "GoldenCase":
        if self.tier == "T1":
            if not self.synthetic or self.input_ref is None or self.source_ref is not None:
                raise _fail("GC-01")
        elif self.source_ref is None:
            raise _fail("GC-01")
        if self.tier == "T3":
            if self.asof is None or self.replay is None:
                raise _fail("GC-02")
        elif self.replay is not None:
            raise _fail("GC-02")
        if self.expected.output_hash is None and not self.expected.fields:
            raise _fail("GC-03")
        if self.use == "accuracy" and self.leakage_record_id is None:
            raise _fail("GC-05")
        if self.licence_class in ("C", "D") and self.expected.fields:
            raise _fail("GC-06")
        if not self.synthetic:
            hashes = [self.expected.output_hash, self.spec_hash, self.source_ref.sha256 if self.source_ref else None]
            if any(h is not None and not _full_hash(h) for h in hashes):
                raise _fail("GC-07")
        paths = [f.path for f in self.expected.fields]
        if len(set(paths)) != len(paths):
            raise _fail("GC-09")
        return self


def _full_hash(value: str) -> bool:
    bare = value[7:] if value.startswith("sha256:") else value
    return len(bare) == 64 and all(c in "0123456789abcdef" for c in bare)


class AbstentionMapEntry(StrictModel):
    """One row of the single abstention-code map (V01 F15): a stage's own code and the A10 reason it stands for."""

    stage: Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9._]{1,15}$")]
    stage_code: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{1,63}$")]
    a10_reason: str


class ManifestPin(StrictModel):
    """A pinned public resource of the golden suite (SL10 section 3): tag and hash."""

    tag: ShortText
    sha256: HashRef


class GoldenManifest(StrictModel):
    """The golden manifest: pins, tiers, cases, the abstention-code map and the rules the suite follows (`golden_manifest_synthetic.json`)."""

    label: Text = Field(alias="_label")
    manifest_version: ShortText
    pins: dict[Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{1,47}$")], ManifestPin]
    tiers: dict[Literal["T1", "T2", "T3"], Text]
    cases: list[GoldenCase] = Field(min_length=1, max_length=2000)
    abstention_code_map: list[AbstentionMapEntry] = Field(default_factory=list, max_length=500)
    rules: list[Text] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def _manifest_rules(self) -> "GoldenManifest":
        ids = [c.case_id for c in self.cases]
        if len(set(ids)) != len(ids):
            raise _fail("GC-10")
        keys = [(e.stage, e.stage_code) for e in self.abstention_code_map]
        allowed = set(A10_REASONS) | set(PROPOSED_REASONS)
        if len(set(keys)) != len(keys) or any(e.a10_reason not in allowed for e in self.abstention_code_map):
            raise _fail("GC-11")
        for case in self.cases:
            ref = case.source_ref
            if ref is not None and ref.resource in self.pins and ref.tag != self.pins[ref.resource].tag:
                raise _fail("GC-12")
        by_resource: dict[str, set[str]] = {}
        for case in self.cases:
            if case.source_ref is not None:
                by_resource.setdefault(case.source_ref.resource, set()).add(case.source_ref.tag)
        if any(len(tags) > 1 for tags in by_resource.values()):
            raise _fail("GC-12")
        return self


# ------------------------------------------------------------------------------------------------------------------ gate verdict
ClassName = Literal["blocker", "fail_closed", "blocked_allowed", "report_only"]
StatusName = Literal["PASS", "FAIL", "FALLBACK", "BLOCKED", "NOT_RUN", "REPORTED"]
ReasonName = Literal["NOT_RUN", "PIN_DRIFT", "LABELS_UNOBTAINABLE", "OWNER_INPUT_MISSING", "LEAKAGE_UNSTRATIFIED", "SNAPSHOT_UNAPPROVED"]
VerdictName = Literal["RELEASE", "HOLD", "ABSTAINED_NO_DECISION"]


class ThresholdRef(StrictModel):
    """Where a threshold comes from: spec, section, the text copied from it, and optionally a version (SL10 section 2)."""

    spec: Annotated[str, StringConstraints(pattern=r"^(S[0-9]{2}|SB[0-9]{1,2}|SL[0-9]{2}|SF[0-9]|SX[0-9]|SG[0-9]|ENG[0-9]{2})$")]
    section: Annotated[str, StringConstraints(pattern=r"^[0-9]{1,2}(\.[0-9]{1,2})?$")]
    text: Text
    version: Optional[ShortText] = None


class GateRow(StrictModel):
    """One criterion's result in a verdict (SL10 section 2). A stale or missing measurement is NOT_RUN with a reason code, never a carried value."""

    criterion_id: Ident
    class_: ClassName = Field(alias="class")
    alpha: Optional[Annotated[float, Field(gt=0.0, lt=1.0, allow_inf_nan=False)]] = None
    measured: Measured = None
    threshold_ref: ThresholdRef
    status: StatusName
    reason_code: Optional[ReasonName] = None
    note: Optional[ShortText] = None

    @field_validator("note")
    @classmethod
    def _no_identifier(cls, text: Optional[str]) -> Optional[str]:
        return screen_free_text(text)

    @model_validator(mode="after")
    def _status_rules(self) -> "GateRow":
        unmeasured = self.status in ("NOT_RUN", "BLOCKED")
        if unmeasured != (self.reason_code is not None):
            raise _fail("GV-01")
        if unmeasured != (self.measured is None):
            raise _fail("GV-02")
        if self.status not in rules.LEGAL_STATUSES[self.class_]:
            raise _fail("GV-03")
        if self.status == "BLOCKED" and self.reason_code != "LABELS_UNOBTAINABLE":
            raise _fail("GV-04")
        return self

    def as_tuple(self) -> tuple[str, str, str, Optional[str]]:
        """(criterion_id, class, status, reason code), the form the pure rules take."""
        return (self.criterion_id, self.class_, self.status, self.reason_code)


class GoldenDiff(StrictModel):
    """Counts of golden cases by outcome (SL10 section 2)."""

    identical: Annotated[StrictInt, Field(ge=0)]
    changed_attributed: Annotated[StrictInt, Field(ge=0)]
    changed_unattributed: Annotated[StrictInt, Field(ge=0)]


class GateVerdict(StrictModel):
    """The gate verdict for one candidate (SL10 section 2)."""

    release_id: Ident
    target: Literal["R1", "R2"]
    pins: dict[ShortText, ShortText]
    rows: list[GateRow] = Field(max_length=500)
    golden_diff: GoldenDiff
    verdict: VerdictName
    message: Optional[Text] = None
    resolved_by: Optional[ShortText] = None

    @model_validator(mode="after")
    def _verdict_rules(self) -> "GateVerdict":
        if not self.rows:
            raise _fail("GV-06")
        ids = [r.criterion_id for r in self.rows]
        if len(set(ids)) != len(ids):
            raise _fail("GV-05")
        if self.verdict != rules.decide((r.as_tuple()[1:] for r in self.rows), self.golden_diff.changed_unattributed):
            raise _fail("GV-07")
        first = rules.first_abstaining([r.as_tuple() for r in self.rows]) if self.verdict == "ABSTAINED_NO_DECISION" else None
        if first is None:
            if self.message is not None or self.resolved_by is not None:
                raise _fail("GV-08")
        elif self.message != rules.abstention_message(first[0], first[3] or "NOT_RUN") or not self.resolved_by:
            raise _fail("GV-08")
        return self


class GateVerdictFile(StrictModel):
    """The layout of `gate_verdict_synthetic.json`: a label, one or more verdicts and the three verdict rules in words."""

    label: Text = Field(alias="_label")
    verdicts: list[GateVerdict] = Field(min_length=1, max_length=50)
    verdict_rules: dict[str, Text]

    @field_validator("verdict_rules")
    @classmethod
    def _three_rules(cls, value: dict[str, str]) -> dict[str, str]:
        if set(value) != {"RELEASE", "HOLD", "ABSTAINED_NO_DECISION"}:
            raise _fail("GV-09")
        return value


# ----------------------------------------------------------------------------------------------------------------- leakage record
def _pct(share: float) -> str:
    text = f"{share * 100:.1f}"
    return text[:-2] if text.endswith(".0") else text


class Declared(StrictModel):
    """SL10 section 8.2 item 1: pins, the unit each split makes disjoint, reference-date rule, label type, date granularity."""

    pins: dict[ShortText, ShortText]
    split_unit_made_disjoint: Optional[ShortText] = None
    reference_date_rule: Optional[ShortText] = None
    label_type: Optional[Literal["latest-release", "as-of"]] = None
    date_granularity: Optional[ShortText] = None


class OwnSourceOverlap(StrictModel):
    """Item 2: the share of cases whose own source paper is cited in the index rows of their own disease."""

    definition: Text
    calibration_share: Share
    evaluation_share: Share
    note: Optional[Text] = None


class StratifiedMetric(StrictModel):
    """Item 3: one headline metric by overlap and no-overlap stratum, with the within-disease contrast where it exists."""

    metric: ShortText
    overlap: Share
    no_overlap: Share
    within_disease_difference: Optional[SignedShare] = None


class ShiftCheck(StrictModel):
    """Item 4: overlap share in calibration versus evaluation slices; the tolerated shift stays UNSET until a first baseline exists."""

    overlap_share_difference: SignedShare
    tolerated_shift: ShortText
    per_stratum_ece_reported: StrictBool


class Intervention(StrictModel):
    """Item 5: the one intervention before any accuracy claim (own-source deletion or an as-of rerun dated before the source)."""

    kind: Literal["none yet", "own_source_deletion", "as_of_rerun"]
    planned: list[ShortText] = Field(default_factory=list, max_length=8)


class GuardResult(StrictModel):
    """What the guard decided: status, what may be published, and whether an accuracy claim or accuracy-use golden cases are allowed."""

    status: Literal["PASS", "PASS_WITH_LABEL", "LEAKAGE_UNSTRATIFIED"]
    may_publish: Text
    accuracy_claim_allowed: Optional[StrictBool] = None
    golden_cases_use: Optional[Literal["regression_only", "accuracy"]] = None
    message: Optional[Text] = None
    resolved_by: Optional[Text] = None


class LeakageRecord(StrictModel):
    """One evaluation's leakage record (SL10 section 8.2): items 1 to 4 are mandatory, item 5 decides whether an accuracy claim is allowed."""

    record_id: Ident
    declared: Declared
    own_source_overlap: Optional[OwnSourceOverlap] = None
    stratified_metrics: list[StratifiedMetric] = Field(default_factory=list, max_length=100)
    shift_check: Optional[ShiftCheck] = None
    intervention: Optional[Intervention] = None
    guard_result: GuardResult

    def missing_items(self) -> list[str]:
        """The parts of SL10 section 8.2 items 1 to 4 that this record lacks, in a fixed order (empty when complete)."""
        missing: list[str] = []
        d = self.declared
        if not d.pins:
            missing.append("1 pins")
        if d.split_unit_made_disjoint in (None, "not stated"):
            missing.append("1 split unit")
        if d.reference_date_rule is None:
            missing.append("1 reference-date rule")
        if d.label_type is None:
            missing.append("1 label type")
        if d.date_granularity is None:
            missing.append("1 date granularity")
        if self.own_source_overlap is None:
            missing.append("2 own-source overlap")
        if not self.stratified_metrics:
            missing.append("3 stratified metrics")
        elif not any(m.within_disease_difference is not None for m in self.stratified_metrics):
            missing.append("3 within-disease contrast")
        if self.shift_check is None:
            missing.append("4 shift check")
        elif not self.shift_check.per_stratum_ece_reported:
            missing.append("4 per-stratum ECE")
        return missing

    def computed_guard(self) -> GuardResult:
        """The guard result that this record's own contents give (the stored `guard_result` must equal it)."""
        if self.missing_items():
            return GuardResult(
                status="LEAKAGE_UNSTRATIFIED", may_publish="nothing",
                message=rules.abstention_message("EVAL-LEAKAGE", "LEAKAGE_UNSTRATIFIED"),
                resolved_by=rules.RESOLVED_BY["LEAKAGE_UNSTRATIFIED"],
            )
        assert self.own_source_overlap is not None and self.declared.label_type is not None  # for the type checker: complete records have both
        if self.intervention is None or self.intervention.kind == "none yet":
            label = f"{self.declared.label_type}, {_pct(self.own_source_overlap.evaluation_share)}% own-source overlap"
            return GuardResult(
                status="PASS_WITH_LABEL", may_publish=f"numbers only as '{label}' beside each headline number",
                accuracy_claim_allowed=False, golden_cases_use="regression_only",
            )
        return GuardResult(
            status="PASS", may_publish=f"numbers with the overlap strata and the {self.intervention.kind} result beside each headline number",
            accuracy_claim_allowed=True, golden_cases_use="accuracy",
        )

    @model_validator(mode="after")
    def _record_rules(self) -> "LeakageRecord":
        if self.own_source_overlap is not None and self.shift_check is not None:
            expected = self.own_source_overlap.evaluation_share - self.own_source_overlap.calibration_share
            if abs(self.shift_check.overlap_share_difference - expected) > 1e-9:
                raise _fail("LK-02")
        if self.shift_check is not None and self.shift_check.per_stratum_ece_reported:
            if not any("ece" in m.metric.lower() for m in self.stratified_metrics):
                raise _fail("LK-03")
        if self.guard_result != self.computed_guard():
            stored, wanted = self.guard_result, self.computed_guard()
            comparable = (stored.status, stored.may_publish, stored.accuracy_claim_allowed, stored.golden_cases_use)
            if comparable != (wanted.status, wanted.may_publish, wanted.accuracy_claim_allowed, wanted.golden_cases_use):
                raise _fail("LK-04")
            raise _fail("LK-05")
        return self


class LeakageRecordFile(StrictModel):
    """The layout of `leakage_record_synthetic.json`: a label and one or more records."""

    label: Text = Field(alias="_label")
    records: list[LeakageRecord] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def _distinct_ids(self) -> "LeakageRecordFile":
        ids = [r.record_id for r in self.records]
        if len(set(ids)) != len(ids):
            raise _fail("LK-01")
        return self


__all__ = [
    "AbstentionMapEntry", "Declared", "Expected", "FieldRule", "FiniteFloat", "GateRow", "GateVerdict", "GateVerdictFile", "GoldenCase",
    "GoldenDiff", "GoldenManifest", "GuardResult", "Intervention", "LABEL_TYPES", "INTERVENTION_KINDS", "LeakageRecord", "LeakageRecordFile",
    "ManifestPin", "OwnSourceOverlap", "QA_RULES", "Replay", "ShiftCheck", "SourceRef", "StratifiedMetric", "ThresholdRef", "ends_with_slice",
]
