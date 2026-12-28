"""The `spec_id` hook of 4a for S04's classify step, the entry forms and the frequency default (backlog SB3-05, owner decision SB3-D2).

`run_4a_default` runs `genoarch_mito_validity.run_4a` under the recorded default of SB3-D2 (DEFAULT_ASSUMED): chrM frequency criteria PM2, BA1 and BS1 are
person-entered until the gnomAD licence question O3 is settled. The result carries a request that names the combining ruleset and the specification
id, the entry
forms for every person-entered criterion, and the assumption rows. `classify_chrm` combines the counted criteria under a combining table that the
CALLER supplies:
the 2015 combining rules are not in any plan file read for this work, so no table is built in and without one the answer is an abstention
(UNVERIFIED, owner step:
supply the table from the published standard and diff it). `admission_dry_run` shows which person-entered items the shipped S04 package (`genoarch_evidence`)
would take today; that path is an open review finding (VER12-012), so this is a report, not a fix.
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Mapping, Optional, Sequence, Tuple

from genoarch_mito_validity import (
    COMBINING_RULESET,
    FORM_FIELDS,
    SPEC_ID,
    Abstention,
    FrequencyTable,
    S4aInput,
    S4aOutput,
    dump,
    make_abstention,
    rule_table,
    run_4a,
)
from pydantic import field_validator

from ._base import NOTICE, Strict, stamp, validate_input
from .assumed import DEFAULT_SETTINGS, AssumptionRow, Settings, assumption_rows

DIRECTIONS = ("pathogenic", "benign")
STRENGTHS = ("supporting", "moderate", "strong", "very_strong", "stand_alone")
PREDICTOR_LISTED = {"protein": "APOGEE", "tRNA": "MitoTIP"}  # SB3 section 4a, [MC20]; no tool for rRNA; access and licence UNVERIFIED


def direction_of(code: str) -> str:
    """`pathogenic` for codes that start with P (PVS1, PS, PM, PP), `benign` for BA, BS and BP."""
    if code[:1] == "P":
        return "pathogenic"
    if code[:1] == "B":
        return "benign"
    raise ValueError("a criterion code starts with P or B")


# ----------------------------------------------------------------------------- request and forms
class FormField(Strict):
    """One field of a person-entry form: its name, kind and the allowed values for a choice."""

    name: str
    kind: str
    allowed: Tuple[str, ...] = ()


class EntryForm(Strict):
    """The form for one person-entered criterion. A person chooses the strength and cites a source; the package never decides either (SB3 section 4a)."""

    code: str
    fields: Tuple[FormField, ...]
    strength_chosen_by: Literal["person"] = "person"
    citation_required: bool = True


class CountedItem(Strict):
    """One criterion that counts in a combination: automated, or person-entered with a strength."""

    code: str
    direction: Literal["pathogenic", "benign"]
    strength: Literal["supporting", "moderate", "strong", "very_strong", "stand_alone"]
    status: Literal["automated", "person_entered"]


class VariantRequest(Strict):
    """What classify needs for one chrM variant. Nuclear predictors are skipped; PP3 and BP4 stay person-entered (SB3 section 4a, Routing and reference)."""

    id: str
    locus: Optional[str]
    skip_nuclear_predictors: Literal[True] = True
    predictor_listed: Optional[str]
    counted: Tuple[CountedItem, ...]
    uncounted: Tuple[str, ...]
    entry_forms: Tuple[str, ...]


class S04ChrmRequest(Strict):
    """The hook payload: the combining ruleset id, the specification id, no points anywhere, and one request per variant."""

    ruleset: Literal["acmg2015_combining"] = COMBINING_RULESET  # type: ignore[assignment]
    spec_id: Literal["mtdna_mseqdr_2020"] = SPEC_ID  # type: ignore[assignment]
    points: None = None
    variants: Tuple[VariantRequest, ...]


class Ext4aResult(Strict):
    """The 4a output under recorded defaults, with the hook request, the entry forms, the assumption rows and a digest of the whole body."""

    base: S4aOutput
    request: S04ChrmRequest
    forms: Tuple[EntryForm, ...]
    assumptions: Tuple[AssumptionRow, ...]
    notice: str
    output_digest: str


def entry_forms(codes: Sequence[str]) -> Tuple[EntryForm, ...]:
    """One form per distinct code, sorted. A code with no form fields (frequency codes, PP4, BS2, BS3, BS4) still gets a form: strength and citation only."""
    forms: List[EntryForm] = []
    for code in sorted(set(codes)):
        spec = FORM_FIELDS.get(code, {})
        fields = tuple(FormField(name=name, kind=kind, allowed=tuple(allowed or ())) for name, (kind, allowed) in sorted(spec.items()))
        forms.append(EntryForm(code=code, fields=fields))
    return tuple(forms)


def _request_for(variant: Any) -> VariantRequest:
    counted: List[CountedItem] = []
    uncounted: List[str] = []
    for item in variant.evidence:
        if item.status in ("automated", "person_entered") and item.strength in STRENGTHS:
            counted.append(CountedItem(code=item.code, direction=direction_of(item.code), strength=item.strength, status=item.status))
        else:
            uncounted.append(item.code)
    return VariantRequest(
        id=variant.id,
        locus=variant.locus,
        predictor_listed=PREDICTOR_LISTED.get(variant.locus or ""),
        counted=tuple(counted),
        uncounted=tuple(sorted(set(uncounted))),
        entry_forms=tuple(variant.entry_forms),
    )


def run_4a_default(inp: Any, settings: Settings = DEFAULT_SETTINGS, *, frequency: Optional[FrequencyTable] = None) -> Ext4aResult:
    """Run 4a under `settings` (SB3-D2: `freq_source`) and build the hook request.

    With the default `freq_source` of `none` any frequency table is ignored and PM2, BA1 and BS1 stay person-entered. With `gnomad_v3.1` the table is passed to
    4a, which then computes the frequency criteria and marks every use with FREQ_SOURCE_DEVIATION; without a table it abstains for them (code
    FREQ_TABLE_UNAVAILABLE).
    """
    data = inp.model_dump(mode="python") if isinstance(inp, S4aInput) else dict(inp)
    params = dict(data.get("params") or {})
    params["freq_source"] = settings.freq_source
    data["params"] = params
    data["frequency"] = frequency.model_dump(mode="python") if (frequency is not None and settings.freq_source == "gnomad_v3.1") else None
    base = run_4a(validate_input(S4aInput, data))
    request = S04ChrmRequest(variants=tuple(_request_for(v) for v in base.variants))
    forms = entry_forms([code for v in base.variants for code in v.entry_forms])
    rows = assumption_rows(settings, ["SB3-D2"])
    body = {"base": dump(base), "request": dump(request), "forms": [dump(f) for f in forms], "assumptions": [dump(r) for r in rows], "notice": NOTICE}
    return Ext4aResult(base=base, request=request, forms=forms, assumptions=rows, notice=NOTICE, output_digest=stamp(body))


# ----------------------------------------------------------------------------- combining under a supplied table
class Clause(Strict):
    """One condition of a combining row: at least `minimum` (and at most `maximum`, when given) counted items of this direction and strength."""

    direction: Literal["pathogenic", "benign"]
    strength: Literal["supporting", "moderate", "strong", "very_strong", "stand_alone"]
    minimum: int
    maximum: Optional[int] = None

    @field_validator("minimum")
    @classmethod
    def _minimum(cls, value: int) -> int:
        if value < 1:
            raise ValueError("minimum is at least 1")
        return value


class CombiningRow(Strict):
    """One way to reach a tier: every clause must hold. `side` says which end of the scale the tier is on."""

    tier: str
    side: Literal["pathogenic", "benign"]
    all_of: Tuple[Clause, ...]


class CombiningTable(Strict):
    """A combining table supplied by the caller. Rows are tried in the order given within a side; the first row that holds decides that side.

    `status` says where the table came from: SYNTHETIC (a test table), UNVERIFIED (typed in, not yet diffed against the published standard) or
    SUPPLIED (a person
    diffed it). No table ships with this package: the published 2015 rules were not read for this work.
    """

    ruleset: str
    source: str
    status: Literal["SYNTHETIC", "UNVERIFIED", "SUPPLIED"]
    uncertain_tier: str = "VUS"
    rows: Tuple[CombiningRow, ...]

    @field_validator("rows")
    @classmethod
    def _rows(cls, value: Tuple[CombiningRow, ...]) -> Tuple[CombiningRow, ...]:
        if not value:
            raise ValueError("a combining table has at least one row")
        return value


class ClassifyResult(Strict):
    """The combination for one variant: counts per direction and strength, the matched tiers, the research triage class (or None) and an abstention
    when no table was given."""

    variant: str
    status: Literal["classified", "abstained"]
    tier: Optional[str]
    counts: Dict[str, int]
    matched: Tuple[str, ...]
    uncounted: Tuple[str, ...]
    ruleset: str
    table_status: Optional[str]
    abstention: Optional[Abstention]
    points: None = None


def _count(items: Sequence[CountedItem]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for item in items:
        key = f"{item.direction}:{item.strength}"
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items()))


def _holds(row: CombiningRow, counts: Mapping[str, int]) -> bool:
    for clause in row.all_of:
        n = counts.get(f"{clause.direction}:{clause.strength}", 0)
        if n < clause.minimum or (clause.maximum is not None and n > clause.maximum):
            return False
    return True


def classify_chrm(request: VariantRequest, table: Optional[CombiningTable]) -> ClassifyResult:
    """Combine the counted criteria of one variant under `table`; no points are made or shown.

    The first row that holds on each side is matched. Both sides matched, or neither, gives the table's uncertain tier. Without a table the answer is an
    abstention (COMBINING_TABLE_NOT_SUPPLIED), never a tier; a variant with no counted criterion at all is an abstention too (NO_EVIDENCE), not the
    uncertain tier.
    """
    counts = _count(request.counted)
    if table is None:
        return ClassifyResult(
            variant=request.id,
            status="abstained",
            tier=None,
            counts=counts,
            matched=(),
            uncounted=request.uncounted,
            ruleset=COMBINING_RULESET,
            table_status=None,
            abstention=make_abstention(
                "COMBINING_TABLE_NOT_SUPPLIED",
                "No combining table was supplied, so the criteria for this variant were counted and not combined. This is not a result for the variant.",
                "supply_combining_table",
                subject=request.id,
            ),
        )
    if not request.counted:  # a variant with no counted criterion gets S04's NO_EVIDENCE, never a tier (SB3 section 4a; S04 section 5: "not a VUS result")
        return ClassifyResult(
            variant=request.id,
            status="abstained",
            tier=None,
            counts=counts,
            matched=(),
            uncounted=request.uncounted,
            ruleset=table.ruleset,
            table_status=table.status,
            abstention=make_abstention(
                "NO_EVIDENCE",
                "No criterion was counted for this variant, so nothing was combined. This is not a VUS result.",
                "supply_evidence",
                subject=request.id,
            ),
        )
    per_side: Dict[str, Optional[str]] = {"pathogenic": None, "benign": None}
    for row in table.rows:
        if per_side[row.side] is None and _holds(row, counts):
            per_side[row.side] = row.tier
    matched = tuple(t for t in (per_side["pathogenic"], per_side["benign"]) if t is not None)
    tier = matched[0] if len(matched) == 1 else table.uncertain_tier
    return ClassifyResult(
        variant=request.id,
        status="classified",
        tier=tier,
        counts=counts,
        matched=matched,
        uncounted=request.uncounted,
        ruleset=table.ruleset,
        table_status=table.status,
        abstention=None,
    )


# ----------------------------------------------------------------------------- the shipped S04 package, dry run
class AdmissionRow(Strict):
    """Whether the shipped S04 package would take one person-entered item as written, and the refusal code when it would not."""

    code: str
    accepted: bool
    refusal: Optional[str]


def admission_dry_run(items: Sequence[Mapping[str, Any]], *, variant_ids: Sequence[str], run_as_of: Optional[str]) -> Tuple[AdmissionRow, ...]:
    """Run `genoarch_evidence.screen_user_evidence` over items shaped like its input (variant, code, strength, citation, as_of, origin, asserted_by_ref).

    A report only: it shows which chrM items the shipped path takes (VER12-012 is open: it refuses the combining ruleset, automated codes and PP4). Each item is
    screened on its own, so a second item of the same test group is not reported as a duplicate. The order of the input is kept.
    """
    from genoarch_evidence import screen_user_evidence

    rows: List[AdmissionRow] = []
    for raw in items:
        result = screen_user_evidence([dict(raw)], variant_ids=set(variant_ids), run_as_of=run_as_of)
        code = str(raw.get("code"))
        if result.accepted:
            rows.append(AdmissionRow(code=code, accepted=True, refusal=None))
        else:
            rows.append(AdmissionRow(code=code, accepted=False, refusal=result.refused[0].refusal))
    return tuple(rows)


def routing_table() -> Tuple[Dict[str, Optional[str]], ...]:
    """The criterion routes of the transcribed ruleset (not applicable, automated, person-entered) as plain rows, for a person to diff against the paper."""
    return tuple(dict(row) for row in rule_table())
